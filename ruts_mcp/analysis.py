import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal, Self

if TYPE_CHECKING:
    from ruts import BasicStats

Preset = Literal["plainrussian", "fiction", "academic"]
NormsGenre = Literal["fiction", "textbook"]
GroupResult = tuple[dict[str, Any], list[str]]

SIGNIFICANT_DIGITS = 4
# Группы lexical, verse и readability не считают числа словами, остальные считают
NO_WORDS_WARNING = "Группа {group} не посчитана: в тексте нет слов, а числа словами не считаются"
UNDEFINED_PREFIX = "Не определены на этом тексте: "
OTHER_REASON = "значение не определено на таком тексте"
SIGNIFICANCE = 0.05
# Символы строк ответа в JSON
RESPONSE_BUDGET = 40_000
# В прозе таких предложений не бывает, а стихотворение из одного предложения бывает
MAX_SENT_WORDS = 100


class StatsWarning(str):
    """
    Предупреждение о некоторых статистиках группы

    Аргументы:
        template (str): Текст с {names} на месте имен статистик, если он их перечисляет
        names (Iterable[str]): Статистики, о которых предупреждение

    Методы:
        only: Предупреждение о статистиках из списка

    Пример использования:
        >>> warning = StatsWarning("Не определены: {names} - текст короткий", ["hdd", "mtld"])
        >>> warning
        'Не определены: hdd, mtld - текст короткий'
        >>> warning.only(["mtld", "ttr"]), warning.only(["ttr"])
        ('Не определены: mtld - текст короткий', None)
    """

    template: str
    names: tuple[str, ...]

    def __new__(cls, template: str, names: Iterable[str]) -> Self:
        names = tuple(names)
        warning = super().__new__(cls, template.replace("{names}", ", ".join(names)))
        warning.template, warning.names = template, names
        return warning

    def only(self, keys: Iterable[str]) -> "StatsWarning | None":
        """Предупреждение о тех своих статистиках, которые есть в keys; None - их нет"""
        names = [name for name in self.names if name in keys]
        return StatsWarning(self.template, names) if names else None


@dataclass(frozen=True)
class Options:
    """
    Настройки групп статистик

    Атрибуты:
        distributions (bool): Добавить распределения в группу basic
        preset (str): Пресет коэффициентов формул удобочитаемости ruTS
        reader_grade (int | None): Класс читателя для норм ступени; None - сводный класс текста
        norms_genre (str | None): Жанр норм ступени ruTS (fiction, textbook); None - fiction
            с предупреждением
        blank_lines (bool): Абзацы связности - части между пустыми строками, а не строки
    """

    distributions: bool = False
    preset: Preset = "plainrussian"
    reader_grade: int | None = None
    norms_genre: NormsGenre | None = None
    blank_lines: bool = False


class Analysis:
    """
    Текст с настройками и объектами ruTS, общими для групп статистик

    Описание:
        Базовые статистики группы basic считаются при первом обращении

    Аргументы:
        text (str): Текст на русском языке
        options (Options): Настройки групп; None - по умолчанию

    Атрибуты:
        text (str): Текст на русском языке
        options (Options): Настройки групп
    """

    def __init__(self, text: str, options: Options | None = None) -> None:
        self.text = text
        self.options = Options() if options is None else options

    @cached_property
    def basic(self) -> "BasicStats":
        """Базовые статистики текста с нормированными долями"""
        from ruts import BasicStats

        return BasicStats(self.text, normalize=True)


def clean(value: Any) -> Any:
    """
    Значение статистики, готовое для JSON

    Описание:
        Дробное число округляется до четырех значащих цифр; nan и бесконечность,
        которых нет в JSON, становятся None. Остальные значения не меняются

    Аргументы:
        value (Any): Значение статистики ruTS

    Вывод:
        Any: Значение для ответа инструмента

    Пример использования:
        >>> clean(0.0061549), clean(1771.13), clean(float("nan")), clean(7)
        (0.006155, 1771.0, None, 7)
    """
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return float(f"{value:.{SIGNIFICANT_DIGITS}g}")
    return value


def plural(number: int, forms: tuple[str, str, str]) -> str:
    """
    Число с существительным, согласованным с ним

    Аргументы:
        number (int): Неотрицательное целое число
        forms (tuple[str, str, str]): Формы существительного при 1, 2 и 5

    Вывод:
        str: Число и существительное через пробел

    Пример использования:
        >>> [plural(number, ("слово", "слова", "слов")) for number in (1, 3, 11, 61, 112, 114)]
        ['1 слово', '3 слова', '11 слов', '61 слово', '112 слов', '114 слов']
    """
    if number % 10 == 1 and number % 100 != 11:
        form = forms[0]
    elif 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        form = forms[1]
    else:
        form = forms[2]
    return f"{number} {form}"


def stat(
    value: Any,
    description: str,
    share: float | None = None,
    interpretation: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Статистика в ответе инструмента

    Аргументы:
        value (Any): Значение статистики
        description (str): Что считает статистика
        share (float): Доля от всех слов или символов; None - без доли
        interpretation (str): Прочтение значения по шкале; None - без шкалы
        details (dict[str, Any]): Другие ключи статистики перед описанием

    Вывод:
        dict[str, Any]: Значение, доля, прочтение, другие ключи и описание

    Пример использования:
        >>> stat(0.85714, "Доля", interpretation="высокая")
        {'value': 0.8571, 'interpretation': 'высокая', 'description': 'Доля'}
    """
    item: dict[str, Any] = {"value": clean(value)}
    if share is not None:
        item["share"] = clean(share)
    if interpretation is not None:
        item["interpretation"] = interpretation
    item |= details or {}
    item["description"] = description
    return item


def undefined_warnings(stats: dict[str, dict[str, Any]], reason: str) -> list[str]:
    """
    Предупреждение о статистиках, не определенных на тексте

    Аргументы:
        stats (dict[str, dict[str, Any]]): Статистики группы
        reason (str): Почему значения не определены

    Вывод:
        list[str]: Предупреждение со списком статистик со значением None или пустой список

    Пример использования:
        >>> undefined_warnings({"hdd": {"value": None}, "ttr": {"value": 1.0}}, "текст короткий")
        ['Не определены на этом тексте: hdd - текст короткий']
    """
    names = [name for name, item in stats.items() if item["value"] is None]
    if not names:
        return []
    return [StatsWarning(f"{UNDEFINED_PREFIX}{{names}} - {reason}", names)]


def reason_warnings(
    stats: dict[str, dict[str, Any]], reasons: Mapping[str, str], other: str = OTHER_REASON
) -> list[str]:
    """
    Предупреждения о статистиках, не определенных на тексте, по одному на причину

    Аргументы:
        stats (dict[str, dict[str, Any]]): Статистики группы
        reasons (Mapping[str, str]): Почему значение статистики не определено, по ее имени
        other (str): Причина статистик, которых нет в reasons

    Вывод:
        list[str]: Предупреждения в порядке статистик

    Пример использования:
        >>> reason_warnings({"p_passive": {"value": None}}, {"p_passive": "нет глаголов"})
        ['Не определены на этом тексте: p_passive - нет глаголов']
    """
    by_reason: dict[str, dict[str, dict[str, Any]]] = {}
    for name, item in stats.items():
        by_reason.setdefault(reasons.get(name, other), {})[name] = item
    return [
        warning
        for reason, items in by_reason.items()
        for warning in undefined_warnings(items, reason)
    ]


def sentence_warnings(mean_len: float, names: Iterable[str]) -> list[str]:
    """
    Предупреждение о тексте, предложения которого слишком длинны для предложений

    Аргументы:
        mean_len (float): Слов в предложении
        names (Iterable[str]): Статистики, которые опираются на длину предложения

    Вывод:
        list[str]: Предупреждение, если в предложении в среднем больше 100 слов, или пустой список

    Пример использования:
        >>> sentence_warnings(21.5, ["lix"])
        []
        >>> sentence_warnings(1980, ["lix"])
        ['В предложении в среднем больше 100 слов: либо знаки между предложениями потеряны, либо предложения и правда так длинны, как в некоторых стихах; значения, которые опираются на их длину, о трудности текста ничего не говорят']
    """
    if mean_len <= MAX_SENT_WORDS:
        return []
    return [
        StatsWarning(
            f"В предложении в среднем больше {MAX_SENT_WORDS} слов: либо знаки между "
            "предложениями потеряны, либо предложения и правда так длинны, как в некоторых "
            "стихах; значения, которые опираются на их длину, о трудности текста ничего не говорят",
            names,
        )
    ]


def within_budget(rows: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    """
    Первые строки ответа, которые помещаются в число символов, не меньше одной

    Аргументы:
        rows (list[dict[str, Any]]): Строки
        budget (int): Наибольшее число символов строк в JSON

    Вывод:
        list[dict[str, Any]]: Первые строки

    Пример использования:
        >>> within_budget([{"word": "дом"}, {"word": "сад"}, {"word": "река"}], 32)
        [{'word': 'дом'}, {'word': 'сад'}]
    """
    size = 0
    for number, row in enumerate(rows):
        size += len(json.dumps(row, ensure_ascii=False))
        if number and size > budget:
            return rows[:number]
    return rows
