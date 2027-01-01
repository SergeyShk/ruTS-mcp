from functools import partial
from math import ceil
from typing import Annotated, Any, Literal

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import SIGNIFICANCE, clean, plural
from .corpus import sentence_words
from .data import (
    FREQ_DICT_TITLE,
    damaged_warning,
    freq_dict,
    freq_dict_damaged,
    missing_warning,
)
from .errors import ruts_errors
from .inputs import (
    PATH,
    TEXT,
    check_length,
    load_corpus,
    prepare_text,
    read_sources,
    read_texts,
)
from .language import language_warnings

KeynessMeasure = Literal["log_likelihood", "log_ratio", "chi2", "diff", "bic", "ell", "odds_ratio"]
LOG_RATIO_ZERO = (
    "при нулевой частоте в эталоне она заменяется на 0,5, и log_ratio тогда - оценка, которая "
    "бывает и меньше 0, хотя слово чаще в тексте"
)
KEYNESS_MEASURES = {
    "log_likelihood": "логарифм правдоподобия G² (Rayson и Garside 2000): значимость различия, "
    "со знаком минус - слово чаще в эталоне; критические значения: {critical}",
    "log_ratio": "Log Ratio (Hardie 2014): двоичный логарифм отношения частот на миллион слов, "
    f"размер эффекта; 1 - слово вдвое чаще в тексте; {LOG_RATIO_ZERO}",
    "chi2": "хи-квадрат с поправкой Йейтса: значимость различия",
    "diff": "%DIFF (Gabrielatos и Marchi 2011): разность частот на миллион слов в процентах "
    "от частоты в эталоне",
    "bic": "BIC (Wilson 2013): при том же знаке, что у g2, от 2 - положительное свидетельство "
    "различия, от 6 - сильное, от 10 - очень сильное; знак, обратный g2, - свидетельства нет",
    "ell": "ELL (Johnston, Berry и Mielke 2006): размер эффекта G² со знаком G², обычно от 0 до 1; "
    "null, когда наименьшая ожидаемая частота не больше 1 - со словарем и на коротком тексте "
    "у большинства слов, и тогда наверх выходят частые служебные слова; размер эффекта надежнее "
    "дает log_ratio",
    "odds_ratio": "отношение шансов: 1 - шансы равны",
}
KEYWORD_FIELDS = (
    "freq_target",
    "freq_reference",
    "ipm_target",
    "ipm_reference",
    "g2",
    "p_value",
    "log_ratio",
    "score",
)
COMPARISON_FIELDS = {
    "mean_a": "mean_A",
    "mean_b": "mean_B",
    "median_diff": "median_diff",
    "ci_low": "ci_low",
    "ci_high": "ci_high",
    "cliff_delta": "cliff_delta",
    "p_holm": "p_holm",
}
MAX_TEXTS = 1000
AUTO_WINDOW = 1000
MIN_WINDOW = 100
# Тексты корпусов, средняя длина которых различается больше, сравниваются нечестно
WINDOW_RATIO = 1.25
LOST_SHARE = 0.1
# Если в обоих корпусах меньше 8 окон, значимых различий не бывает; чем окон больше, тем чаще различаются отрывки одного текста
TEST_WINDOWS = 10
TEST_WORDS = TEST_WINDOWS * MIN_WINDOW
# При такой разнице длин отрывки одного текста значимо различаются в 2-3 раза чаще, чем при равной
LENGTH_RATIO = 2
# На меньшем тексте критерий не всегда видит различия авторов: на 12 окнах по 200 слов - у 2 пар из 45
ENOUGH_WINDOWS = 20
ENOUGH_WORDS = ENOUGH_WINDOWS * 200
WORD_FORMS = ("слово", "слова", "слов")
# Формы после «из»: из 1 слова, из 2 слов
GENITIVE_WORD_FORMS = ("слова", "слов", "слов")
FEATURE_FORMS = ("признак", "признака", "признаков")


def keyness(
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    reference: Annotated[
        str | None,
        Field(
            description="Текст-эталон; не задано (и не задан reference_path) - частотный "
            "словарь Ляшевской и Шарова (современный русский язык, 92 млн словоупотреблений)"
        ),
    ] = None,
    reference_path: Annotated[
        str | None,
        Field(
            description="Абсолютный путь к файлу с текстом-эталоном или ссылка ruts://datasets/... "
            "из find_texts вместо reference; ссылка-запрос - все ее тексты одним эталоном"
        ),
    ] = None,
    measure: Annotated[
        KeynessMeasure,
        Field(
            description="Мера для сортировки: log_likelihood - значимость различия, "
            "log_ratio - во сколько раз слово чаще"
        ),
    ] = "log_likelihood",
    positive: Annotated[
        bool,
        Field(description="Слова, которые чаще в тексте; false - которые чаще в эталоне"),
    ] = True,
    min_freq: Annotated[
        int, Field(description="Наименьшая частота слова там, где оно чаще", ge=1)
    ] = 2,
    n: Annotated[
        int,
        Field(
            description="Длина N-грамм: 1 - слова, 2-3 - словосочетания подряд внутри "
            "предложения, только с текстом-эталоном; с lemmatize это сочетания лемм "
            "(«в консерватория»), и kwic находит их с by_lemma=true",
            ge=1,
            le=3,
        ),
    ] = 1,
    lemmatize: Annotated[
        bool,
        Field(description="Сравнивать леммы; с частотным словарем леммы сравниваются всегда"),
    ] = True,
    top_n: Annotated[int, Field(description="Число ключевых слов в ответе", ge=1, le=200)] = 20,
) -> dict[str, Any]:
    """Найти ключевые слова текста - слова, которые в нем значимо чаще (или реже), чем в эталоне.

    Используйте, чтобы понять, чем лексика текста отличается от обычного языка (эталон по умолчанию - частотный словарь, его нужно скачать командой ruts-mcp download) или от другого текста (reference или reference_path). Слова сравниваются в нижнем регистре и с е вместо ё, леммы - ruMorph в контексте предложения; с n от 2 сравниваются словосочетания из n слов подряд, только с текстом-эталоном; словосочетание не переходит через конец предложения и границу текстов ссылки-запроса ruts://datasets/...?<фильтры>. Со словарем числа, слова с латиницей и сокращения без своей статьи, которые ruMorph раскрывает в другое слово (тов., г.), отбрасываются, а слово вне словаря получает его наименьшую частоту (freq_reference около 37): имена, термины и опечатки попадают в ключевые слова. Статьи словаря, которые лемматизатор не дает (во, со), в слова, которые чаще в эталоне, не попадают: в тексте эти формы относятся к леммам в и с.

    В результате "n_words" - число слов текста, которые сравниваются с эталоном, "reference" - эталон, "measure" - мера сортировки и как ее читать, "keywords" - слова по убыванию меры: частота в тексте "freq_target" и в эталоне "freq_reference", они же на миллион слов "ipm_target" и "ipm_reference", логарифм правдоподобия "g2" (значимость, со знаком минус - слово чаще в эталоне) с p-значением "p_value", Log Ratio "log_ratio" (размер эффекта; при нулевой частоте в эталоне - оценка с поправкой 0,5, бывает меньше 0) и значение меры "score". p_value не поправлено на число проверенных слов: надежнее p < 0,0001 (g2 от 15,13). Ключ "warnings" - предупреждения: текст не на русском языке, ключевых слов нет, у ключевых слов p_value от 0,05.
    """
    load_corpus("keyness")
    from anyts.constants import G2_CRITICAL_VALUES
    from ruts.corpus import keyness as ruts_keyness
    from ruts.datasets.freq2011 import CORPUS_SIZE
    from ruts.exceptions import DatasetNotFoundError, SourceError

    sources = read_sources(text, path)
    text = "\n\n".join(item.text for item in sources)
    warnings = language_warnings(text)
    target: Any
    source: Any
    n_words: int | None = None
    if reference is None and not reference_path:
        source = freq_dict()
        if freq_dict_damaged(source):
            raise ToolError(damaged_warning(FREQ_DICT_TITLE, "ключевые слова не посчитаны"))
        try:
            source.check_data()
        except DatasetNotFoundError:
            raise ToolError(
                missing_warning(FREQ_DICT_TITLE, "ключевые слова не посчитаны")
                + "; эталоном может быть и другой текст (reference)"
            ) from None
        # Слова строки ruTS разбирает в контексте предложений и приводит к статьям словаря
        target = text
        title = f"частотный словарь Ляшевской и Шарова (НКРЯ, {CORPUS_SIZE // 1_000_000} млн слов)"
    else:
        references = read_sources(reference or "", reference_path, "Эталон")
        warnings += [
            f"Эталон: {warning}"
            for warning in language_warnings("\n\n".join(item.text for item in references))
        ]
        # Списки предложений: N-граммы ruTS не пересекают границ списков
        target = [sent for item in sources for sent in sentence_words(item.text, lemmatize)]
        source = [sent for item in references for sent in sentence_words(item.text, lemmatize)]
        n_words = sum(map(len, target))
        n_reference = sum(map(len, source))
        if not n_words or not n_reference:
            raise ToolError(f"В {'тексте' if not n_words else 'эталоне'} нет слов")
        title = f"текст-эталон, {plural(n_reference, WORD_FORMS)}"
    search = partial(ruts_keyness, target, source, measure=measure, positive=positive, n=n)
    with ruts_errors():
        try:
            found = search(min_freq=min_freq, top_n=top_n)
        # Со словарем пустым бывает только текст без его статей; с эталоном - N-граммы короче n
        except SourceError:
            if n_words is not None:
                raise
            raise ToolError(
                "Со словарем сравниваются только слова из кириллических букв, а в тексте их "
                "нет: числа и латиница отбрасываются; эталоном может быть другой текст "
                "(reference)"
            ) from None
        rare = not found and min_freq > 1 and search(top_n=1)
        if n_words is None:
            # ipm_target - на миллион сравниваемых слов; положительное ключевое слово есть всегда
            counted = next((item for item in found if item.freq_target), None)
            counted = counted or ruts_keyness(target, source, top_n=1)[0]
            n_words = round(counted.freq_target / counted.ipm_target * 1_000_000)
    if rare:
        warnings.append(f"Ключевых слов с частотой от {min_freq} нет: уменьшите min_freq")
    elif not found:
        direction = "чаще" if positive else "реже"
        warnings.append(f"Слов, которые в тексте {direction}, чем в эталоне, нет")
    critical = ", ".join(f"{value} - p < {level}" for level, value in G2_CRITICAL_VALUES.items())
    keywords: list[dict[str, Any]] = [
        # ruTS склеивает слова N-граммы через «_», в ответе они через пробел, как в тексте
        {"word": keyword.word.replace("_", " ") if n > 1 else keyword.word}
        | {field: clean(getattr(keyword, field)) for field in KEYWORD_FIELDS}
        for keyword in found
    ]
    weak = [item["word"] for item in keywords if (item["p_value"] or 0) >= SIGNIFICANCE]
    if weak:
        warnings.append(
            f"Ключевые слова с p_value от {SIGNIFICANCE}: {', '.join(weak)} - их отличие от "
            "эталона может быть случайным; надежнее ключевые слова текста подлиннее"
        )
    return {
        "n_words": n_words,
        "reference": title,
        "measure": f"{measure}: {KEYNESS_MEASURES[measure].format(critical=critical)}",
        "keywords": keywords,
        "warnings": warnings,
    }


def auto_window(sizes: dict[str, list[int]]) -> int:
    """
    Размер окна по длине текстов

    Аргументы:
        sizes (dict[str, list[int]]): Корпус - число слов в каждом тексте

    Вывод:
        int: Не больше 1000 слов и такой, чтобы в каждом корпусе было хотя бы 10 окон,
            а самый короткий текст делился хотя бы на два; если слов на 10 окон не хватает -
            столько окон, сколько дает наименьшее, в 100 слов

    Пример использования:
        >>> [auto_window({"A": [words], "B": [words]}) for words in (228, 950, 1500, 100_000)]
        [114, 105, 150, 1000]
        >>> auto_window({"A": [600] * 4, "B": [5000]})
        200
    """
    shortest = min(n for counts in sizes.values() for n in counts if n)

    def windows(size: int) -> list[int]:
        return [min(TEST_WINDOWS, sum(n // size for n in counts)) for counts in sizes.values()]

    limit = shortest // max(2, ceil(shortest / AUTO_WINDOW))
    sizes_down = range(limit, MIN_WINDOW, -1)
    return next((size for size in sizes_down if windows(size) == windows(MIN_WINDOW)), MIN_WINDOW)


def coverage_warnings(
    windows: dict[str, list[list[str]]], sizes: dict[str, list[int]], size: int | None
) -> list[str]:
    """
    Предупреждения о том, какая часть корпусов не сравнивается

    Описание:
        Тексты без окон (короче окна или без слов), слова остатков и таких текстов,
        если их больше 10 % слов корпуса, и при сравнении текстов целиком - средняя длина текстов корпусов, различающаяся больше чем
        в 1,25 раза

    Аргументы:
        windows (dict[str, list[list[str]]]): Корпус - окна каждого текста
        sizes (dict[str, list[int]]): Корпус - число слов каждого текста
        size (int): Размер окна в словах; None - тексты целиком

    Вывод:
        list[str]: Предупреждения
    """
    warnings = []
    for label, items in windows.items():
        dropped = sum(1 for item in items if not item)
        if dropped:
            reason = "без слов" if size is None else f"короче окна в {plural(size, WORD_FORMS)}"
            warnings.append(
                f"Не вошли в сравнение тексты корпуса {label} {reason}: {dropped} из {len(items)}"
            )
        if size is not None:
            total = sum(sizes[label])
            lost = total - sum(map(len, items)) * size
            if lost > LOST_SHARE * total:
                where = "остатках текстов" + (" и в текстах" if dropped else "")
                advice = (
                    "окно поменьше теряет меньше текста"
                    if size > MIN_WINDOW
                    else f"окно меньше {MIN_WINDOW} слов не задается, тексты целиком сравнивает "
                    "whole_texts=true"
                )
                warnings.append(
                    f"Не вошли в сравнение слова корпуса {label} в {where} короче окна в "
                    f"{plural(size, WORD_FORMS)}: {lost} из {plural(total, GENITIVE_WORD_FORMS)}; "
                    f"{advice}"
                )
    if size is None:
        means = {
            label: sum(counts) / sum(1 for count in counts if count)
            for label, counts in sizes.items()
        }
        if max(means.values()) > WINDOW_RATIO * min(means.values()):
            warnings.append(
                f"Средняя длина текста в A - {plural(round(means['A']), WORD_FORMS)}, "
                f"в B - {means['B']:.0f}: "
                "признаки, которые зависят от длины текста (лексическое разнообразие, доли "
                "и частоты слов), различаются и из-за нее; чтобы сравнивать отрывки одной "
                "длины, сравнивайте окнами (whole_texts=false)"
            )
    return warnings


def compare_texts(
    a: Annotated[
        tuple[str, ...],
        Field(description="Тексты первого корпуса (A)", max_length=MAX_TEXTS),
    ] = (),
    b: Annotated[
        tuple[str, ...],
        Field(description="Тексты второго корпуса (B)", max_length=MAX_TEXTS),
    ] = (),
    a_paths: Annotated[
        tuple[str, ...],
        Field(
            description="Абсолютные пути к файлам с текстами корпуса A или ссылки "
            "ruts://datasets/... из find_texts, вместе с a или вместо; ссылка-запрос дает "
            "все свои тексты отдельными текстами корпуса",
            max_length=MAX_TEXTS,
        ),
    ] = (),
    b_paths: Annotated[
        tuple[str, ...],
        Field(
            description="Абсолютные пути к файлам с текстами корпуса B или ссылки "
            "ruts://datasets/... из find_texts, вместе с b или вместо; ссылка-запрос дает "
            "все свои тексты отдельными текстами корпуса",
            max_length=MAX_TEXTS,
        ),
    ] = (),
    window: Annotated[
        int | None,
        Field(
            description="Размер окна в словах; не задано - не больше 1000 и такой, чтобы "
            "в каждом корпусе было хотя бы 10 окон, а самый короткий текст делился хотя бы на "
            "два, но не меньше 100. Если в обоих корпусах меньше 8 окон, значимых различий не "
            "бывает, а чем окон больше, тем чаще различаются и отрывки одного текста: из намного "
            "более длинного текста лучше взять отрывок длиной с короткий",
            ge=MIN_WINDOW,
            le=10_000,
        ),
    ] = None,
    whole_texts: Annotated[
        bool,
        Field(description="Сравнивать тексты целиком, без окон; нужно хотя бы по два текста"),
    ] = False,
    top_n: Annotated[
        int, Field(description="Число признаков с наибольшим различием", ge=1, le=200)
    ] = 15,
) -> dict[str, Any]:
    """Сравнить два корпуса текстов по признакам стиля и найти, чем они различаются сильнее всего.

    Используйте для атрибуции авторства, сравнения жанров, переводов, текстов человека и модели. Тексты режутся подряд на окна ровно по window слов (whole_texts - тексты целиком), у каждого окна считаются 190 признаков ruTS, и распределения признака в корпусах A и B сравниваются. Остаток текста короче окна и текст короче окна отбрасываются: ответ предупреждает о таких текстах и о потере больше 10 % слов корпуса на остатках. Для сравнения нужно хотя бы по два окна в каждом корпусе. Больше всего времени занимает синтаксический разбор: два корпуса по 250 тысяч символов сравниваются около 10 секунд, по 500 тысяч - около 16. Тексты из файлов передавайте через a_paths и b_paths.

    Признаки по префиксам: basic_ - доли длинных, сложных, одно- и многосложных слов, букв, пробелов и знаков, буквы и слоги на слово; readability_ - формулы удобочитаемости; diversity_ - меры лексического разнообразия; morph_ - доли частей речи, отрицаний и кратких форм от слов (morph_pos_NOUN, morph_polarity_Neg, morph_style_variant_Short) и значений остальных признаков внутри признака (morph_case_Gen, morph_tense_Past); sents_ - средняя длина предложения в словах, ее стандартное отклонение, коэффициент вариации и автокорреляция соседних длин; punct_ - знаки по типам на 1000 слов и доля буквы ё; cohesion_ - статистики связности: повторы между предложениями, местоимения, данность, повтор времени и вида, коннекторы на 1000 слов; syntax_ - статистики группы syntax: длина зависимостей, форма дерева, клаузы и индексы L2SCA, цепочки, обороты, пассив, порядок слов, схожесть соседних предложений.

    В результате "window" - размер окна (null - тексты целиком), "n_windows" и "n_texts" - число окон и текстов в A и B, "features" - признаки по убыванию модуля дельты Клиффа, сначала значимые (p_holm < 0,05), при равной дельте - по относительной разности медиан: средние по окнам "mean_a" и "mean_b", разность медиан A - B "median_diff" с 95% бутстрэп-интервалом "ci_low" - "ci_high", дельта Клиффа "cliff_delta" (от -1 до 1: доля пар окон, где в A больше, минус доля, где меньше; по модулю от 0,147 - малый, от 0,33 - средний, от 0,474 - большой эффект, Romano и др. 2006) и p-значение U-критерия Манна-Уитни с поправкой Холма на число признаков "p_holm". Окна одного текста не независимы: p_holm считает их независимыми и занижено, если текстов в корпусе мало, а бутстрэп-интервал берет целые тексты и при одном тексте в корпусе не определен. Ключ "warnings" - предупреждения: корпус не на русском языке, тексты корпусов разной длины при whole_texts, тексты или их остатки не вошли в сравнение, в корпусе один текст, один текст намного длиннее другого, в корпусе мало окон, ни одно различие не значимо.
    """
    load_corpus("compare")
    from ruts import WordsExtractor
    from ruts.corpus import compare_corpora, split_windows

    warnings = []
    corpora = {}
    for label, texts, paths in (("A", a, a_paths), ("B", b, b_paths)):
        name = f"Корпус {label}"
        corpus = [prepare_text(text, name, check=False) for text in texts]
        for path in paths:
            corpus += [prepare_text(text, name, check=False) for text in read_texts(path, name)]
        if not corpus:
            raise ToolError(
                f"{name} пуст: передайте тексты в {label.lower()} или пути к файлам "
                f"в {label.lower()}_paths"
            )
        check_length(sum(map(len, corpus)), name)
        warnings += [f"{name}: {warning}" for warning in language_warnings("\n\n".join(corpus))]
        corpora[label] = corpus
    words = WordsExtractor()
    sizes = {
        label: [len(words.extract(text)) for text in corpus] for label, corpus in corpora.items()
    }
    for label, counts in sizes.items():
        if not sum(counts):
            raise ToolError(f"Корпус {label}: в текстах нет слов")
    if whole_texts:
        size = None
    elif window is not None:
        size = window
    else:
        size = auto_window(sizes)
    with ruts_errors():
        windows = {
            label: [split_windows(text, window=size) for text in corpus]
            for label, corpus in corpora.items()
        }
    n_windows = {label.lower(): sum(map(len, items)) for label, items in windows.items()}
    if min(n_windows.values()) < 2:
        if size is None:
            advice = (
                "передайте хотя бы по два текста со словами в каждый корпус или сравнивайте "
                "окнами (whole_texts=false)"
            )
        elif size > MIN_WINDOW:
            advice = (
                f"тексты коротки для окна в {plural(size, WORD_FORMS)}: задайте window "
                f"поменьше (не меньше {MIN_WINDOW}), добавьте текстов или сравните тексты целиком "
                "(whole_texts=true)"
            )
        else:
            advice = (
                f"тексты коротки даже для наименьшего окна в {MIN_WINDOW} слов: сравните тексты "
                "целиком (whole_texts=true, нужно хотя бы по два текста в корпусе) или, если "
                "текстов меньше, сравните результаты analyze_text"
            )
        raise ToolError(
            f"Окон в A - {n_windows['a']}, в B - {n_windows['b']}: для сравнения распределений "
            f"нужно хотя бы два окна в каждом корпусе; {advice}"
        )
    warnings += coverage_warnings(windows, sizes, size)
    with ruts_errors():
        table = compare_corpora(corpora["A"], corpora["B"], window=size, labels=("A", "B"))
    n_texts = {"a": int(table["n_texts_A"].max()), "b": int(table["n_texts_B"].max())}
    for label, count in n_texts.items():
        if count < 2:
            warnings.append(
                f"В корпусе {label.upper()} один текст: интервал разности медиан не определен, "
                "а p_holm считает окна одного текста независимыми и занижено; различия могут "
                "быть особенностями текста, а не корпуса"
            )
    significant = (table["p_holm"] < SIGNIFICANCE).any()
    lengths = {label: sum(counts) for label, counts in sizes.items()}
    short, long = sorted(lengths, key=lengths.__getitem__)
    if (
        size
        and significant
        and max(n_texts.values()) == 1
        and lengths[long] >= LENGTH_RATIO * lengths[short]
    ):
        warnings.append(
            f"Текст {long} намного длиннее текста {short}: при такой разнице часто значимо "
            "различаются и отрывки одного текста; надежнее сравнивать тексты примерно одной "
            f"длины, от {TEST_WORDS} слов: возьмите отрывок текста {long}"
        )
    if not significant:
        # При сравнении окнами слова вне окон не сравниваются
        n_words = min(n_windows.values()) * size if size else min(map(sum, sizes.values()))
        more = "больше текста" if size else "больше текстов"
        warnings.append(
            f"Ни одно различие не значимо после поправки Холма (p_holm < {SIGNIFICANCE}): окон "
            f"в A - {n_windows['a']}, в B - {n_windows['b']}. "
            + (
                f"Такой объем не доказывает, что корпуса схожи: нужно {more}, а дельта Клиффа - "
                "грубая оценка"
                if min(n_windows.values()) < ENOUGH_WINDOWS or n_words < ENOUGH_WORDS
                else "Текста достаточно, и различий между корпусами не найдено"
            )
        )
    if (
        size
        and min(n_windows.values()) < TEST_WINDOWS
        and lengths[short] >= TEST_WORDS
        and (default := auto_window(sizes)) < size
    ):
        warnings.append(
            "Для критерия мало окон: этим текстам больше подходит окно по умолчанию, "
            f"{plural(default, WORD_FORMS)}"
        )
    scale = table[["mean_A", "mean_B"]].abs().max(axis=1)
    # Порядок ruTS - значимые первыми, внутри по модулю дельты; при равной дельте - разность медиан
    ordered = table.assign(
        significant=table["p_holm"] < SIGNIFICANCE,
        delta=table["cliff_delta"].abs(),
        relative=(table["median_diff"].abs() / scale).fillna(0),
    ).sort_values(
        ["significant", "delta", "relative"], ascending=False, na_position="last", kind="stable"
    )
    shown = ordered.head(top_n)
    last = shown.iloc[-1]
    rest = ordered.iloc[top_n:]
    hidden = int(
        ((rest["delta"] == last["delta"]) & (rest["significant"] == last["significant"])).sum()
    )
    if hidden and last["delta"]:
        warnings.append(
            f"Еще {plural(hidden, FEATURE_FORMS)} с тем же модулем дельты Клиффа "
            f"{clean(float(last['delta']))} - за пределами top_n: при равной дельте признаки "
            "упорядочены по относительной разности медиан; больше признаков дает top_n"
        )
    return {
        "window": size,
        "n_windows": n_windows,
        "n_texts": n_texts,
        "features": [
            {"feature": feature}
            | {field: clean(float(row[column])) for field, column in COMPARISON_FIELDS.items()}
            for feature, row in shown.iterrows()
        ],
        "warnings": warnings,
    }
