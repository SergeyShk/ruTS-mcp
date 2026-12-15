import importlib
import threading
from dataclasses import dataclass
from pathlib import Path

from fastmcp.exceptions import ToolError

from .settings import Settings

UTF8_MAX_BYTES = 4
TEXT = "Текст на русском языке; вместо него можно задать path"
PATH = (
    "Абсолютный путь к текстовому файлу в UTF-8 на машине, где запущен сервер, или ссылка "
    "ruts://datasets/... из find_texts, вместо text: длинный текст не нужно пересылать в аргументе"
)
DATASET_SCHEME = "ruts://datasets/"


@dataclass(frozen=True)
class Source:
    """
    Текст инструмента с его местом в наборе данных

    Атрибуты:
        text (str): Текст
        link (str | None): Ссылка ruts://datasets/... на запись; None - текст не из набора
        title (str | None): Название записи набора
    """

    text: str
    link: str | None = None
    title: str | None = None


RUTS_MODULES = (
    "anyts.constants",
    "anyts.datasets",
    "ruts",
    "ruts.constants",
    "ruts.corpus",
    "ruts.corpus.collocations",
    "ruts.corpus.compare",
    "ruts.corpus.dispersion",
    "ruts.corpus.keyness",
    "ruts.corpus.kwic",
    "ruts.datasets",
    "ruts.datasets.freq2011",
    "ruts.exceptions",
    "ruts.lexical_stats",
    "ruts.style_stats",
    "ruts.utils",
)
# Графикам нужен matplotlib: он грузится только при первом вызове visualize; подмодули
# ruts.visualizers загружаются при первом обращении, поэтому перечислены все нужные
VISUALIZER_MODULES = (
    "anyts.visualizers.fingerprinting",
    "anyts.visualizers.sentences",
    "matplotlib.backends.backend_agg",
    "matplotlib.figure",
    "matplotlib.pyplot",
    "ruts.visualizers",
    "ruts.visualizers.corpus",
    "ruts.visualizers.fingerprinting",
    "ruts.visualizers.sentences",
    "ruts.visualizers.verse",
    "ruts.visualizers.vocabulary",
    "ruts.visualizers.zipf",
)

_import_lock = threading.Lock()
_imported: set[tuple[str, ...]] = set()
_files_restricted = False


def load_ruts() -> None:
    """
    Импорт ruTS и anyTS один раз на процесс, под блокировкой

    Описание:
        Инструменты выполняются в пуле потоков, а одновременный первый импорт
        ruTS из нескольких потоков ломается; модули, которые сервер
        импортирует внутри функций, загружаются здесь, и последующие импорты
        берут их из sys.modules
    """
    load_modules(RUTS_MODULES)


def load_visualizers() -> None:
    """Импорт ruTS и визуализаторов ruTS один раз на процесс, под той же блокировкой"""
    load_modules(RUTS_MODULES)
    load_modules(VISUALIZER_MODULES)


def load_modules(modules: tuple[str, ...]) -> None:
    """Импорт набора модулей один раз на процесс, под блокировкой импорта"""
    with _import_lock:
        if modules not in _imported:
            for module in modules:
                importlib.import_module(module)
            _imported.add(modules)


def normalize(text: str) -> str:
    """
    Текст с переводами строк «\\n»

    Описание:
        Знаки ударения и мягкие переносы остаются: их снимает ruTS, а стих
        берет из знака ударение

    Аргументы:
        text (str): Текст

    Вывод:
        str: Текст, где «\\r\\n» и «\\r» заменены на «\\n»

    Пример использования:
        >>> normalize("Моро\\u0301з и солнце\\r\\nДень")
        'Моро́з и солнце\\nДень'
    """
    return text.replace("\r\n", "\n").replace("\r", "\n")


def check_length(length: int, label: str) -> None:
    """
    Проверка, что текст или корпус не длиннее лимита сервера

    Аргументы:
        length (int): Число символов
        label (str): Что проверяется: «Текст», «Эталон», «Корпус A»

    Исключения:
        ToolError: Если символов больше Settings.max_text_length
    """
    limit = Settings.from_env().max_text_length
    if length > limit:
        raise ToolError(
            f"{label} длиннее лимита сервера (символов: {length}, лимит: {limit}): "
            "передайте текст короче или его часть; лимит задает переменная RUTS_MCP_MAX_TEXT_LENGTH"
        )


def prepare_text(text: str, label: str = "Текст", check: bool = True) -> str:
    """
    Проверка и нормализация текста, переданного инструменту

    Аргументы:
        text (str): Текст
        label (str): Что это за текст, для сообщений об ошибках
        check (bool): Проверить лимит длины; False - лимит проверяется для корпуса целиком

    Вывод:
        str: Нормализованный текст (normalize)

    Исключения:
        ToolError: Если в тексте есть одиночные суррогаты UTF-16 или он длиннее лимита
    """
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ToolError(
            f"{label} поврежден: в нем есть одиночные суррогатные символы UTF-16 - "
            "так бывает, если строку обрезали посреди эмодзи; передайте текст заново"
        ) from None
    if check:
        check_length(len(text), label)
    return normalize(text)


def restrict_files() -> None:
    """
    Чтение файлов по path только из каталога RUTS_MCP_FILES_DIR

    Описание:
        Вызывается перед запуском по HTTP: вызовы приходят по сети, а не от
        пользователя машины, и без ограничения клиент прочел бы любой файл,
        доступный серверу (kwic отдает текст как есть)
    """
    global _files_restricted
    _files_restricted = True


def read_file(path: str, label: str = "Текст") -> str:
    """
    Чтение текста из файла на машине сервера

    Описание:
        Ссылка ruts://datasets/... - текст из набора данных ruTS (dataset_text).
        Если задан каталог RUTS_MCP_FILES_DIR, файл должен лежать в нем,
        в том числе после разрешения символических ссылок; без каталога
        по HTTP (restrict_files) файлы не читаются

    Аргументы:
        path (str): Абсолютный путь к текстовому файлу в UTF-8, допускается «~», или ссылка
            на набор данных
        label (str): Что это за текст, для сообщений об ошибках

    Вывод:
        str: Содержимое файла

    Исключения:
        ToolError: Если путь относительный, файл вне разрешенного каталога,
            не читается, длиннее лимита или не в UTF-8
    """
    if path.startswith(DATASET_SCHEME):
        from .datasets import dataset_text

        return dataset_text(path, label)
    settings = Settings.from_env()
    if settings.files_dir is None and _files_restricted:
        raise ToolError(
            f"{label}: сервер работает по HTTP и читает файлы только из каталога "
            "RUTS_MCP_FILES_DIR, а он не задан; передайте текст аргументом"
        )
    file = Path(path).expanduser()
    if not file.is_absolute():
        raise ToolError(f"{label}: путь {path} относительный, нужен абсолютный путь к файлу")
    if settings.files_dir is not None:
        file = file.resolve()
        if not file.is_relative_to(settings.files_dir):
            raise ToolError(
                f"{label}: файл {path} вне каталога {settings.files_dir}, из которого сервер "
                "читает файлы (RUTS_MCP_FILES_DIR)"
            )
    limit = settings.max_text_length
    try:
        size = file.stat().st_size
        if size > limit * UTF8_MAX_BYTES:
            raise ToolError(
                f"{label}: файл {path} больше лимита сервера ({size} байт при лимите {limit} "
                "символов); лимит задает переменная RUTS_MCP_MAX_TEXT_LENGTH"
            )
        return file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ToolError(f"{label}: файл {path} не в кодировке UTF-8") from None
    except OSError as error:
        raise ToolError(f"{label}: не удалось прочитать файл {path} - {error.strerror}") from None


def read_texts(path: str, label: str = "Текст") -> list[str]:
    """
    Тексты корпуса по одному пути: ссылка-запрос на набор данных дает все свои тексты

    Аргументы:
        path (str): Путь к файлу или ссылка ruts://datasets/...
        label (str): Что это за тексты, для сообщений об ошибках

    Вывод:
        list[str]: Тексты по порядку

    Исключения:
        ToolError: Если файл или ссылка не читаются (read_file, dataset_texts)
    """
    if path.startswith(DATASET_SCHEME):
        from .datasets import dataset_texts

        return dataset_texts(path, label)
    return [read_file(path, label)]


def read_sources(text: str, path: str | None, label: str = "Текст") -> list[Source]:
    """
    Тексты инструмента по отдельности: ссылка-запрос на набор данных дает свои тексты
    с их ссылками и названиями, текст и файл - один текст

    Аргументы:
        text (str): Текст из аргумента
        path (str): Путь к файлу, ссылка ruts://datasets/... или None
        label (str): Что это за текст, для сообщений об ошибках

    Вывод:
        list[Source]: Нормализованные тексты (prepare_text)

    Исключения:
        ToolError: Если текст не проходит проверки read_source и dataset_sources
    """
    if path is not None and path.startswith(DATASET_SCHEME) and not text:
        from .datasets import dataset_sources

        return [
            Source(prepare_text(source.text, label, check=False), source.link, source.title)
            for source in dataset_sources(path, label)
        ]
    return [Source(read_source(text, path, label))]


def read_source(text: str, path: str | None, label: str = "Текст") -> str:
    """
    Текст инструмента: из аргумента text или из файла path, проверенный и нормализованный

    Аргументы:
        text (str): Текст из аргумента
        path (str): Путь к файлу с текстом или None
        label (str): Что это за текст, для сообщений об ошибках

    Вывод:
        str: Нормализованный текст (prepare_text)

    Исключения:
        ToolError: Если заданы и текст, и файл, или не задано ни то, ни другое,
            или текст не проходит проверки prepare_text и read_file
    """
    if path is not None and text:
        raise ToolError(f"{label}: задайте или текст, или путь к файлу, но не оба")
    if path is not None:
        text = read_file(path, label)
    elif not text:
        raise ToolError(f"{label} не задан: передайте текст или путь к файлу")
    return prepare_text(text, label)
