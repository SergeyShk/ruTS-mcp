import inspect
import os
import re
from collections import Counter
from difflib import get_close_matches
from functools import lru_cache
from itertools import accumulate, chain
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal
from urllib.parse import parse_qsl, urlsplit

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import RESPONSE_BUDGET, StatsWarning, within_budget
from .data import download_hint
from .errors import ruts_errors
from .inputs import DATASET_SCHEME, Source, load_ruts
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
        "16 405 стихотворений 194 авторов XVIII-XX веков (Apache-2.0): автор, название, годы, "
        "темы; стиховедение и сравнение поэтов. Строфы в текстах не размечены: n_stanzas "
        "и схемы рифмовки по строфам группы verse по ним не читаются",
    ),
    "russian_literature": (
        "RussianLiterature",
        "373 произведения 12 классиков XIX - начала XX века (PDDL): проза, поэзия, публицистика, "
        "драма; атрибуция авторства и сравнение жанров. У части прозы строки перенесены внутри "
        "абзацев: статистики группы cohesion по абзацам там считаются по строкам",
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
# Параметры ссылки кроме фильтров: часть записи и число текстов запроса
LINK_NUMBERS = ("part", "limit")
# Знаки, которые разбирает parse_qsl; кириллица и пробелы остаются как есть, чтобы ссылку читал агент
QUERY_ESCAPES = str.maketrans({"%": "%25", "&": "%26", "=": "%3D", "#": "%23", "+": "%2B"})
HIDDEN_FIELDS = ("text", "file", "id")
MIN_HINT_WORD = 3
HINT_NAMES = 30
HINT_STOPWORDS = ("без", "для", "или", "как", "над", "под", "при", "про", "что")
# Именительный и родительный падежи полей в подсказках
HINT_FIELDS = {"author": ("Авторы", "автора"), "title": ("Названия", "названия")}
# Наименьшая близость слова с опечаткой (Пушкен)
CLOSE_WORD = 0.8
# Наименьшая близость имени из нескольких слов целиком
CLOSE_NAME = 0.7
WORD = re.compile(r"\w+")
# Между текстами запроса, которые читаются одним текстом
SEPARATOR = "\n\n"
STANZA_WARNING = StatsWarning(
    "В текстах poetry_corpus строфы не размечены: стихотворение для группы verse - одна строфа, "
    "и {names} относятся к нему целиком, а не к его строфам",
    ("n_stanzas", "rhyme_schemes", "p_rhymed"),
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

    dataset: Dataset = getattr(datasets, DATASETS[name][0])(data_dir=texts_dir())
    return dataset


def dataset_filters(name: str) -> list[str]:
    """
    Фильтры find_texts, которые есть у набора ruTS

    Аргументы:
        name (str): Набор данных

    Вывод:
        list[str]: Фильтры в порядке параметров find_texts
    """
    parameters = inspect.signature(open_dataset(name).get_records).parameters
    return [key for key in FILTERS if key in parameters]


def text_types(name: str) -> list[str]:
    """
    Типы текстов набора - значения поля type его записей

    Аргументы:
        name (str): Набор данных

    Вывод:
        list[str]: Типы по убыванию числа текстов; пусто, если типов у набора нет
    """
    types = Counter(record["type"] for record in dataset_records(name) if record.get("type"))
    return [value for value, _ in types.most_common()]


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
    raise ToolError(f"Набор данных {name} не скачан. {dataset_download_hint(name)}")


def dataset_download_hint(name: str, what: str = "его") -> str:
    """
    Как скачать набор: команда, а для каталога наборов, закрытого для записи (образ
    Docker), - как его подключить

    Аргументы:
        name (str): Набор данных; «<набор>» - любой набор
        what (str): Что скачивается: «его», «набор»

    Вывод:
        str: Предложения без точки на конце
    """
    if is_writable(texts_dir()):
        return download_hint(what, name)
    return (
        f"Каталог {texts_dir()} закрыт для записи. В образе Docker наборы скачивают на машине "
        f"(RUTS_DATA_DIR=<каталог> uvx ruts-mcp download {name}) и подключают каталогом: "
        f"-v <каталог>/texts:{texts_dir()}:ro"
    )


def dataset_records(name: str) -> tuple[dict[str, Any], ...]:
    """
    Все записи набора по порядку; номер записи - ее индекс в этом порядке

    Аргументы:
        name (str): Набор данных

    Вывод:
        tuple[dict[str, Any]]: Записи ruTS с длиной текста n_chars; сами тексты дает
            record_texts
    """
    return _records(name, texts_dir())


@lru_cache(maxsize=len(DATASETS))
def _records(name: str, directory: Path) -> tuple[dict[str, Any], ...]:
    """Записи набора из каталога без текстов, которые лежат в своих файлах: russian_literature
    занимает десятки мегабайт"""
    records = []
    for record in open_dataset(name).get_records():
        record["n_chars"] = len(record["text"])
        if "file" in record:
            del record["text"]
        records.append(record)
    return tuple(records)


def record_texts(name: str, numbers: list[int], filters: dict[str, Any]) -> list[str]:
    """
    Тексты записей набора

    Аргументы:
        name (str): Набор данных
        numbers (list[int]): Номера записей по порядку набора
        filters (dict[str, Any]): Фильтры, которые проходят эти записи: ruTS читает
            файлы только таких записей

    Вывод:
        list[str]: Тексты
    """
    records = [dataset_records(name)[number] for number in numbers]
    if "text" in records[0]:
        return [str(record["text"]) for record in records]
    ids = {record["id"] for record in records}
    found = open_dataset(name).get_records(**filters)
    return [str(record["text"]) for record in found if record["id"] in ids]


def record_text(name: str, number: int) -> str:
    """Текст записи набора (record_texts)"""
    title = dataset_records(name)[number]["title"]
    return record_texts(name, [number], {"title": title})[0]


def fold(value: str) -> str:
    """
    Строка для сравнения слов: нижний регистр и е вместо ё

    Аргументы:
        value (str): Строка

    Вывод:
        str: Строка для сравнения

    Пример использования:
        >>> fold("Ёлкин")
        'елкин'
    """
    return value.lower().replace("ё", "е")


def find_records(name: str, filters: dict[str, Any]) -> list[int]:
    """
    Номера записей набора, которые проходят фильтры get_records ruTS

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
    index = {record["id"]: number for number, record in enumerate(dataset_records(name))}
    with ruts_errors():
        return [index[record["id"]] for record in open_dataset(name).get_records(**filters)]


def empty_hints(name: str, filters: dict[str, Any]) -> list[str]:
    """
    Подсказки к пустому результату: допустимые темы и разделы, авторы и названия со
    словами запроса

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
        hints.append(words_hint(name, "author", str(filters["author"])))
    if "title" in filters and not find_records(name, {"title": filters["title"]}):
        hints.append(words_hint(name, "title", str(filters["title"])))
    return hints


def words_hint(name: str, field: Literal["author", "title"], query: str) -> str:
    """
    Авторы или названия набора, в которых больше всего слов запроса

    Описание:
        Слова запроса от MIN_HINT_WORD букв, кроме предлогов и союзов (HINT_STOPWORDS),
        сравниваются со словами имен без учета регистра и ё, а если таких слов нет ни в
        одном имени - с близкими к ним по написанию, когда они есть у каждого слова, или
        имя сравнивается целиком; имен в подсказке не больше HINT_NAMES, по алфавиту

    Аргументы:
        name (str): Набор данных
        field (str): Поле записей
        query (str): Автор или название из запроса

    Вывод:
        str: Подсказка: имена со всеми словами запроса, иначе с частью из них, иначе
            с близкими по написанию, иначе - что таких имен нет
    """
    names = {str(record[field]) for record in dataset_records(name)} - {""}
    vocabulary = {item: set(WORD.findall(fold(item))) for item in names}
    words = {
        word
        for word in WORD.findall(fold(query))
        if len(word) >= MIN_HINT_WORD and word not in HINT_STOPWORDS
    }

    def matched(words: set[str]) -> tuple[int, str]:
        best = max(len(words & known) for known in vocabulary.values())
        found = sorted(item for item, known in vocabulary.items() if len(words & known) == best)
        more = f" и еще {len(found) - HINT_NAMES}" if len(found) > HINT_NAMES else ""
        return best, ", ".join(found[:HINT_NAMES]) + more

    plural_name, genitive = HINT_FIELDS[field]
    best, found = matched(words)
    if not best:
        known = sorted(set().union(*vocabulary.values()))
        close = [get_close_matches(word, known, 1, CLOSE_WORD) for word in words]
        hint = f"В наборе {name} нет {genitive} ни с одним словом «{query}»"
        # У произведения, которого нет в наборе, часто есть слово, близкое к чужому названию
        found = ""
        if close and all(close):
            found = matched(set(chain.from_iterable(close)))[1]
        elif len(words) > 1:
            folded = {fold(item): item for item in names}
            whole = get_close_matches(fold(query), folded, cutoff=CLOSE_NAME)
            found = ", ".join(folded[item] for item in whole)
        return f"{hint}; с близкими по написанию: {found}" if found else hint
    if best == len(words):
        return f"{plural_name} набора {name} со словами «{query}»: {found}"
    return f"В наборе {name} нет {genitive} со всеми словами «{query}»; с частью из них: {found}"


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


def joined_lengths(name: str, found: list[int]) -> list[int]:
    """Длины первой из найденных записей, первых двух и так далее, соединенных пустой строкой"""
    records = dataset_records(name)
    lengths = accumulate(int(records[number]["n_chars"]) for number in found)
    return [length + len(SEPARATOR) * n for n, length in enumerate(lengths)]


def limit_advice(lengths: list[int], limit: int) -> str:
    """
    Как взять тексты запроса, которые вместе длиннее лимита сервера

    Аргументы:
        lengths (list[int]): Длины первых текстов вместе (joined_lengths)
        limit (int): Лимит сервера на текст

    Вывод:
        str: Совет: первые тексты в пределах лимита, тексты по одному

    Пример использования:
        >>> limit_advice([60, 130], 100)[:55]
        'возьмите первые тексты (1) параметром limit=1 в ссылке '
    """
    apart = "тексты по одному по их ссылкам из find_texts, длинный - по частям (?part=<k>)"
    fit = sum(length <= limit for length in lengths)
    first = f"первые тексты ({fit}) параметром limit={fit} в ссылке или " if fit else ""
    return f"возьмите {first}{apart}"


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
        тексты всех записей, которые проходят фильтры (find_records), с limit=<n> - первых n.
        Длина текстов вместе проверяется до того, как они собираются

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
        if key in INT_FILTERS or key in LINK_NUMBERS:
            try:
                query[key] = int(value)
            except ValueError:
                raise ToolError(
                    f"{label}: в ссылке {uri} параметр {key} - не целое число: {value!r}"
                ) from None
        else:
            query[key] = value
    if number:
        if not number.isdecimal() or int(number) >= len(records):
            raise ToolError(
                f"{label}: в наборе {name} нет записи {number}, номера - от 0 до {len(records) - 1}"
            )
        text = record_text(name, int(number))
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
        title = str(records[int(number)]["title"])
        if part is None:
            return [Source(text, uri, title)]
        return [Source(pieces[part - 1], uri, f"{title}, часть {part} из {len(pieces)}")]
    if "part" in query:
        raise ToolError(f"{label}: часть part бывает только у ссылки на запись, не у запроса")
    first = query.pop("limit", None)
    found = find_records(name, query)
    if first is not None:
        found = found[: max(first, 0)]
    if not found:
        raise ToolError(f"{label}: по запросу {uri} текстов нет")
    if len(found) == 1:
        return dataset_sources(record_link(name, found[0]), label)
    lengths = joined_lengths(name, found)
    if lengths[-1] > limit:
        raise ToolError(
            f"{label}: по запросу {uri} текстов: {len(found)}, символов: {lengths[-1]} при лимите "
            f"{limit}: {limit_advice(lengths, limit)}; или поднимите лимит переменной "
            "RUTS_MCP_MAX_TEXT_LENGTH"
        )
    return [
        Source(text, record_link(name, n), str(records[n]["title"]))
        for n, text in zip(found, record_texts(name, found, query), strict=True)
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
    return SEPARATOR.join(dataset_texts(uri, label))


def find_texts(
    dataset: Annotated[DatasetName, Field(description="Набор данных ruTS")],
    author: Annotated[
        str | None,
        Field(
            description="Автор, целые слова имени в любом порядке, инициал вместо слова, без "
            "учета регистра и ё"
        ),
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
    min_len: Annotated[
        int | None, Field(description="Наименьшая длина текста в символах", ge=1)
    ] = None,
    max_len: Annotated[
        int | None, Field(description="Наибольшая длина текста в символах", ge=1)
    ] = None,
    limit: Annotated[int, Field(description="Число текстов в ответе", ge=1, le=200)] = 20,
    offset: Annotated[
        int, Field(description="Сколько найденных текстов пропустить: следующая страница", ge=0)
    ] = 0,
) -> dict[str, Any]:
    """Найти тексты в наборах данных ruTS и получить ссылки на них для других инструментов.

    Используйте, когда нужен эталонный текст или корпус: стихи поэта, проза классика, тексты для класса школы, публицистика. Тексты в ответ не попадают: ссылку "path" (ruts://datasets/<набор>/<номер>) передайте в path, reference_path, a_paths или b_paths любого инструмента вместо пути к файлу, а ссылку "query" - чтобы взять все найденные тексты: analyze_text считает их одним текстом (с per_text - таблицу статистик по каждому тексту), kwic, collocations, dispersion и keyness тексты различают, в a_paths и b_paths compare_texts это отдельные тексты корпуса. Текст длиннее лимита сервера берется по частям: "path" с ?part=<k>, k от 1 до "parts"; тексты запроса вместе ограничены тем же лимитом, и limit=<n> среди его фильтров берет первые n текстов. Тип текста text_type - точное значение из списка набора, ошибка его называет. Наборы: texts_by_grade - тексты с меткой класса школы; sov_chrest_lit - хрестоматия для 1-го класса; stalin_works - собрание сочинений Сталина; poetry_corpus - 16 405 стихотворений 194 поэтов; russian_literature - 373 произведения 12 классиков. У каждого набора свои фильтры; фильтр, которого у набора нет, дает ошибку со списком доступных. Набор нужно скачать командой ruts-mcp download <набор>; что скачано, показывает ресурс ruts://datasets.

    В результате "dataset" - набор, "n_found" - сколько текстов нашлось, "query" - ссылка на все найденные тексты, "query_chars" - их длина вместе в символах, с пустыми строками между ними, "max_text_length" - лимит сервера на текст, "texts" - limit текстов после первых offset, меньше, если они занимают больше 40 тысяч символов ответа: ссылка "path", поля записи набора (автор, название, годы, жанр, класс), длина "n_chars" в символах, а у текста длиннее лимита - число частей "parts". Ключ "warnings" - подсказки, если ничего не нашлось (темы и разделы набора, похожие авторы и названия), сколько текстов осталось за страницей и как взять тексты запроса длиннее лимита.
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
        item: dict[str, Any] = {"path": record_link(dataset, number)}
        item |= {key: value for key, value in record.items() if key not in HIDDEN_FIELDS}
        if record["n_chars"] > max_length:
            item["parts"] = len(split_parts(record_text(dataset, number), max_length))
        texts.append(item)
    texts = within_budget(texts, RESPONSE_BUDGET)
    pairs = "&".join(
        f"{key}={str(value).translate(QUERY_ESCAPES)}" for key, value in filters.items()
    )
    query = f"{DATASET_SCHEME}{dataset}" + (f"?{pairs}" if pairs else "")
    lengths = joined_lengths(dataset, found) or [0]
    warnings = [] if found else empty_hints(dataset, filters)
    shown = offset + len(texts)
    if shown < len(found):
        warnings.append(
            f"Найдено текстов: {len(found)}, показаны {offset + 1}-{shown}; следующие дает "
            f"offset={shown}"
        )
    elif found and offset >= len(found):
        warnings.append(f"Найдено текстов: {len(found)}, а offset={offset} пропускает их все")
    if lengths[-1] > max_length:
        warnings.append(
            f"Ссылка query длиннее лимита в {max_length} символов: "
            f"{limit_advice(lengths, max_length)}"
        )
    return {
        "dataset": dataset,
        "n_found": len(found),
        "query": query,
        "query_chars": lengths[-1],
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
        f"и b_paths других инструментов. {dataset_download_hint('<набор>', 'набор')}.\n"
    )
