from ..analysis import (
    NO_WORDS_WARNING,
    Analysis,
    GroupResult,
    NormsGenre,
    StatsWarning,
    clean,
    reason_warnings,
    sentence_warnings,
    stat,
)

MIN_SENTS = 30
# Нормы ступеней сняты с текстов от 100 слов: признаки текста короче, особенно MTLD, с ними не сравнить
MIN_NORM_WORDS = 100
NORMS_GENRES = {"fiction": "художественные тексты", "textbook": "учебные тексты"}
DEFAULT_NORMS_GENRE: NormsGenre = "fiction"

READABILITY_STATS = {
    "consensus_grade": "Сводный класс: медиана формул класса и индекса Флеша, переведенного "
    "в класс; число лет обучения, нужное для понимания текста",
    "flesch_kincaid_grade": "Тест Флеша-Кинкайда: число лет обучения по длине предложений "
    "в словах и слов в слогах",
    "flesch_reading_ease": "Индекс Флеша: номинально от 0 до 100, чем выше, тем легче текст; "
    "прочтение по шкале Флеша",
    "coleman_liau_index": "Индекс Колман-Лиау: число лет обучения по буквам и предложениям "
    "на 100 слов",
    "smog_index": "Индекс SMOG: число лет обучения по словам от {smog_syllables} слогов "
    "на предложение",
    "automated_readability_index": "Автоматический индекс удобочитаемости (ARI): число лет "
    "обучения по длине слов в буквах и предложений в словах",
    "lix": "Индекс LIX: средняя длина предложения плюс процент слов от {lix_letters} букв; "
    "прочтение по шкале Бьёрнссона",
    "rix": "Индекс RIX: слова от {lix_letters} букв на предложение; прочтение по классам "
    "Андерсона",
    "sis_grade": "Формула Соловьёва, Иванова, Солнышкиной (2023): класс школы по средней "
    "длине слова в буквах и предложения в словах",
    "matskovsky_index": "Формула Мацковского (1976), первая для русского языка: чем выше, "
    "тем сложнее текст; шкалы у нее нет",
    "tuldava": "Формула Тулдавы (1975): слоги на слово, умноженные на десятичный логарифм "
    "длины предложения в словах; чем выше, тем сложнее текст; шкалы у нее нет",
    "dale_chall_index": "Индекс Дейла-Чейла в адаптации plainrussian: число лет обучения "
    "по доле слов от {smog_syllables} слогов и длине предложений",
    "gunning_fog_index": "Индекс Ганнинга в адаптации plainrussian: число лет обучения "
    "по длине предложений и доле слов от {smog_syllables} слогов",
    "reading_time": "Время чтения в минутах при скорости {speed} слов в минуту",
}
FORMULAS = tuple(name for name in READABILITY_STATS if name != "reading_time")
SENTENCE_LEVELS = ("level_words_per_sent", "level_consensus_grade")
LEVEL_REASONS = {"level_mtld": "каждое слово текста встречается один раз"}


def readability_group(analysis: Analysis) -> GroupResult:
    """
    Метрики удобочитаемости текста с переводом в класс школы и возраст читателя

    Описание:
        Метрики ReadabilityStats из ruTS с пресетом коэффициентов из настроек;
        числа словами не считаются, и у текста из одних чисел группа пуста.
        Сводный класс идет первым. Прочтение метрики дает ruTS (describe):
        формулы класса - ступень обучения и возраст, индекс Флеша, LIX и RIX -
        полоса своей шкалы; у формул Мацковского и Тулдавы и времени чтения
        шкалы нет. Затем идут признаки с нормами школьных ступеней (level_*,
        level_norms_stats). Текст короче 30 предложений получает
        предупреждение: формулы на нем неустойчивы

    Аргументы:
        analysis (Analysis): Текст и настройки

    Вывод:
        tuple[dict[str, Any], list[str]]: Имя метрики ruTS - ее значение, прочтение
            и описание; предупреждения

    Пример использования:
        >>> stats, warnings = readability_group(Analysis("Мама мыла раму."))
        >>> stats["consensus_grade"]["interpretation"]
        '1-3-й класс (6-8 лет)'
    """
    from ruts import ReadabilityStats
    from ruts.exceptions import SourceError

    try:
        rs = ReadabilityStats(analysis.text, preset=analysis.options.preset)
    except SourceError:
        return {}, [NO_WORDS_WARNING.format(group="readability")]
    values = rs.get_stats()
    params = {
        "smog_syllables": rs.smog_complex_syl_factor,
        "lix_letters": rs.lix_long_word_letter_factor,
        "speed": rs.reading_speed,
    }
    stats = {
        name: stat(values[name], description.format(**params), interpretation=rs.describe(name))
        for name, description in READABILITY_STATS.items()
    }
    level_stats, warnings = level_norms_stats(
        analysis, values["consensus_grade"], n_words=rs.bs.n_words
    )
    warnings += sentence_warnings(rs.bs.n_words / rs.bs.n_sents, (*FORMULAS, *SENTENCE_LEVELS))
    if rs.bs.n_sents < MIN_SENTS:
        warnings.append(
            StatsWarning(
                f"Предложений в тексте: {rs.bs.n_sents}, меньше {MIN_SENTS}. Формулы "
                "удобочитаемости опираются на среднюю длину предложения, исходный SMOG - "
                "на выборку из 30 предложений: на коротком тексте значения неустойчивы, "
                "включая сводный класс, это грубая оценка",
                (*FORMULAS, "level_consensus_grade"),
            )
        )
    return stats | level_stats, warnings


def level_norms_stats(analysis: Analysis, consensus_grade: float, *, n_words: int) -> GroupResult:
    """
    Признаки текста с прочтением по нормам школьной ступени

    Описание:
        Признаки level_features из ruTS - длина предложения и слова, доля слов
        от пяти слогов, MTLD и, с классом читателя, сводный класс - против
        квартилей текстов жанра norms_genre на ступени класса читателя, а без
        него - на ступени сводного класса, с предупреждением, что она может быть
        другой. Без жанра нормы берутся для fiction, тоже с предупреждением. У
        ступени без норм признаков нет, есть предупреждение

    Аргументы:
        analysis (Analysis): Текст и настройки
        consensus_grade (float): Сводный класс текста
        n_words (int): Слова текста без чисел

    Вывод:
        tuple[dict[str, Any], list[str]]: level_ и имя признака ruTS - его значение,
            прочтение, ступень, жанр, норма (квартили) и описание; предупреждения

    Пример использования:
        >>> stats, _ = level_norms_stats(Analysis("Мама мыла раму."), 0.0, n_words=3)
        >>> stats["level_words_per_sent"]["interpretation"], stats["level_words_per_sent"]["stage"]
        ('ниже нормы ступени', '1-3-й класс (6-8 лет)')
    """
    from ruts.constants import LEVEL_NORMS_DESC
    from ruts.readability_stats import (
        describe_level_norm,
        grade_to_age,
        level_features,
        level_norms,
    )

    options = analysis.options
    genre = options.norms_genre or DEFAULT_NORMS_GENRE
    grade = consensus_grade if options.reader_grade is None else options.reader_grade
    stage = grade_to_age(grade)
    norms = level_norms(grade, genre=genre)
    names = [f"level_{name}" for name in LEVEL_NORMS_DESC]
    warnings: list[str] = []
    if norms is None:
        missing = (
            f"Норм ступени {stage} для жанра {genre} ({NORMS_GENRES[genre]}) в ruTS нет: "
            "признаки level_* не посчитаны"
        )
        if options.norms_genre is None and level_norms(grade, genre="textbook"):
            missing += (
                "; norms_genre не задан, а для учебных текстов (textbook) нормы этой ступени есть"
            )
        warnings.append(StatsWarning(missing, names))
    elif options.norms_genre is None:
        warnings.append(
            StatsWarning(
                f"norms_genre не задан, и нормы взяты для жанра {genre} ({NORMS_GENRES[genre]}): "
                "для учебного текста задайте textbook",
                names,
            )
        )
    if options.reader_grade is None:
        warnings.append(
            StatsWarning(
                "Ступень норм взята по сводному классу, а он учебные тексты завышает "
                "и художественные тексты старших классов занижает: у читателей ступень может быть "
                "другой. Задайте reader_grade - класс, для которого написан текст: без него нет и "
                "level_consensus_grade",
                names,
            )
        )
    if norms is None:
        return {}, warnings
    stats = {}
    for name, value in level_features(analysis.text).items():
        # Без класса читателя ступень взята по самому сводному классу
        if name == "consensus_grade" and options.reader_grade is None:
            continue
        value, (low, high) = clean(value), norms[name]
        stats[f"level_{name}"] = stat(
            value,
            f"{LEVEL_NORMS_DESC[name]} против norm - квартилей текстов школьной ступени stage "
            "жанра genre; числа словами не считаются",
            interpretation=None
            if value is None
            else describe_level_norm(name, value, grade, genre=genre),
            details={"stage": stage, "genre": genre, "norm": [low, high]},
        )
    if n_words < MIN_NORM_WORDS:
        warnings.append(
            StatsWarning(
                f"Слов в тексте: {n_words}, меньше {MIN_NORM_WORDS}. Нормы ступеней сняты "
                f"с текстов от {MIN_NORM_WORDS} слов: признаки level_*, особенно MTLD, с ними "
                "сравнивать не стоит",
                stats,
            )
        )
    return stats, warnings + reason_warnings(stats, LEVEL_REASONS)
