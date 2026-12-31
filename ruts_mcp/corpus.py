from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from itertools import chain, islice
from math import log2
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import RESPONSE_BUDGET, SIGNIFICANCE, clean, within_budget
from .errors import ruts_errors
from .inputs import PATH, TEXT, load_corpus, read_sources
from .language import language_warnings

if TYPE_CHECKING:
    from anyts.corpus.dispersion import Dispersion
    from rumorph import Analyzer

CollocationMeasure = Literal[
    "logdice", "mi", "mi3", "t_score", "dice", "log_likelihood", "npmi", "min_sensitivity"
]
COLLOCATION_MEASURES = {
    "logdice": "logDice (Rychlý 2008): чем выше, тем устойчивее пара, не зависит от размера "
    "текста; пара, которая всегда стоит рядом, получает {logdice_max}, наибольшее значение 14 - "
    "у пары, которая встречается на каждом расстоянии в окне, ниже нуля - слабая связь",
    "mi": "взаимная информация MI (Church и Hanks 1990): завышает редкие пары",
    "mi3": "MI³ (Oakes 1998): отдает предпочтение частым парам",
    "t_score": "t-критерий (Church и др. 1991): отдает предпочтение частым парам",
    "dice": "коэффициент Дайса: от 0 до 1, не зависит от размера текста; пара, которая всегда "
    "стоит рядом, получает {adjacent}, 1 - пара, которая встречается на каждом расстоянии в окне",
    "log_likelihood": "логарифм правдоподобия G² (Dunning 1993): значимость связи, отрицательный - "
    "слова встречаются вместе реже, чем случайно; критические значения одной пары для окна "
    "{window}: {critical}; они не поправлены на тысячи пар текста, и редкие пары (freq_pair 2-3) "
    "в начале списка проходят их случайно",
    "npmi": "нормированная взаимная информация NPMI (Bouma 2009): от -1 до 1; 1 - слова "
    "встречаются только вместе и на каждом расстоянии в окне, при window больше 1 пара, "
    "которая всегда стоит рядом, получает меньше 1",
    "min_sensitivity": "минимальная чувствительность (Pedersen 1998): от 0 до 1; пара, которая "
    "всегда стоит рядом, получает {adjacent}, 1 - пара, которая встречается на каждом "
    "расстоянии в окне",
}
# Доля других лемм формы, с которой о них говорит предупреждение
OTHER_LEMMAS = 0.05
FORM_TIP = "; саму форму считает lemmatize=false"
KWIC_LIMIT = 500
DISPERSION_FIELDS = (
    "dp",
    "dp_norm",
    "juilland_d",
    "carroll_d2",
    "rosengren_s",
    "kl_divergence",
)


def text_words(text: str, lemmatize: bool) -> tuple[str, ...]:
    """
    Слова текста в нижнем регистре, без знаков препинания и с е вместо ё

    Аргументы:
        text (str): Текст
        lemmatize (bool): Заменить слова леммами ruMorph в контексте предложения

    Вывод:
        tuple[str]: Слова по порядку

    Пример использования:
        >>> text_words("Коты ещё спят на окне", lemmatize=True)
        ('кот', 'еще', 'спать', 'на', 'окно')
    """
    from ruts import WordsExtractor

    words = WordsExtractor(use_lexemes=lemmatize, lowercase=True).extract(text)
    return tuple(word.replace("ё", "е") for word in words)


def sentence_words(text: str, lemmatize: bool) -> list[tuple[str, ...]]:
    """
    Слова текста по предложениям, как text_words

    Аргументы:
        text (str): Текст
        lemmatize (bool): Заменить слова леммами ruMorph в контексте предложения

    Вывод:
        list[tuple[str]]: Слова каждого предложения по порядку

    Пример использования:
        >>> sentence_words("Коты спят. Тов. Иванов ушёл.", lemmatize=True)
        [('кот', 'спать'), ('товарищ', 'иванов', 'уйти')]
    """
    from ruts import SentsExtractor, WordsExtractor

    # Леммы - по всему тексту: предложение, разделенное заново, бывает разделено иначе
    words = iter(text_words(text, lemmatize))
    forms = WordsExtractor()
    sizes = [len(forms.extract(sent)) for sent in SentsExtractor().extract(text)]
    return [tuple(islice(words, size)) for size in sizes if size]


def word_pairs(text: str, lemmatize: bool) -> list[tuple[str, str]]:
    """
    Слова текста парами: словоформа и слово, по которому она сравнивается

    Аргументы:
        text (str): Текст
        lemmatize (bool): Заменить слова леммами ruMorph в контексте предложения

    Вывод:
        list[tuple[str, str]]: Пары слов text_words по порядку

    Пример использования:
        >>> word_pairs("Коты ещё спят", lemmatize=True)
        [('коты', 'кот'), ('еще', 'еще'), ('спят', 'спать')]
    """
    forms = text_words(text, lemmatize=False)
    return list(zip(forms, text_words(text, True) if lemmatize else forms, strict=True))


def dispersion_warnings(found: Sequence["Dispersion"], parts: int, tip: str = "") -> list[str]:
    """
    Предупреждения о словах, меры дисперсии которых ничего не говорят

    Аргументы:
        found (list[Dispersion]): Дисперсия слов ruTS
        parts (int): Число частей текста
        tip (str): Совет к словам с частотой меньше числа частей, с разделителем

    Вывод:
        list[str]: Слова, которых нет в тексте, и слова с частотой меньше числа частей
    """
    warnings = []
    absent = [item.word for item in found if not item.freq]
    if absent:
        warnings.append(f"Слов нет в тексте: {', '.join(absent)}")
    rare = [item.word for item in found if 0 < item.freq < parts]
    if rare:
        warnings.append(
            f"Частота слов меньше числа частей ({parts}): {', '.join(rare)}. Такое слово не может "
            "попасть во все части, и меры дисперсии показывают сосредоточенность даже при самом "
            f"ровном распределении{tip}"
        )
    return warnings


@cache
def morph() -> "Analyzer":
    """Анализатор ruMorph для разборов слова запроса"""
    from rumorph import Analyzer

    return Analyzer()


def one_word(word: str, lemmatize: bool) -> str:
    """
    Слово запроса в том виде, в каком сравниваются слова текста (text_words)

    Аргументы:
        word (str): Слово, переданное инструменту
        lemmatize (bool): Заменить слово леммой ruMorph

    Вывод:
        str: Слово в нижнем регистре или его лемма

    Исключения:
        ToolError: Если в строке не одно слово
    """
    found = text_words(word, lemmatize)
    if len(found) != 1:
        raise ToolError(f"Нужно одно слово, получено {word!r}")
    return found[0]


def query_words(
    words: Iterable[str], pairs: Iterable[tuple[str, str]], lemmatize: bool, tip: str = ""
) -> tuple[dict[str, str], list[str]]:
    """
    Слова запроса в том виде, в каком они сравниваются со словами текста, и предупреждения

    Описание:
        С lemmatize слово запроса идет по одной лемме, хотя без контекста у его формы
        их бывает несколько. Если сама форма - лемма текста, берется она («село», а не
        «сесть»), кроме случая, когда у всех ее вхождений другая лемма и их больше;
        иначе - лемма большинства вхождений формы («стали» в тексте «нож из стали» -
        сталь), а для формы, которой в тексте нет, - самая частая в нем из ее лемм.
        Вхождения формы с другой леммой не считаются: lemma_warnings

    Аргументы:
        words (Iterable[str]): Слова, переданные инструменту
        pairs (Iterable[tuple[str, str]]): Формы и слова текста (word_pairs)
        lemmatize (bool): Слова текста - леммы
        tip (str): Совет предупреждений с разделителем

    Вывод:
        tuple[dict[str, str], list[str]]: Слово запроса - слово, по которому оно
            сравнивается; предупреждения

    Исключения:
        ToolError: Если в строке запроса не одно слово

    Пример использования:
        >>> query_words(["стали"], [("нож", "нож"), ("стали", "сталь")], True)
        ({'стали': 'сталь'}, [])
        >>> query_words(["стали"], [("они", "они"), ("стали", "стать")], True)
        ({'стали': 'стать'}, [])
    """
    chosen = {word: one_word(word, lemmatize) for word in words}
    if not lemmatize:
        return chosen, []
    forms = {word: one_word(word, lemmatize=False) for word in chosen}
    found: dict[str, Counter[str]] = {form: Counter() for form in forms.values()}
    counts: Counter[str] = Counter()
    for form, lemma in pairs:
        counts[lemma] += 1
        if form in found:
            found[form][lemma] += 1
    for word, form in forms.items():
        known = [
            lemma
            for analysis in morph().analyze(form)
            if counts[lemma := analysis.lemma.lower().replace("ё", "е")]
        ]
        lemmas = found[form]
        if form in known and (form in lemmas or counts[form] >= lemmas.total()):
            chosen[word] = form
        elif lemmas:
            ((chosen[word], _),) = lemmas.most_common(1)
        elif known:
            chosen[word] = max(known, key=counts.__getitem__)
    return chosen, lemma_warnings(chosen, {word: found[form] for word, form in forms.items()}, tip)


def lemma_warnings(
    chosen: Mapping[str, str], found: Mapping[str, Counter[str]], tip: str = ""
) -> list[str]:
    """
    Предупреждения о словах запроса, у формы которых в тексте есть и другие леммы

    Аргументы:
        chosen (Mapping[str, str]): Слова запроса с леммой, по которой идет каждое
        found (Mapping[str, Counter[str]]): Леммы вхождений формы каждого слова
        tip (str): Совет с разделителем

    Вывод:
        list[str]: Предупреждения о словах, у которых не посчитано от 5 % вхождений

    Пример использования:
        >>> lemma_warnings({"стали": "стать"}, {"стали": Counter(стать=2, сталь=1)})
        ['стали: посчитаны вхождения формы с леммой стать - 2 из 3, другие леммы: сталь (1)']
    """
    warnings = []
    for word, lemma in chosen.items():
        counts = found[word]
        others = counts.total() - counts[lemma]
        if others < max(1, OTHER_LEMMAS * counts.total()):
            continue
        rest = ", ".join(
            f"{item} ({count})" for item, count in counts.most_common() if item != lemma
        )
        warnings.append(
            f"{word}: посчитаны вхождения формы с леммой {lemma} - {counts[lemma]} из "
            f"{counts.total()}, другие леммы: {rest}{tip}"
        )
    return warnings


def kwic(
    keyword: Annotated[str, Field(description="Слово или словосочетание", min_length=1)],
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    window: Annotated[
        int, Field(description="Число слов контекста слева и справа", ge=0, le=50)
    ] = 5,
    by_lemma: Annotated[
        bool, Field(description="Искать все формы слова по лемме: «кот» находит «кота», «коты»")
    ] = False,
    limit: Annotated[
        int, Field(description="Наибольшее число строк ответа", ge=1, le=KWIC_LIMIT)
    ] = 50,
) -> dict[str, Any]:
    """Найти все вхождения слова или словосочетания в тексте с контекстом (конкорданс KWIC).

    Используйте, чтобы увидеть, как слово употребляется в тексте, и цитировать точно (перевод строки приходит пробелом). Слова сравниваются без учета регистра и буквы ё, с by_lemma - по леммам ruMorph в контексте предложения (слово запроса - по любой лемме своих разборов); словосочетание не переходит через конец предложения. Тексты ссылки-запроса ruts://datasets/...?<фильтры> просматриваются по отдельности: контекст не переходит в соседний текст.

    В результате "n_matches" - число вхождений, "matches" - строки по порядку в тексте: контекст слева "left", вхождение "keyword", как оно записано в тексте, и контекст справа "right"; у строки ссылки-запроса с несколькими текстами - еще ссылка "path" и название "title" этого текста. Строки ограничены параметром limit и общим объемом ответа около 40 тысяч символов. Ключ "warnings" - предупреждения: текст не на русском языке, показаны не все вхождения.
    """
    load_corpus("kwic")
    from ruts.corpus import kwic as ruts_kwic

    sources = read_sources(text, path)
    warnings = language_warnings("\n\n".join(source.text for source in sources))
    with ruts_errors():
        lines = [
            (source, line)
            for source in sources
            for line in ruts_kwic(source.text, keyword, window=window, by_lemma=by_lemma)
        ]
    matches = [
        ({"path": source.link, "title": source.title} if len(sources) > 1 else {})
        | {"left": line.left, "keyword": line.keyword, "right": line.right}
        for source, line in lines[:limit]
    ]
    matches = within_budget(matches, RESPONSE_BUDGET)
    if len(matches) < min(limit, len(lines)):
        warnings.append(
            f"Вхождений: {len(lines)}, показаны первые {len(matches)}: ответ ограничен "
            f"{RESPONSE_BUDGET} символами строк; уменьшите window, чтобы увидеть больше строк"
        )
    elif len(lines) > limit:
        more = (
            "больше строк дает параметр limit"
            if limit < KWIC_LIMIT
            else f"больше {KWIC_LIMIT} строк за вызов не показывается"
        )
        warnings.append(f"Вхождений: {len(lines)}, показаны первые {limit}; {more}")
    if not lines and not by_lemma:
        warnings.append(
            "Вхождений нет. Поиск шел по словоформе: другие формы слова находит by_lemma"
        )
    return {"n_matches": len(lines), "matches": matches, "warnings": warnings}


def collocations(
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    window: Annotated[
        int,
        Field(description="Наибольшее расстояние между словами пары; 1 - биграммы", ge=1, le=10),
    ] = 5,
    measure: Annotated[
        CollocationMeasure,
        Field(
            description="Мера ассоциации: logdice - устойчивость пары, не зависит от размера "
            "текста; mi завышает редкие пары; mi3 и t_score отдают предпочтение частым"
        ),
    ] = "logdice",
    min_freq: Annotated[
        int, Field(description="Наименьшее значение freq_pair - числа пар позиций в окне", ge=1)
    ] = 2,
    node: Annotated[
        str | None,
        Field(description="Слово, сочетаемость которого нужна; не задано - все пары"),
    ] = None,
    side: Annotated[
        Literal["left", "right"] | None,
        Field(
            description="Сторона сочетаемости node: left - слова перед ним, right - после него; "
            "не задано - с обеих сторон"
        ),
    ] = None,
    lemmatize: Annotated[
        bool,
        Field(description="Сравнивать леммы: «точка зрения» и «точки зрения» - одна пара"),
    ] = True,
    top_n: Annotated[int, Field(description="Число коллокаций в ответе", ge=1, le=200)] = 20,
) -> dict[str, Any]:
    """Найти коллокации текста - пары слов, которые встречаются вместе чаще, чем случайно.

    Используйте для устойчивых сочетаний, терминологии и сочетаемости слова (параметр node; side - только слова перед ним или после него). Пара упорядочена: правое слово стоит не дальше window слов после левого. Леммы - ruMorph в контексте предложения, как у kwic с by_lemma, а node идет по одной лемме: по своей форме, если в тексте есть такая лемма (кроме случая, когда у всех вхождений формы другая лемма и их больше), иначе по самой частой лемме ее вхождений. Тексты ссылки-запроса ruts://datasets/...?<фильтры> просматриваются по отдельности: пара не составляется из слов двух текстов.

    В результате "n_words" - число слов текста, "measure" - мера и как ее читать, "collocations" - пары по убыванию меры: левое слово "left", правое "right", их частоты "freq_left" и "freq_right", частота пары "freq_pair" и значение меры "score". freq_pair - число пар позиций, где правое слово стоит в окне после левого: слово, повторенное в окне, дает несколько пар, поэтому freq_pair бывает больше частоты слова, и такая пара - повтор, а не устойчивое сочетание. Ключ "warnings" - предупреждения: текст не на русском языке, слова node нет в тексте или у него там есть другие леммы, пар с такой частотой нет, пары могут быть случайны (log_likelihood).
    """
    load_corpus("collocations")
    from anyts.constants import G2_CRITICAL_VALUES
    from ruts.corpus import collocations as ruts_collocations

    sources = read_sources(text, path)
    warnings = language_warnings("\n\n".join(source.text for source in sources))
    with ruts_errors():
        texts = [word_pairs(source.text, lemmatize) for source in sources]
        by_text = [[word for _, word in pairs] for pairs in texts]
        words = list(chain.from_iterable(by_text))
        node_word = None
        if node is not None:
            pairs = chain.from_iterable(texts)
            chosen, lemma_notes = query_words([node], pairs, lemmatize, FORM_TIP)
            node_word = chosen[node]
            warnings += lemma_notes
        found = ruts_collocations(
            by_text,
            window=window,
            measure=measure,
            min_freq=min_freq,
            node=node_word,
            top_n=top_n,
            side=side,
        )
    if node is not None and node_word not in words:
        shown = node_word if node_word == node.strip().lower() else f"{node} ({node_word})"
        warnings.append(f"Слова нет в тексте: {shown}")
    elif not found:
        warnings.append(
            f"Пар, которые встречаются вместе от {min_freq} раз на расстоянии до {window} слов, "
            "нет: уменьшите min_freq или увеличьте window"
        )
    # Частота пары делится на окно, и G² во столько же раз меньше
    critical = {level: value / window for level, value in G2_CRITICAL_VALUES.items()}
    if measure == "log_likelihood":
        chance = sum(abs(pair.score) < critical[SIGNIFICANCE] for pair in found)
        if chance:
            warnings.append(
                f"Пар, которые могут встречаться вместе случайно (|G²| меньше "
                f"{critical[SIGNIFICANCE]:.3g}): {chance} из {len(found)}"
            )
    description = COLLOCATION_MEASURES[measure].format(
        logdice_max=f"{14 - log2(window):.1f}",
        adjacent=f"{1 / window:.2g}",
        window=window,
        critical=", ".join(f"{value:.3g} - p < {level}" for level, value in critical.items()),
    )
    return {
        "n_words": len(words),
        "measure": f"{measure}: {description}",
        "collocations": [
            {
                "left": pair.left,
                "right": pair.right,
                "freq_left": pair.freq_left,
                "freq_right": pair.freq_right,
                "freq_pair": pair.freq_pair,
                "score": clean(pair.score),
            }
            for pair in found
        ],
        "warnings": warnings,
    }


def dispersion(
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    words: Annotated[
        list[str] | None,
        Field(
            description="Слова, дисперсия которых нужна; не задано - самые частые слова",
            max_length=200,
        ),
    ] = None,
    parts: Annotated[
        int,
        Field(
            description="Число частей текста примерно равного размера; у ссылки-запроса "
            "ruts://datasets/...?<фильтры> частями служат ее тексты",
            ge=2,
            le=100,
        ),
    ] = 10,
    lemmatize: Annotated[
        bool, Field(description="Сравнивать леммы: формы слова считаются одним словом")
    ] = True,
    top_n: Annotated[
        int, Field(description="Число самых частых слов, если words не задано", ge=1, le=200)
    ] = 20,
) -> dict[str, Any]:
    """Измерить, насколько равномерно слова распределены по тексту (дисперсия Гриса).

    Используйте, чтобы отличить слово, которое проходит через весь текст, от слова, сосредоточенного в одном месте: частота их не различает. Текст делится на parts частей примерно равного размера, а тексты ссылки-запроса ruts://datasets/...?<фильтры> - части сами по себе, и мера показывает, проходит ли слово через тексты корпуса. С lemmatize слово запроса идет по одной лемме, как node в collocations: "word" в результате - эта лемма.

    В результате "n_words" - число слов текста, "n_parts" - число частей, "words" - слова в порядке запроса или по убыванию частоты, с частотой "freq" и мерами дисперсии:
    - dp: отклонение пропорций DP Гриса, основная мера; 0 - слово распределено пропорционально размерам частей, наибольшее значение около 1 - 1/n_parts - все вхождения в одной части.
    - dp_norm: DP, деленное на наибольшее возможное значение; 1 - все вхождения в самой малой части.
    - juilland_d: D Жюйана; 1 - равномерно, 0 - в одной части.
    - carroll_d2: D2 Кэрролла по энтропии распределения; 1 - равномерно, 0 - в одной части.
    - rosengren_s: S Розенгрена; 1 - пропорционально, около 1/n_parts - в одной части.
    - kl_divergence: дивергенция Кульбака-Лейблера в битах; 0 - пропорционально, растет при сосредоточении.
    У слова, которого нет в тексте, частота 0 и меры null. Слово с частотой меньше n_parts не может попасть во все части, и его меры показывают сосредоточенность даже при самом ровном распределении. Ключ "warnings" - предупреждения: текст не на русском языке, слов нет в тексте, у слов там есть другие леммы, частота слов меньше числа частей.
    """
    load_corpus("dispersion")
    from ruts.corpus import dispersion as ruts_dispersion

    sources = read_sources(text, path)
    warnings = language_warnings("\n\n".join(source.text for source in sources))
    with ruts_errors():
        texts = [word_pairs(source.text, lemmatize) for source in sources]
        sequence = [word for _, word in chain.from_iterable(texts)]
        sizes: int | list[int] = parts
        if len(sources) > 1:
            sizes = [len(pairs) for pairs in texts if pairs]
        table = ruts_dispersion(sequence, parts=sizes)
        if words:
            by_word = {item.word: item for item in table}
            pairs = chain.from_iterable(texts)
            chosen, lemma_notes = query_words(words, pairs, lemmatize, FORM_TIP)
            warnings += lemma_notes
            found = [
                by_word.get(target) or ruts_dispersion(sequence, parts=sizes, word=target)[0]
                for target in dict.fromkeys(chosen.values())
            ]
        else:
            found = table[:top_n]
    n_parts = parts if isinstance(sizes, int) else len(sizes)
    tip = "; для них уменьшите parts" if isinstance(sizes, int) else ""
    warnings += dispersion_warnings(found, n_parts, tip)
    return {
        "n_words": len(sequence),
        "n_parts": n_parts,
        "words": [
            {"word": item.word, "freq": item.freq}
            | {field: clean(getattr(item, field)) for field in DISPERSION_FIELDS}
            for item in found
        ],
        "warnings": warnings,
    }
