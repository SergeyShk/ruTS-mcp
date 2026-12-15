import math

from ..analysis import NO_WORDS_WARNING, Analysis, GroupResult, stat

MIN_SENTS = 30
# Нормы ступеней сняты с текстов от 100 слов: признаки текста короче, особенно MTLD, с ними не сравнить
MIN_NORM_WORDS = 100
# Класс округляется арифметически: от 11.5 - уже вуз, а нормы ступеней ruTS есть только у школы
SCHOOL_END = 11.5
NORMS_GENRES = {"fiction": "художественные тексты", "textbook": "учебные тексты"}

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


def readability_group(analysis: Analysis) -> GroupResult:
    """
    Метрики удобочитаемости текста с переводом в класс школы и возраст читателя

    Описание:
        Метрики ReadabilityStats из ruTS с пресетом коэффициентов из настроек;
        числа словами не считаются, и у текста из одних чисел группа пуста.
        Сводный класс идет первым. Прочтение метрики дает ruTS (describe):
        формулы класса - ступень обучения и возраст, индекс Флеша, LIX и RIX -
        полоса своей шкалы; у формул Мацковского и Тулдавы и времени чтения
        шкалы нет. Затем идут признаки с нормами ступеней ruTS (level_*): длина
        предложения и слова, доля сложных слов, MTLD и, с классом читателя,
        сводный класс сравниваются с квартилями текстов жанра norms_genre на
        ступени класса читателя, а без него - на ступени сводного класса. Нормы есть только у школьных ступеней: у школьной
        ступени без норм признаков нет, и об этом говорит предупреждение, выше
        школы - признаков нет без предупреждения. Текст короче
        30 предложений получает предупреждение: формулы на нем неустойчивы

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
    from ruts.constants import LEVEL_NORMS_DESC
    from ruts.exceptions import SourceError
    from ruts.readability_stats import (
        describe_level_norm,
        grade_to_age,
        level_features,
        level_norms,
    )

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
    options = analysis.options
    grade = values["consensus_grade"] if options.reader_grade is None else options.reader_grade
    stage = grade_to_age(grade)
    genre = NORMS_GENRES[options.norms_genre]
    norms = level_norms(grade, genre=options.norms_genre)
    reader = "класса читателя" if options.reader_grade else "сводного класса текста"
    warnings = []
    if norms is None and grade < SCHOOL_END:
        warnings.append(
            f"Норм ступени {stage} для жанра {options.norms_genre} ({genre}) в ruTS нет: "
            "признаки level_* не посчитаны"
        )
    elif norms is not None:
        for name, value in level_features(analysis.text).items():
            # Без класса читателя нормы выбраны по сводному классу самого текста
            if name == "consensus_grade" and options.reader_grade is None:
                continue
            low, high = norms[name]
            description = (
                f"{LEVEL_NORMS_DESC[name]} по нормам ступени {reader} ({stage}, {genre}): "
                f"квартили - {low}-{high}"
            )
            interpretation = (
                describe_level_norm(name, value, grade, genre=options.norms_genre)
                if math.isfinite(value)
                else None
            )
            stats[f"level_{name}"] = stat(value, description, interpretation=interpretation)
        if analysis.basic.n_words < MIN_NORM_WORDS:
            warnings.append(
                f"Слов в тексте: {analysis.basic.n_words}, меньше {MIN_NORM_WORDS}. Нормы "
                f"ступеней сняты с текстов от {MIN_NORM_WORDS} слов: признаки level_*, особенно "
                "MTLD, с ними сравнивать не стоит"
            )
        if options.norms_genre == "textbook" and options.reader_grade is None:
            warnings.append(
                "Учебные тексты сводный класс завышает, и нормы textbook могут быть взяты для ступени "
                "выше, чем у текста: задайте reader_grade - класс, для которого написан текст"
            )
    if rs.bs.n_sents < MIN_SENTS:
        warnings.append(
            f"Предложений в тексте: {rs.bs.n_sents}, меньше {MIN_SENTS}. Формулы "
            "удобочитаемости опираются на среднюю длину предложения, исходный SMOG - "
            "на выборку из 30 предложений: на коротком тексте значения неустойчивы, "
            "включая сводный класс, это грубая оценка"
        )
    return stats, warnings
