import argparse
import io
import re
import shutil
import signal
import sys
from collections.abc import Iterable, Sequence
from importlib.metadata import version
from typing import Any, NoReturn

from . import __version__
from .data import FREQ_DICT_TITLE, STRESS_DICT_TITLE, freq_dict, old_models_dir, stress_dict
from .datasets import DATASETS, is_downloaded, open_dataset
from .inputs import restrict_files
from .server import mcp
from .settings import Settings

INTERRUPTED = 130
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 8000
MAX_PORT = 65535
DICTIONARIES = ("freq2011", "stress_dict")
# Сообщения argparse, которые может получить команда; остальные печатаются как есть
ARGPARSE_ERRORS = (
    (re.compile(r"unrecognized arguments: (.*)"), "неизвестные аргументы: {0}"),
    (
        re.compile(r"argument (\S+): invalid choice: (.*?) \(choose from (.*)\)"),
        "аргумент {0}: неизвестное значение {1} (допустимые: {2})",
    ),
    (
        re.compile(r"argument (\S+): ignored explicit argument (.*)"),
        "аргумент {0}: лишнее значение {1}",
    ),
    (re.compile(r"argument (\S+): invalid int value: (.*)"), "аргумент {0}: не целое число {1}"),
)


class HelpFormatter(argparse.HelpFormatter):
    """Справка с русской строкой использования"""

    def add_usage(
        self,
        usage: str | None,
        actions: Iterable[argparse.Action],
        groups: Iterable[Any],
        prefix: str | None = None,
    ) -> None:
        super().add_usage(usage, actions, groups, "использование: " if prefix is None else prefix)


class ArgumentParser(argparse.ArgumentParser):
    """Разбор аргументов с русскими справкой и сообщениями об ошибках"""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(formatter_class=HelpFormatter, add_help=False, **kwargs)
        options = self.add_argument_group("параметры")
        options.add_argument("-h", "--help", action="help", help="показать эту справку и выйти")
        self.options = options
        self._positionals.title = "аргументы"

    def error(self, message: str) -> NoReturn:
        for pattern, template in ARGPARSE_ERRORS:
            if match := pattern.fullmatch(message):
                message = template.format(*match.groups())
                break
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: ошибка: {message}\n")


def main(argv: Sequence[str] | None = None) -> None:
    """
    Запуск сервера по stdio или HTTP или команды download

    Описание:
        Настройки проверяются до запуска: неверная переменная окружения
        останавливает команду с ее сообщением. По HTTP сервер принимает
        вызовы на http://<host>:<port>/mcp и читает файлы по path только
        из каталога RUTS_MCP_FILES_DIR; на loopback он отклоняет запросы
        с чужими Host и Origin. Ctrl+C завершает команду без трейсбека

    Аргументы:
        argv (list[str]): Аргументы командной строки; None - sys.argv
    """
    # Справка и ошибки по-русски не должны падать на консоли с однобайтной кодировкой
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    parser = ArgumentParser(
        prog="ruts-mcp",
        usage="%(prog)s [-h] [--version] [--transport {stdio,http}] [--host ХОСТ] [--port ПОРТ] "
        "[КОМАНДА ...]",
        description="MCP-сервер для ruTS: статистики русского текста как инструменты "
        "для LLM-агентов. Без команды запускает сервер, по умолчанию по stdio; настройки "
        "задаются переменными окружения RUTS_MCP_*, каталог данных - RUTS_DATA_DIR",
    )
    parser.options.add_argument(
        "--version",
        action="version",
        version=f"ruts-mcp {__version__}, ruts {version('ruts')}",
        help="показать версии ruts-mcp и ruts и выйти",
    )
    parser.options.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="транспорт сервера: stdio (по умолчанию) или http - Streamable HTTP по адресу "
        "http://ХОСТ:ПОРТ/mcp; по HTTP файлы по path читаются только из каталога "
        "RUTS_MCP_FILES_DIR",
    )
    parser.options.add_argument(
        "--host", default=HTTP_HOST, metavar="ХОСТ", help=f"хост HTTP (по умолчанию {HTTP_HOST})"
    )
    parser.options.add_argument(
        "--port",
        type=int,
        default=HTTP_PORT,
        metavar="ПОРТ",
        help=f"порт HTTP (по умолчанию {HTTP_PORT})",
    )
    commands = parser.add_subparsers(dest="command", title="команды", metavar="КОМАНДА")
    download_parser = commands.add_parser(
        "download",
        help="скачать словари для групп lexical и verse и наборы данных для find_texts",
        prog="ruts-mcp download",
        usage="%(prog)s [-h] [--force] [ДАННЫЕ ...]",
        description="Скачивает в каталог данных (RUTS_DATA_DIR, если она задана, иначе каталог "
        "данных пользователя) словари и наборы текстов ruTS. Без аргументов - оба словаря: "
        "частотный словарь Ляшевской и Шарова freq2011 (0,5 МБ) для группы lexical и "
        "инструмента keyness и словарь ударений Козиева stress_dict (11 МБ) для группы verse "
        "и графика rhythm инструмента visualize, на диске около 75 МБ. Наборы данных для "
        "find_texts скачиваются по имени, на диске набор занимает от 1 МБ до 67 МБ "
        "(russian_literature): " + ", ".join(DATASETS),
    )
    download_parser.add_argument(
        "data",
        nargs="*",
        metavar="ДАННЫЕ",
        help=f"словари {', '.join(DICTIONARIES)} или наборы данных; по умолчанию - оба словаря",
    )
    download_parser.options.add_argument(
        "--force",
        action="store_true",
        help="скачать заново, даже если данные уже скачаны",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= MAX_PORT:
        parser.error(f"аргумент --port: порт {args.port} вне диапазона 1-{MAX_PORT}")
    try:
        Settings.from_env()
    except ValueError as error:
        parser.error(str(error))
    try:
        if args.command == "download":
            known = (*DICTIONARIES, *DATASETS)
            for name in args.data:
                if name not in known:
                    download_parser.error(
                        f"аргумент ДАННЫЕ: неизвестное значение {name!r} (допустимые: "
                        f"{', '.join(known)})"
                    )
            download(args.data, force=args.force)
        elif args.transport == "http":
            restrict_files()
            # Сервер на loopback проверяет Host и Origin: защита от DNS rebinding из браузера
            mcp.run(
                transport="http",
                host=args.host,
                port=args.port,
                show_banner=False,
                host_origin_protection="auto",
            )
        else:
            # Чтение stdin не завершается по KeyboardInterrupt
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            mcp.run(show_banner=False)
    except KeyboardInterrupt:
        sys.exit(INTERRUPTED)


def download(names: Sequence[str] = (), force: bool = False) -> None:
    """
    Скачивание словарей для групп lexical и verse и наборов данных для find_texts

    Описание:
        Без имен скачиваются оба словаря. Уже скачанное не загружается заново, если
        не задан force, а архивы прежних версий рядом с ним удаляются. Загрузки независимы: ошибка печатается с причиной,
        и команда завершается с кодом 1 после попытки скачать все. Модель spaCy,
        которую скачивали версии сервера до 0.2.0, удаляется

    Аргументы:
        names (Sequence[str]): Словари freq2011, stress_dict и наборы данных; пусто - оба словаря
        force (bool): Скачать заново, даже если данные уже скачаны
    """
    from ruts import RutsError

    print(f"Каталог данных: {Settings.from_env().data_dir}")
    if old_models_dir().is_dir():
        shutil.rmtree(old_models_dir(), ignore_errors=True)
        print(f"Модель spaCy прежних версий сервера удалена: {old_models_dir()}")
    failed = False
    for name in dict.fromkeys(names or DICTIONARIES):
        item: Any
        if name in DICTIONARIES:
            title, item = (
                (FREQ_DICT_TITLE, freq_dict())
                if name == "freq2011"
                else (STRESS_DICT_TITLE, stress_dict())
            )
            done = bool(item.filepath)
        else:
            title, item, done = f"Набор данных {name}", open_dataset(name), is_downloaded(name)
        if not done or force:
            print(f"{title}: скачивается...", flush=True)
        try:
            # Скачанное download() ruTS не загружает, а удаляет архив, оставленный версиями до 1.0
            item.download(force=force)
        except (RutsError, OSError) as error:
            # Сообщение загрузки ruTS часто уже содержит причину: второй раз ее не печатаем
            reason = error.__cause__
            cause = f" ({reason})" if reason and str(reason) not in str(error) else ""
            print(f"{title}: не удалось скачать - {error}{cause}", file=sys.stderr)
            failed = True
        else:
            print(f"{title}: {'уже скачан' if done and not force else 'скачан'}")
    if failed:
        sys.exit(1)
