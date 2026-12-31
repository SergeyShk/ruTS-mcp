import csv
from pathlib import Path
from typing import TYPE_CHECKING

from .settings import DEFAULT_DATA_DIR, Settings

if TYPE_CHECKING:
    from ruts.datasets import FreqDict, StressDict

FREQ_DICT_TITLE = "Частотный словарь Ляшевской и Шарова"
STRESS_DICT_TITLE = "Словарь ударений Козиева"
# Пустой файл, усеченная строка и хвост из нулевых байтов
DAMAGED_ERRORS = (StopIteration, ValueError, csv.Error)


def dicts_dir() -> Path:
    """Каталог словарей: подкаталог dicts каталога данных, как в ruTS"""
    return Settings.from_env().data_dir / "dicts"


def old_models_dir() -> Path:
    """Каталог модели spaCy, которую скачивали версии сервера до 0.2.0: синтаксису она не нужна"""
    return Settings.from_env().data_dir / "spacy"


def freq_dict() -> "FreqDict":
    """Частотный словарь ruTS из каталога словарей сервера"""
    from ruts.datasets import FreqDict

    return FreqDict(data_dir=dicts_dir())


def stress_dict() -> "StressDict":
    """Словарь ударений ruTS из каталога словарей сервера"""
    from ruts.datasets import StressDict

    return StressDict(data_dir=dicts_dir())


def download_hint(what: str, target: str = "") -> str:
    """
    Предложение с командой, которая скачивает данные в каталог данных сервера

    Описание:
        Каталог, заданный переменной RUTS_DATA_DIR, называется вместе с ней: без
        переменной команда в терминале скачает данные в каталог по умолчанию,
        где сервер их не ищет

    Аргументы:
        what (str): Что скачивается: «его», «словари», «набор»
        target (str): Аргументы команды: набор данных, --force; пусто - словари

    Вывод:
        str: Предложение без точки на конце
    """
    command = f"ruts-mcp download {target}".rstrip()
    data_dir = Settings.from_env().data_dir
    hint = (
        f"Команда {command} (при запуске через uvx - uvx {command}) скачивает {what} "
        f"в каталог {data_dir}"
    )
    if data_dir != DEFAULT_DATA_DIR:
        hint += (
            f"; запускайте ее с переменной RUTS_DATA_DIR={data_dir}, как и сервер, иначе она "
            f"скачает в {DEFAULT_DATA_DIR}"
        )
    return hint


def missing_warning(title: str, consequence: str) -> str:
    """
    Предупреждение о не скачанном словаре

    Аргументы:
        title (str): Название словаря
        consequence (str): Что не посчитано без него

    Вывод:
        str: Предупреждение с командой, которая скачивает словарь

    Пример использования:
        >>> missing_warning("Словарь ударений Козиева", "группа verse не посчитана")[:63]
        'Словарь ударений Козиева не скачан: группа verse не посчитана. '
    """
    return f"{title} не скачан: {consequence}. {download_hint('его')}"


def damaged_warning(title: str, consequence: str) -> str:
    """
    Предупреждение о скачанном, но нечитаемом словаре

    Аргументы:
        title (str): Название словаря
        consequence (str): Что не посчитано

    Вывод:
        str: Предупреждение с командой, которая скачивает словарь заново

    Пример использования:
        >>> damaged_warning("Частотный словарь Ляшевской и Шарова", "метрики не посчитаны")[:58]
        'Частотный словарь Ляшевской и Шарова поврежден: метрики не'
    """
    return f"{title} поврежден: {consequence}. {download_hint('его заново', '--force')}"


def freq_dict_damaged(dictionary: "FreqDict") -> bool:
    """
    Проверка, что скачанный файл частотного словаря не читается

    Аргументы:
        dictionary (FreqDict): Частотный словарь

    Вывод:
        bool: True - файл есть, но поврежден; False - файл читается или не скачан
    """
    from ruts.exceptions import DatasetNotFoundError

    try:
        _ = dictionary.min_ipm
    except DatasetNotFoundError:
        return False
    except DAMAGED_ERRORS:
        return True
    return False
