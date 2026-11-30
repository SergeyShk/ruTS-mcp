from collections import Counter
from collections.abc import Collection, Sequence
from itertools import chain
from math import log2
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import clean
from .errors import ruts_errors
from .inputs import PATH, TEXT, load_ruts, read_source, read_sources
from .language import language_warnings

if TYPE_CHECKING:
    from anyts.corpus.dispersion import Dispersion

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
    "log_likelihood": "логарифм правдоподобия G² (Dunning 1993)",
    "npmi": "нормированная взаимная информация NPMI (Bouma 2009): от -1 до 1; 1 - слова "
    "встречаются только вместе и на каждом расстоянии в окне, при window больше 1 пара, "
    "которая всегда стоит рядом, получает меньше 1",
    "min_sensitivity": "минимальная чувствительность (Pedersen 1998): от 0 до 1; пара, которая "
    "всегда стоит рядом, получает {adjacent}, 1 - пара, которая встречается на каждом "
    "расстоянии в окне",
}
KWIC_LIMIT = 500
KWIC_BUDGET = 40_000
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
    from ruts.utils import normalize_yo

    words = WordsExtractor(use_lexemes=lemmatize, lowercase=True).extract(text)
    return tuple(normalize_yo(word) for word in words)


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
    from ruts.utils import analyze_sents, iter_text_sents, normalize_yo, strip_marks

    # Предложения размечаются один раз: заново разделенное предложение дает другой контекст
    sents = [sent for _, _, sent in iter_text_sents(strip_marks(text))]
    return [
        tuple(
            normalize_yo((analysis.lemma if lemmatize else word).lower())
            for word, analysis in sent
        )
        for sent in analyze_sents(sents)
    ]


def dictionary_words(text: str, entries: Collection[str]) -> tuple[str, ...]:
    """
    Слова текста для сравнения с частотным словарем

    Описание:
        Леммы ruMorph в контексте предложения в нижнем регистре. Сокращение
        (первый разбор словоформы с Abbr=Yes) остается словоформой, если у него
        есть своя статья (млн) или ruMorph его не раскрывает (ссср), а иначе
        отбрасывается (тов. - товарищ), как у keyness ruTS по словоформам

    Аргументы:
        text (str): Текст
        entries (Collection[str]): Статьи частотного словаря

    Вывод:
        tuple[str]: Слова по порядку

    Пример использования:
        >>> dictionary_words("Тов. Иванов получил 5 млн руб. в СССР", {"млн"})
        ('иванов', 'получить', '5', 'млн', 'в', 'ссср')
    """
    from ruts import WordsExtractor
    from ruts.utils import normalize_yo, parse_word

    forms = WordsExtractor(lowercase=True).extract(text)
    lemmas = WordsExtractor(lowercase=True, use_lexemes=True).extract(text)
    words = []
    for form, lemma in zip(forms, lemmas, strict=True):
        analysis = parse_word(form)
        if analysis.feats.get("Abbr") != "Yes":
            words.append(lemma)
        elif normalize_yo(form) in entries or normalize_yo(analysis.lemma) == normalize_yo(form):
            words.append(form)
    return tuple(words)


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


def one_word(word: str, lemmatize: bool, words: Sequence[str] = ()) -> str:
    """
    Слово запроса в том виде, в каком сравниваются слова текста (text_words)

    Описание:
        У слова запроса нет контекста. Если сама словоформа - лемма одного из ее
        разборов и есть в словах текста words, берется она («село», а не «сесть»),
        иначе - самая частая в тексте из лемм разборов («стали» в тексте «нож
        из стали» - сталь), а без них - лемма первого разбора

    Аргументы:
        word (str): Слово, переданное инструменту
        lemmatize (bool): Заменить слово леммой ruMorph
        words (list[str]): Слова текста (text_words)

    Вывод:
        str: Слово в нижнем регистре или его лемма

    Исключения:
        ToolError: Если в строке не одно слово

    Пример использования:
        >>> one_word("стали", lemmatize=True), one_word("стали", True, ["нож", "из", "сталь"])
        ('стать', 'сталь')
    """
    from ruts.utils import normalize_yo, parse_all

    found = text_words(word, lemmatize)
    if len(found) != 1:
        raise ToolError(f"Нужно одно слово, получено {word!r}")
    if not lemmatize or not words:
        return found[0]
    counts = Counter(words)
    (form,) = text_words(word, lemmatize=False)
    known = [
        lemma
        for analysis in parse_all(form)
        if counts[lemma := normalize_yo(analysis.lemma.lower())]
    ]
    if form in known:
        return form
    return max(known, key=counts.__getitem__) if known else found[0]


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

    Используйте, чтобы увидеть, как слово употребляется в тексте, и цитировать точно. Слова сравниваются без учета регистра и буквы ё, с by_lemma - по леммам ruMorph в контексте предложения (слово запроса - по любой лемме своих разборов); словосочетание не переходит через конец предложения. Тексты ссылки-запроса ruts://datasets/...?<фильтры> просматриваются по отдельности: контекст не переходит в соседний текст.

    В результате "n_matches" - число вхождений, "matches" - строки по порядку в тексте: контекст слева "left", вхождение "keyword", как оно записано в тексте, и контекст справа "right"; у строки текста из набора данных - еще ссылка "path" и название "title" этого текста. Строки ограничены параметром limit и общим объемом ответа около 40 тысяч символов. Ключ "warnings" - предупреждения: текст не на русском языке, показаны не все вхождения.
    """
    load_ruts()
    from ruts.corpus import kwic as ruts_kwic

    sources = read_sources(text, path)
    warnings = language_warnings("\n\n".join(source.text for source in sources))
    with ruts_errors():
        lines = [
            (source, line)
            for source in sources
            for line in ruts_kwic(source.text, keyword, window, by_lemma)
        ]
    matches: list[dict[str, str]] = []
    size = 0
    for source, line in lines[:limit]:
        match = {"left": line.left, "keyword": line.keyword, "right": line.right}
        if source.link is not None:
            match = {"path": source.link, "title": source.title or ""} | match
        size += sum(map(len, match.values()))
        if matches and size > KWIC_BUDGET:
            break
        matches.append(match)
    if len(matches) < min(limit, len(lines)):
        warnings.append(
            f"Вхождений: {len(lines)}, показаны первые {len(matches)}: ответ ограничен "
            f"{KWIC_BUDGET} символами строк; уменьшите window, чтобы увидеть больше строк"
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

    Используйте для устойчивых сочетаний, терминологии и сочетаемости слова (параметр node; side - только слова перед ним или после него). Пара упорядочена: правое слово стоит не дальше window слов после левого. Леммы ruMorph берутся в контексте предложения. Тексты ссылки-запроса ruts://datasets/...?<фильтры> идут подряд, и на стыке двух текстов пары составляются из слов обоих: сочетаемость внутри одного текста точнее по ссылке на него.

    В результате "n_words" - число слов текста, "measure" - мера и как ее читать, "collocations" - пары по убыванию меры: левое слово "left", правое "right", их частоты "freq_left" и "freq_right", частота пары "freq_pair" и значение меры "score". freq_pair - число пар позиций, где правое слово стоит в окне после левого: слово, повторенное в окне, дает несколько пар, поэтому freq_pair бывает больше частоты слова, и такая пара - повтор, а не устойчивое сочетание. Ключ "warnings" - предупреждения: текст не на русском языке, слова node нет в тексте, пар с такой частотой нет.
    """
    load_ruts()
    from ruts.corpus import collocations as ruts_collocations

    text = read_source(text, path)
    warnings = language_warnings(text)
    with ruts_errors():
        words = text_words(text, lemmatize)
        node_word = None if node is None else one_word(node, lemmatize, words)
        found = ruts_collocations(words, window, measure, min_freq, node_word, top_n, side)
    if node is not None and node_word not in words:
        shown = node_word if node_word == node.strip().lower() else f"{node} ({node_word})"
        warnings.append(f"Слова нет в тексте: {shown}")
    elif not found:
        warnings.append(
            f"Пар, которые встречаются вместе от {min_freq} раз на расстоянии до {window} слов, "
            "нет: уменьшите min_freq или увеличьте window"
        )
    description = COLLOCATION_MEASURES[measure].format(
        logdice_max=f"{14 - log2(window):.1f}", adjacent=f"{1 / window:.2g}"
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

    Используйте, чтобы отличить слово, которое проходит через весь текст, от слова, сосредоточенного в одном месте: частота их не различает. Текст делится на parts частей примерно равного размера, а тексты ссылки-запроса ruts://datasets/...?<фильтры> - части сами по себе, и мера показывает, проходит ли слово через тексты корпуса.

    В результате "n_words" - число слов текста, "n_parts" - число частей, "words" - слова в порядке запроса или по убыванию частоты, с частотой "freq" и мерами дисперсии:
    - dp: отклонение пропорций DP Гриса, основная мера; 0 - слово распределено пропорционально размерам частей, наибольшее значение около 1 - 1/n_parts - все вхождения в одной части.
    - dp_norm: DP, деленное на наибольшее возможное значение; 1 - все вхождения в самой малой части.
    - juilland_d: D Жюйана; 1 - равномерно, 0 - в одной части.
    - carroll_d2: D2 Кэрролла по энтропии распределения; 1 - равномерно, 0 - в одной части.
    - rosengren_s: S Розенгрена; 1 - пропорционально, около 1/n_parts - в одной части.
    - kl_divergence: дивергенция Кульбака-Лейблера в битах; 0 - пропорционально, растет при сосредоточении.
    У слова, которого нет в тексте, частота 0 и меры null. Слово с частотой меньше n_parts не может попасть во все части, и его меры показывают сосредоточенность даже при самом ровном распределении. Ключ "warnings" - предупреждения: текст не на русском языке, слов нет в тексте, частота слов меньше числа частей.
    """
    load_ruts()
    from ruts.corpus import dispersion as ruts_dispersion

    sources = read_sources(text, path)
    warnings = language_warnings("\n\n".join(source.text for source in sources))
    with ruts_errors():
        by_text = [text_words(source.text, lemmatize) for source in sources]
        sequence = tuple(chain.from_iterable(by_text))
        sizes: int | list[int] = parts
        if len(sources) > 1:
            sizes = [len(items) for items in by_text if items]
        table = ruts_dispersion(sequence, sizes)
        if words:
            by_word = {item.word: item for item in table}
            targets = dict.fromkeys(one_word(word, lemmatize, sequence) for word in words)
            found = [
                by_word.get(target) or ruts_dispersion(sequence, sizes, word=target)[0]
                for target in targets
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
