import importlib
import inspect
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal
from urllib.parse import parse_qsl, urlsplit

from fastmcp.exceptions import ToolError
from pydantic import Field

from .errors import ruts_errors
from .inputs import DATASET_SCHEME, check_length, load_ruts
from .settings import Settings

if TYPE_CHECKING:
    from ruts.datasets.dataset import Dataset

DatasetName = Literal[
    "texts_by_grade", "sov_chrest_lit", "stalin_works", "poetry_corpus", "russian_literature"
]
# Класс ruTS и чем набор полезен агенту
DATASETS = {
    "texts_by_grade": (
        "TextsByGrade",
        "68 текстов с меткой класса школы или курса вуза (Plain Russian Language, CC0): сказки, "
        "школьная программа, статьи, документы; эталон для удобочитаемости",
    ),
    "sov_chrest_lit": (
        "SovChLit",
        "179 текстов хрестоматии «Родная речь» для 1-го класса (1963): рассказы, стихи, сказки",
    ),
    "stalin_works": (
        "StalinWorks",
        "1243 текста полного собрания сочинений И.В. Сталина (1901-1952): статьи, доклады, "
        "письма; публицистика и канцелярит",
    ),
    "poetry_corpus": (
        "PoetryCorpus",
        "16 694 стихотворения 195 авторов XVIII-XX веков (Apache-2.0): автор, название, годы, "
        "темы; стиховедение и сравнение поэтов",
    ),
    "russian_literature": (
        "RussianLiterature",
        "373 произведения 12 классиков XIX - начала XX века (PDDL): проза, поэзия, публицистика, "
        "драма; атрибуция авторства и сравнение жанров",
    ),
}
FILTERS = (
    "author",
    "genre",
    "theme",
    "category",
    "text_type",
    "subject",
    "grade",
    "volume",
    "year",
    "year_from",
    "year_to",
    "min_len",
    "max_len",
)
INT_FILTERS = ("grade", "volume", "year", "year_from", "year_to", "min_len", "max_len")
# Знаки, которые разбирает parse_qsl; кириллица и пробелы остаются как есть, чтобы ссылку читал агент
QUERY_ESCAPES = str.maketrans({"%": "%25", "&": "%26", "=": "%3D", "#": "%23", "+": "%2B"})
HIDDEN_FIELDS = ("text", "file")


def texts_dir() -> Path:
    """Каталог наборов данных: подкаталог texts каталога данных, как в ruTS"""
    return Settings.from_env().data_dir / "texts"


def open_dataset(name: str) -> "Dataset":
    """
    Набор данных ruTS из каталога наборов сервера

    Аргументы:
        name (str): Набор данных

    Вывод:
        Dataset: Объект набора ruTS
    """
    from ruts import datasets

    dataset: Dataset = getattr(datasets, DATASETS[name][0])(texts_dir())
    return dataset


def dataset_filters(name: str) -> list[str]:
    """
    Фильтры find_texts, которые есть у набора

    Аргументы:
        name (str): Набор данных

    Вывод:
        list[str]: Фильтры в порядке параметров find_texts
    """
    parameters = inspect.signature(open_dataset(name).get_records).parameters
    return [key for key in FILTERS if key in parameters]


def text_types(name: str) -> list[str]:
    """
    Допустимые типы текстов набора (TEXT_TYPES ruTS)

    Аргументы:
        name (str): Набор данных

    Вывод:
        list[str]: Типы текстов; пусто, если фильтра text_type у набора нет
    """
    module = importlib.import_module(f"ruts.datasets.{name}")
    return list(getattr(module, "TEXT_TYPES", ()))


def is_downloaded(name: str) -> bool:
    """
    Скачан ли набор целиком

    Аргументы:
        name (str): Набор данных

    Вывод:
        bool: True - набор скачан
    """
    from ruts.exceptions import DatasetNotFoundError

    try:
        return bool(open_dataset(name).check_data())
    except DatasetNotFoundError:
        return False


def check_downloaded(name: str) -> None:
    """
    Проверка, что набор скачан

    Аргументы:
        name (str): Набор данных

    Исключения:
        ToolError: Если набор не скачан, с командой, которая его скачивает
    """
    if not is_downloaded(name):
        raise ToolError(
            f"Набор данных {name} не скачан: его скачивает команда ruts-mcp download {name} "
            f"(при запуске через uvx - uvx ruts-mcp download {name}) в каталог {texts_dir()}"
        )


def dataset_records(name: str) -> tuple[dict[str, Any], ...]:
    """
    Все записи набора по порядку; номер записи - ее индекс в этом порядке

    Аргументы:
        name (str): Набор данных

    Вывод:
        tuple[dict[str, Any]]: Записи ruTS с текстами
    """
    return _records(name, texts_dir())


@lru_cache(maxsize=1)
def _records(name: str, directory: Path) -> tuple[dict[str, Any], ...]:
    """Записи набора из каталога, один набор в памяти: RusLit занимает десятки мегабайт"""
    return tuple(open_dataset(name).get_records())


def record_key(record: dict[str, Any]) -> Any:
    """
    Ключ записи, по которому запись фильтра ruTS находится среди всех записей набора

    Аргументы:
        record (dict[str, Any]): Запись ruTS

    Вывод:
        Any: Файл записи, а у корпуса поэзии без файлов - автор, название и текст
    """
    return record.get("file") or (record.get("author"), record.get("title"), record["text"])


def find_records(name: str, filters: dict[str, Any]) -> list[int]:
    """
    Номера записей набора, которые проходят фильтры ruTS

    Аргументы:
        name (str): Набор данных
        filters (dict[str, Any]): Фильтры get_records набора

    Вывод:
        list[int]: Номера записей по порядку набора

    Исключения:
        ToolError: Если у набора нет такого фильтра или значение фильтра неверно
    """
    allowed = dataset_filters(name)
    unknown = [key for key in filters if key not in allowed]
    if unknown:
        raise ToolError(
            f"У набора {name} нет фильтров {', '.join(unknown)}; есть: {', '.join(allowed)}"
        )
    # ruTS требует тип точно и в ошибке не перечисляет допустимые
    if "text_type" in filters and filters["text_type"] not in text_types(name):
        raise ToolError(
            f"У набора {name} нет типа текстов {filters['text_type']!r}; есть: "
            f"{', '.join(text_types(name))}"
        )
    index = {record_key(record): number for number, record in enumerate(dataset_records(name))}
    with ruts_errors():
        return [index[record_key(record)] for record in open_dataset(name).get_records(**filters)]


def dataset_texts(uri: str, label: str) -> list[str]:
    """
    Тексты по ссылке на набор данных

    Описание:
        ruts://datasets/<набор>/<номер> - текст записи, ruts://datasets/<набор>?<фильтры> -
        тексты всех записей, которые проходят фильтры. Длина текстов вместе проверяется
        до того, как они собираются

    Аргументы:
        uri (str): Ссылка на запись или запрос к набору
        label (str): Что это за тексты, для сообщений об ошибках

    Вывод:
        list[str]: Тексты по порядку набора

    Исключения:
        ToolError: Если ссылка неверна, набор не скачан, записи нет или тексты длиннее лимита
    """
    load_ruts()
    parts = urlsplit(uri)
    name, _, number = parts.path.strip("/").partition("/")
    if name not in DATASETS:
        raise ToolError(f"{label}: в ссылке {uri} неизвестный набор; есть: {', '.join(DATASETS)}")
    check_downloaded(name)
    records = dataset_records(name)
    if number:
        if not number.isdigit() or int(number) >= len(records):
            raise ToolError(
                f"{label}: в наборе {name} нет записи {number}, номера - от 0 до {len(records) - 1}"
            )
        found = [int(number)]
    else:
        filters: dict[str, Any] = {}
        for key, value in parse_qsl(parts.query):
            if key in INT_FILTERS:
                try:
                    filters[key] = int(value)
                except ValueError:
                    raise ToolError(
                        f"{label}: в ссылке {uri} фильтр {key} - не целое число: {value!r}"
                    ) from None
            else:
                filters[key] = value
        found = find_records(name, filters)
        if not found:
            raise ToolError(f"{label}: по запросу {uri} текстов нет")
    texts = [str(records[number]["text"]) for number in found]
    length = sum(map(len, texts))
    limit = Settings.from_env().max_text_length
    if len(texts) > 1 and length > limit:
        raise ToolError(
            f"{label}: по запросу {uri} {len(texts)} текстов, {length} символов при лимите "
            f"{limit}: сузьте фильтры или передайте тексты ссылками path из find_texts"
        )
    check_length(length, label)
    return texts


def dataset_text(uri: str, label: str) -> str:
    """
    Текст по ссылке на набор данных: тексты запроса через пустую строку

    Аргументы:
        uri (str): Ссылка на запись или запрос к набору
        label (str): Что это за текст, для сообщений об ошибках

    Вывод:
        str: Текст

    Исключения:
        ToolError: Если ссылка неверна (dataset_texts)
    """
    return "\n\n".join(dataset_texts(uri, label))


def find_texts(
    dataset: Annotated[DatasetName, Field(description="Набор данных ruTS")],
    author: Annotated[
        str | None, Field(description="Автор, часть имени без учета регистра и ё")
    ] = None,
    genre: Annotated[
        str | None,
        Field(description="Жанр russian_literature: prose, poems, publicism или drama"),
    ] = None,
    theme: Annotated[
        str | None, Field(description="Тема poetry_corpus: «О любви», «Военные», «О природе»")
    ] = None,
    category: Annotated[
        str | None, Field(description="Раздел sov_chrest_lit: «Весна», «Зима»")
    ] = None,
    text_type: Annotated[
        str | None,
        Field(description="Тип текста sov_chrest_lit и stalin_works: «Рассказ», «Статья»"),
    ] = None,
    subject: Annotated[
        str | None,
        Field(description="Часть названия у texts_by_grade, sov_chrest_lit, stalin_works"),
    ] = None,
    grade: Annotated[
        int | None, Field(description="Класс у texts_by_grade и sov_chrest_lit")
    ] = None,
    volume: Annotated[int | None, Field(description="Том stalin_works")] = None,
    year: Annotated[int | None, Field(description="Год у sov_chrest_lit и stalin_works")] = None,
    year_from: Annotated[
        int | None, Field(description="Наименьший год у poetry_corpus и russian_literature")
    ] = None,
    year_to: Annotated[
        int | None, Field(description="Наибольший год у poetry_corpus и russian_literature")
    ] = None,
    min_len: Annotated[int | None, Field(description="Наименьшая длина текста в символах")] = None,
    max_len: Annotated[int | None, Field(description="Наибольшая длина текста в символах")] = None,
    limit: Annotated[int, Field(description="Число текстов в ответе", ge=1, le=200)] = 20,
) -> dict[str, Any]:
    """Найти тексты в наборах данных ruTS и получить ссылки на них для других инструментов.

    Используйте, когда нужен эталонный текст или корпус: стихи поэта, проза классика, тексты для класса школы, публицистика. Тексты в ответ не попадают: ссылку "path" (ruts://datasets/<набор>/<номер>) передайте в path, reference_path, a_paths или b_paths любого инструмента вместо пути к файлу, а ссылку "query" - чтобы взять все найденные тексты: в path и reference_path они идут одним текстом (например, эталон keyness), в a_paths и b_paths compare_texts - отдельными текстами корпуса. Тип текста text_type - точное значение из списка набора, ошибка его называет. Наборы: texts_by_grade - тексты с меткой класса школы; sov_chrest_lit - хрестоматия для 1-го класса; stalin_works - собрание сочинений Сталина; poetry_corpus - 16 694 стихотворения 195 поэтов; russian_literature - 373 произведения 12 классиков. У каждого набора свои фильтры; фильтр, которого у набора нет, дает ошибку со списком доступных. Набор нужно скачать командой ruts-mcp download <набор>; что скачано, показывает ресурс ruts://datasets.

    В результате "dataset" - набор, "n_found" - сколько текстов нашлось, "query" - ссылка на все найденные тексты, "query_chars" - их длина вместе в символах (лимит сервера на текст - RUTS_MCP_MAX_TEXT_LENGTH), "texts" - первые limit текстов: ссылка "path", поля записи набора (автор, название, годы, жанр, класс) и длина "n_chars" в символах.
    """
    load_ruts()
    check_downloaded(dataset)
    values: tuple[str | int | None, ...] = (author, genre, theme, category, text_type, subject)
    values += (grade, volume, year, year_from, year_to, min_len, max_len)
    filters = {key: value for key, value in zip(FILTERS, values, strict=True) if value is not None}
    found = find_records(dataset, filters)
    records = dataset_records(dataset)
    texts = [
        {"path": f"{DATASET_SCHEME}{dataset}/{number}"}
        | {key: value for key, value in records[number].items() if key not in HIDDEN_FIELDS}
        | {"n_chars": len(records[number]["text"])}
        for number in found[:limit]
    ]
    pairs = "&".join(
        f"{key}={str(value).translate(QUERY_ESCAPES)}" for key, value in filters.items()
    )
    query = f"{DATASET_SCHEME}{dataset}" + (f"?{pairs}" if pairs else "")
    total = sum(len(records[number]["text"]) for number in found)
    return {
        "dataset": dataset,
        "n_found": len(found),
        "query": query,
        "query_chars": total,
        "texts": texts,
    }


def datasets_status() -> str:
    """
    Наборы данных ruTS: что в них, их фильтры и скачаны ли они

    Вывод:
        str: Текст Markdown с таблицей наборов и командой, которая их скачивает
    """
    load_ruts()
    rows = ["| Набор | Что в нем | Фильтры find_texts | Состояние |", "|---|---|---|---|"]
    for name, (_, description) in DATASETS.items():
        state = "скачан" if is_downloaded(name) else "не скачан"
        rows.append(f"| {name} | {description} | {', '.join(dataset_filters(name))} | {state} |")
    return (
        "# Наборы данных ruTS\n\n"
        f"Каталог наборов: {texts_dir()}\n\n"
        + "\n".join(rows)
        + "\n\nТексты ищет инструмент find_texts; ссылка ruts://datasets/<набор>/<номер> или "
        "запрос ruts://datasets/<набор>?<фильтры> передается в path, reference_path, a_paths "
        "и b_paths других инструментов. Набор скачивает команда `ruts-mcp download <набор>` "
        "(при запуске через uvx - `uvx ruts-mcp download <набор>`).\n"
    )
