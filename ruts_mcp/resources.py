from collections.abc import Iterable
from math import inf, nextafter

from .data import (
    FREQ_DICT_TITLE,
    STRESS_DICT_TITLE,
    download_hint,
    freq_dict,
    freq_dict_damaged,
    stress_dict,
)
from .groups.readability import NORMS_GENRES
from .inputs import load_ruts
from .settings import Settings


def bound(value: float) -> tuple[float, bool]:
    """
    Граница полосы шкалы ruTS: число и входит ли оно в полосу

    Описание:
        Полоса «больше X» в ruTS начинается со следующего за X числа
        (nextafter(X, inf)): если короткая запись есть только у числа перед
        границей, граница читается как это число без включения

    Аргументы:
        value (float): Нижняя граница полосы

    Вывод:
        tuple[float, bool]: Граница для чтения и входит ли она в полосу

    Пример использования:
        >>> bound(90), bound(nextafter(7, inf))
        ((90, True), (7.0, False))
    """
    below = nextafter(value, -inf)
    if float(f"{value:.10g}") != value and float(f"{below:.10g}") == below:
        return below, False
    return value, True


def number(value: float) -> str:
    """Число для таблицы: без лишних нулей, с запятой"""
    return f"{value:g}".replace(".", ",")


def scale_table(header: str, bands: Iterable[tuple[float, str]]) -> str:
    """
    Таблица Markdown полос шкалы ruTS с интервалами значений

    Аргументы:
        header (str): Заголовок столбца полос
        bands (list[tuple[float, str]]): Нижние границы и полосы по убыванию, последняя
            полоса открыта вниз

    Вывод:
        str: Таблица: интервал значений полосы и сама полоса

    Пример использования:
        >>> print(scale_table("Норма", [(nextafter(7, inf), "выше"), (5, "норма"), (0, "ниже")]))
        | Интервал | Норма |
        |---|---|
        | (7; ∞) | выше |
        | [5; 7] | норма |
        | (-∞; 5) | ниже |
    """
    bands = list(bands)
    rows = [f"| Интервал | {header} |", "|---|---|"]
    for index, (value, label) in enumerate(bands):
        lower = "(-∞" if index == len(bands) - 1 else "[{}" if bound(value)[1] else "({}"
        lower = lower.format(number(bound(value)[0]))
        if index:
            upper_value, upper_in_previous = bound(bands[index - 1][0])
            upper = f"{number(upper_value)}{')' if upper_in_previous else ']'}"
        else:
            upper = "∞)"
        rows.append(f"| {lower}; {upper} | {label} |")
    return "\n".join(rows)


def readability_scales() -> str:
    """
    Шкалы прочтения метрик удобочитаемости ruTS

    Описание:
        Таблица классов и возраста читателя для формул класса и сводного
        класса, полосы индекса Флеша, LIX и RIX и нормы школьных ступеней по
        жанрам - по данным ruTS (GRADE_AGE_LEVELS, READING_EASE_LEVELS,
        LIX_LEVELS, RIX_LEVELS, LEVEL_NORMS)

    Вывод:
        str: Текст Markdown
    """
    load_ruts()
    from ruts import ReadabilityStats
    from ruts.constants import (
        GRADE_AGE_LEVELS,
        LEVEL_NORMS,
        LEVEL_NORMS_DESC,
        POSTGRADUATE_LEVEL,
        READABILITY_GRADE_STATS,
        READABILITY_STATS_DESC,
    )

    formulas = ", ".join(READABILITY_STATS_DESC[name] for name in READABILITY_GRADE_STATS)
    grades = ["| Лет обучения | Ступень | Возраст |", "|---|---|---|"]
    grades += [
        f"| {f'до {last}' if index == 0 else f'{first}-{last}'} | {stage} | {age} |"
        for index, (first, last, stage, age) in enumerate(GRADE_AGE_LEVELS)
    ]
    grades.append(f"| больше {GRADE_AGE_LEVELS[-1][1]} | {' | '.join(POSTGRADUATE_LEVEL)} |")
    sections = [
        "# Шкалы удобочитаемости ruTS",
        "## Класс и возраст читателя",
        f"Формулы класса ({formulas}) и сводный класс дают число лет обучения, нужное для "
        "понимания текста; у простых текстов оно бывает ниже нуля. Число округляется "
        "арифметически (6,5 - до 7) и читается по таблице:",
        "\n".join(grades),
        f"## {READABILITY_STATS_DESC['flesch_reading_ease']}",
        "Номинально от 0 до 100, чем выше, тем легче текст:",
        scale_table("Уровень", ReadabilityStats.level_scales["flesch_reading_ease"]),
        f"## {READABILITY_STATS_DESC['lix']}",
        scale_table("Тексты", ReadabilityStats.level_scales["lix"]),
        f"## {READABILITY_STATS_DESC['rix']}",
        "Классы по таблице Андерсона; 12-го класса в российской школе нет, он входит в 11-й:",
        scale_table("Класс", ReadabilityStats.level_scales["rix"]),
        "## Нормы школьных ступеней",
        "Признаки level_* группы readability сравниваются с квартилями q1-q3 текстов жанра "
        "на ступени класса: ниже q1 - ниже нормы ступени, выше q3 - выше нормы.",
    ]
    stages = {first: stage for first, _, stage, _ in GRADE_AGE_LEVELS}
    header = " | ".join(LEVEL_NORMS_DESC.values())
    for genre, title in NORMS_GENRES.items():
        rows = [f"| Ступень | {header} |", "|---" * (len(LEVEL_NORMS_DESC) + 1) + "|"]
        rows += [
            f"| {stages[first]} | "
            + " | ".join(f"{low}-{high}" for low, high in norms.values())
            + " |"
            for first, norms in LEVEL_NORMS[genre].items()
        ]
        sections += [f"### {genre}: {title}", "\n".join(rows)]
    return "\n\n".join(sections) + "\n"


def style_norms() -> str:
    """
    Нормы SEO-сервисов для метрик стиля ruTS

    Описание:
        Полосы STYLE_NORMS, по которым читает метрики StyleStats.describe

    Вывод:
        str: Текст Markdown
    """
    load_ruts()
    from ruts.constants import STYLE_NORMS, STYLE_STATS_DESC

    sections = [
        "# Нормы стиля ruTS",
        "Нормы - ориентиры SEO-сервисов для текстов сайтов в несколько сотен слов: на коротких "
        "текстах тошнота неинформативна, к художественной прозе нормы неприменимы. "
        "У заспамленности, естественности по Ципфу и маркеров канцелярита норм нет.",
    ]
    for name, bands in STYLE_NORMS.items():
        sections += [f"## {name}: {STYLE_STATS_DESC[name]}", scale_table("Прочтение", bands)]
    return "\n\n".join(sections) + "\n"


def data_status() -> str:
    """
    Какие словари сервера скачаны

    Вывод:
        str: Текст Markdown с каталогом данных, состоянием словарей
            и командой, которая их скачивает, если они не скачаны или повреждены
    """
    load_ruts()
    dictionary = freq_dict()
    if dictionary.filepath:
        dictionary_state = "поврежден" if freq_dict_damaged(dictionary) else "скачан"
    else:
        dictionary_state = "не скачан"
    stresses = stress_dict().filepath is not None
    rows = [
        "| Данные | Группы и инструменты | Состояние |",
        "|---|---|---|",
        f"| {FREQ_DICT_TITLE} | lexical, keyness | {dictionary_state} |",
        f"| {STRESS_DICT_TITLE} | verse, visualize (rhythm) | "
        f"{'скачан' if stresses else 'не скачан'} |",
    ]
    hint = ""
    if dictionary_state == "поврежден":
        hint = f"{download_hint('словари заново', '--force')}. "
    elif dictionary_state == "не скачан" or not stresses:
        hint = f"{download_hint('словари')}. "
    return (
        "# Данные ruTS-mcp\n\n"
        f"Каталог данных: {Settings.from_env().data_dir}\n\n"
        + "\n".join(rows)
        + f"\n\n{hint}Наборы данных find_texts - в ресурсе ruts://datasets.\n"
    )
