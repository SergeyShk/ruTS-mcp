import importlib
import inspect
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal
from urllib.parse import parse_qsl, urlsplit

from fastmcp.exceptions import ToolError
from pydantic import Field

from .errors import ruts_errors
from .inputs import DATASET_SCHEME, Source, check_length, load_ruts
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
        "темы; стиховедение и сравнение поэтов. Строфы в текстах не размечены: n_stanzas "
        "и схемы рифмовки по строфам группы verse по ним не читаются",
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
    "title",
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
# Фильтр сервера, а не ruTS: подстрока названия есть не у всех наборов ruTS
TITLE_FIELDS = ("title", "subject")
STANZA_WARNING = (
    "В текстах poetry_corpus строфы не размечены: n_stanzas и rhyme_schemes группы verse видят "
    "стихотворение одной строфой, а не его строфы"
)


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
    Фильтры find_texts, которые есть у набора: фильтры ruTS и title сервера

    Аргументы:
        name (str): Набор данных

    Вывод:
        list[str]: Фильтры в порядке параметров find_texts
    """
    parameters = inspect.signature(open_dataset(name).get_records).parameters
    return [key for key in FILTERS if key in parameters or key == "title"]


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


def is_writable(path: Path) -> bool:
    """Можно ли создать файлы в каталоге: в образе Docker каталог данных принадлежит root"""
    while not path.exists():
        path = path.parent
    return os.access(path, os.W_OK)


def check_downloaded(name: str) -> None:
    """
    Проверка, что набор скачан

    Аргументы:
        name (str): Набор данных

    Исключения:
        ToolError: Если набор не скачан, с командой, которая его скачивает, а если
            каталог наборов закрыт для записи (образ Docker) - с тем, как его подключить
    """
    if is_downloaded(name):
        return
    if not is_writable(texts_dir()):
        raise ToolError(
            f"Набор данных {name} не скачан, а каталог {texts_dir()} закрыт для записи. В образе "
            f"Docker наборы скачивают на машине (RUTS_DATA_DIR=<каталог> uvx ruts-mcp download "
            f"{name}) и подключают каталогом: -v <каталог>/texts:{texts_dir()}:ro"
        )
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


def record_title(record: dict[str, Any]) -> str:
    """Название записи: title у поэзии и литературы, subject у остальных наборов"""
    return str(next((record[field] for field in TITLE_FIELDS if record.get(field)), ""))


def fold(value: str) -> str:
    """
    Строка для сравнения подстрок: нижний регистр, е вместо ё, обычный дефис вместо
    неразрывного, как в названиях StalinWorks

    Аргументы:
        value (str): Строка

    Вывод:
        str: Строка для сравнения

    Пример использования:
        >>> fold("Социал‑Демократия Ёлки")
        'социал-демократия елки'
    """
    return value.lower().replace("ё", "е").replace("\u2011", "-")


def find_records(name: str, filters: dict[str, Any]) -> list[int]:
    """
    Номера записей набора, которые проходят фильтры

    Описание:
        Фильтры, кроме title, применяет get_records ruTS; title - подстрока названия
        записи. Запись, текст которой без учета пробелов, переводов строк и регистра
        повторяет текст уже взятой записи (в корпусе поэзии их 288), пропускается

    Аргументы:
        name (str): Набор данных
        filters (dict[str, Any]): Фильтры find_texts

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
    records = dataset_records(name)
    index = {record_key(record): number for number, record in enumerate(records)}
    ruts_filters = {key: value for key, value in filters.items() if key != "title"}
    with ruts_errors():
        found = [
            index[record_key(record)] for record in open_dataset(name).get_records(**ruts_filters)
        ]
    title = fold(filters.get("title", ""))
    seen: set[str] = set()
    numbers = []
    for number in found:
        # Повтор бывает с другими переносами строк и регистром: «Синий май» Есенина
        text = " ".join(str(records[number]["text"]).lower().split())
        if title in fold(record_title(records[number])) and text not in seen:
            seen.add(text)
            numbers.append(number)
    return numbers


def empty_hints(name: str, filters: dict[str, Any]) -> list[str]:
    """
    Подсказки к пустому результату: допустимые темы и разделы, похожие авторы

    Аргументы:
        name (str): Набор данных
        filters (dict[str, Any]): Фильтры, по которым ничего не нашлось

    Вывод:
        list[str]: Подсказки
    """
    records = dataset_records(name)
    hints = []
    for key, field in (("theme", "themes"), ("category", "category")):
        if key in filters:
            values: Counter[str] = Counter()
            for record in records:
                found = record.get(field) or ()
                values.update(found if isinstance(found, (list, tuple)) else [str(found)])
            names = ", ".join(f"«{value}»" for value, _ in values.most_common() if value)
            hints.append(f"Значения {key} в наборе {name} (подстрока любого подходит): {names}")
    if "author" in filters:
        # Фамилия - самое длинное слово запроса: «А. С. Пушкин», «Пушкин А.С.», «Лев Толстой»
        words = str(filters["author"]).replace(".", " ").split()
        surname = fold(max(words, key=len, default=""))
        authors = sorted(
            {
                str(r["author"])
                for r in records
                if surname and surname in fold(str(r.get("author", "")))
            }
        )
        if authors:
            hints.append(f"Авторы набора {name} с «{surname}»: {', '.join(authors)}")
    return hints


def split_parts(text: str, size: int) -> list[str]:
    """
    Части текста не длиннее size символов по границам строк

    Описание:
        Часть собирается из целых строк; строка длиннее size режется по пробелу или длине

    Аргументы:
        text (str): Текст
        size (int): Наибольшая длина части

    Вывод:
        list[str]: Части по порядку; вместе они дают текст

    Пример использования:
        >>> split_parts("аа бб\\nвв\\nгг", 6), split_parts("аа\\nбббб вввв", 6)
        (['аа бб\\n', 'вв\\nгг'], ['аа\\n', 'бббб ', 'вввв'])
    """
    parts: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > size:
            cut = line.rfind(" ", 0, size) + 1 or size
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:cut])
            line = line[cut:]
        if len(current) + len(line) > size:
            parts.append(current)
            current = ""
        current += line
    return [*parts, current] if current else parts


def is_poetry(path: str | None) -> bool:
    """
    Ссылка на тексты poetry_corpus, у которых строфы не размечены

    Аргументы:
        path (str | None): Путь к файлу, ссылка ruts://datasets/... или None

    Вывод:
        bool: True - ссылка на запись или запрос poetry_corpus

    Пример использования:
        >>> is_poetry("ruts://datasets/poetry_corpus?author=Пушкин"), is_poetry("/poetry_corpus/1")
        (True, False)
    """
    if path is None or not path.startswith(DATASET_SCHEME):
        return False
    return urlsplit(path).path.strip("/").partition("/")[0] == "poetry_corpus"


def record_link(name: str, number: int, part: int | None = None) -> str:
    """Ссылка на запись набора или ее часть"""
    link = f"{DATASET_SCHEME}{name}/{number}"
    return link if part is None else f"{link}?part={part}"


def dataset_sources(uri: str, label: str) -> list[Source]:
    """
    Тексты по ссылке на набор данных с их ссылками и названиями

    Описание:
        ruts://datasets/<набор>/<номер> - текст записи, ?part=<k> - его k-я часть не длиннее
        лимита сервера (у текстов длиннее лимита); ruts://datasets/<набор>?<фильтры> -
        тексты всех записей, которые проходят фильтры (find_records). Длина текстов вместе
        проверяется до того, как они собираются

    Аргументы:
        uri (str): Ссылка на запись, ее часть или запрос к набору
        label (str): Что это за тексты, для сообщений об ошибках

    Вывод:
        list[Source]: Тексты по порядку набора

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
    limit = Settings.from_env().max_text_length
    query: dict[str, Any] = {}
    for key, value in parse_qsl(parts.query):
        if key in query:
            raise ToolError(
                f"{label}: в ссылке {uri} фильтр {key} повторяется, а значение у него одно; "
                "тексты двух авторов - две ссылки в a_paths или b_paths"
            )
        if key in INT_FILTERS or key == "part":
            try:
                query[key] = int(value)
            except ValueError:
                raise ToolError(
                    f"{label}: в ссылке {uri} параметр {key} - не целое число: {value!r}"
                ) from None
        else:
            query[key] = value
    if number:
        if not number.isdigit() or int(number) >= len(records):
            raise ToolError(
                f"{label}: в наборе {name} нет записи {number}, номера - от 0 до {len(records) - 1}"
            )
        record = records[int(number)]
        text = str(record["text"])
        pieces = split_parts(text, limit) if len(text) > limit else [text]
        part = query.pop("part", None)
        if query:
            raise ToolError(f"{label}: у ссылки на запись {uri} есть только параметр part")
        if part is None and len(pieces) > 1:
            raise ToolError(
                f"{label}: текст {uri} длиннее лимита сервера ({len(text)} символов при лимите "
                f"{limit}): возьмите его по частям - {record_link(name, int(number), 1)} ... "
                f"{record_link(name, int(number), len(pieces))}, или поднимите лимит "
                "переменной RUTS_MCP_MAX_TEXT_LENGTH"
            )
        if part is not None and not 1 <= part <= len(pieces):
            raise ToolError(f"{label}: у текста {uri} частей {len(pieces)}, а не {part}")
        title = record_title(record)
        if part is None:
            return [Source(text, uri, title)]
        return [Source(pieces[part - 1], uri, f"{title}, часть {part} из {len(pieces)}")]
    if "part" in query:
        raise ToolError(f"{label}: часть part бывает только у ссылки на запись, не у запроса")
    found = find_records(name, query)
    if not found:
        raise ToolError(f"{label}: по запросу {uri} текстов нет")
    length = sum(len(records[number]["text"]) for number in found)
    if len(found) == 1:
        return dataset_sources(record_link(name, found[0]), label)
    if length > limit:
        raise ToolError(
            f"{label}: по запросу {uri} текстов: {len(found)}, символов: {length} при лимите "
            f"{limit}; сузьте фильтры или поднимите лимит переменной RUTS_MCP_MAX_TEXT_LENGTH"
        )
    check_length(length, label)
    return [
        Source(str(records[n]["text"]), record_link(name, n), record_title(records[n]))
        for n in found
    ]


def dataset_texts(uri: str, label: str) -> list[str]:
    """
    Тексты по ссылке на набор данных (dataset_sources)

    Аргументы:
        uri (str): Ссылка на запись, ее часть или запрос к набору
        label (str): Что это за тексты, для сообщений об ошибках

    Вывод:
        list[str]: Тексты по порядку набора
    """
    return [source.text for source in dataset_sources(uri, label)]


def dataset_text(uri: str, label: str) -> str:
    """
    Текст по ссылке на набор данных: тексты запроса через пустую строку

    Аргументы:
        uri (str): Ссылка на запись, ее часть или запрос к набору
        label (str): Что это за текст, для сообщений об ошибках

    Вывод:
        str: Текст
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
    title: Annotated[
        str | None,
        Field(description="Часть названия текста без учета регистра и ё, у всех наборов"),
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
    offset: Annotated[
        int, Field(description="Сколько найденных текстов пропустить: следующая страница", ge=0)
    ] = 0,
) -> dict[str, Any]:
    """Найти тексты в наборах данных ruTS и получить ссылки на них для других инструментов.

    Используйте, когда нужен эталонный текст или корпус: стихи поэта, проза классика, тексты для класса школы, публицистика. Тексты в ответ не попадают: ссылку "path" (ruts://datasets/<набор>/<номер>) передайте в path, reference_path, a_paths или b_paths любого инструмента вместо пути к файлу, а ссылку "query" - чтобы взять все найденные тексты: analyze_text и collocations считают их одним текстом (analyze_text с per_text - таблицу статистик по каждому тексту), kwic, dispersion и keyness тексты различают, в a_paths и b_paths compare_texts это отдельные тексты корпуса. Текст длиннее лимита сервера берется по частям: "path" с ?part=<k>, k от 1 до "parts". Текст, который повторяет уже найденный, пропускается. Тип текста text_type - точное значение из списка набора, ошибка его называет. Наборы: texts_by_grade - тексты с меткой класса школы; sov_chrest_lit - хрестоматия для 1-го класса; stalin_works - собрание сочинений Сталина; poetry_corpus - 16 694 стихотворения 195 поэтов; russian_literature - 373 произведения 12 классиков. У каждого набора свои фильтры; фильтр, которого у набора нет, дает ошибку со списком доступных. Набор нужно скачать командой ruts-mcp download <набор>; что скачано, показывает ресурс ruts://datasets.

    В результате "dataset" - набор, "n_found" - сколько текстов нашлось, "query" - ссылка на все найденные тексты, "query_chars" - их длина вместе в символах, "max_text_length" - лимит сервера на текст, "texts" - limit текстов после первых offset: ссылка "path", поля записи набора (автор, название, годы, жанр, класс), длина "n_chars" в символах, а у текста длиннее лимита - число частей "parts". Ключ "warnings" - подсказки, если ничего не нашлось (темы и разделы набора, авторы с той же фамилией), и сколько текстов осталось за страницей.
    """
    load_ruts()
    check_downloaded(dataset)
    values: tuple[str | int | None, ...] = (author, genre, theme, category, text_type, title)
    values += (grade, volume, year, year_from, year_to, min_len, max_len)
    filters = {key: value for key, value in zip(FILTERS, values, strict=True) if value is not None}
    found = find_records(dataset, filters)
    records = dataset_records(dataset)
    max_length = Settings.from_env().max_text_length
    texts = []
    for number in found[offset : offset + limit]:
        record = records[number]
        n_chars = len(record["text"])
        item: dict[str, Any] = {"path": record_link(dataset, number)}
        item |= {key: value for key, value in record.items() if key not in HIDDEN_FIELDS}
        item["n_chars"] = n_chars
        if n_chars > max_length:
            item["parts"] = len(split_parts(str(record["text"]), max_length))
        texts.append(item)
    pairs = "&".join(
        f"{key}={str(value).translate(QUERY_ESCAPES)}" for key, value in filters.items()
    )
    query = f"{DATASET_SCHEME}{dataset}" + (f"?{pairs}" if pairs else "")
    total = sum(len(records[number]["text"]) for number in found)
    warnings = [] if found else empty_hints(dataset, filters)
    if offset + limit < len(found):
        warnings.append(
            f"Найдено текстов: {len(found)}, показаны {offset + 1}-{offset + len(texts)}; "
            f"следующие дает offset={offset + limit}"
        )
    elif found and offset >= len(found):
        warnings.append(f"Найдено текстов: {len(found)}, а offset={offset} пропускает их все")
    return {
        "dataset": dataset,
        "n_found": len(found),
        "query": query,
        "query_chars": total,
        "max_text_length": max_length,
        "texts": texts,
        "warnings": warnings,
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
