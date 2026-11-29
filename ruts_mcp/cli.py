import argparse
import io
import re
import shutil
import sys
from collections.abc import Iterable, Sequence
from importlib.metadata import version
from typing import Any, NoReturn

from . import __version__
from .data import FREQ_DICT_TITLE, STRESS_DICT_TITLE, freq_dict, old_models_dir, stress_dict
from .inputs import restrict_files
from .server import mcp
from .settings import Settings

INTERRUPTED = 130
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 8000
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
        с чужими Host и Origin. Ctrl+C завершает команду с кодом 130 без
        трейсбека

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
        "задаются переменными окружения RUTS_MCP_*",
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
        help="скачать словари для групп lexical и verse",
        prog="ruts-mcp download",
        description="Скачивает частотный словарь Ляшевской и Шарова (0,5 МБ) для группы lexical "
        "и инструмента keyness и словарь ударений Козиева (11 МБ) для группы verse и графика "
        "rhythm инструмента visualize в каталог "
        "данных: RUTS_DATA_DIR, если она задана, иначе каталог данных пользователя. На диске "
        "они занимают около 85 МБ",
    )
    download_parser.options.add_argument(
        "--force",
        action="store_true",
        help="скачать заново, даже если словари уже скачаны",
    )
    args = parser.parse_args(argv)
    try:
        Settings.from_env()
    except ValueError as error:
        parser.error(str(error))
    try:
        if args.command == "download":
            download(force=args.force)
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
            mcp.run(show_banner=False)
    except KeyboardInterrupt:
        sys.exit(INTERRUPTED)


def download(force: bool = False) -> None:
    """
    Скачивание словарей для групп lexical и verse

    Описание:
        Уже скачанные словари пропускаются, если не задан force. Загрузки
        независимы: ошибка печатается с причиной, и команда завершается
        с кодом 1 после попытки скачать все. Модель spaCy, которую скачивали
        версии сервера до 0.2.0, удаляется

    Аргументы:
        force (bool): Скачать заново, даже если словари уже скачаны
    """
    from ruts import RutsError

    print(f"Каталог данных: {Settings.from_env().data_dir}")
    if old_models_dir().is_dir():
        shutil.rmtree(old_models_dir(), ignore_errors=True)
        print(f"Модель spaCy прежних версий сервера удалена: {old_models_dir()}")
    failed = False
    for title, item in ((FREQ_DICT_TITLE, freq_dict()), (STRESS_DICT_TITLE, stress_dict())):
        if item.filepath and not force:
            print(f"{title}: уже скачан")
            continue
        print(f"{title}: скачивается...", flush=True)
        try:
            item.download(force=force)
        except (RutsError, OSError) as error:
            cause = f" ({error.__cause__})" if error.__cause__ else ""
            print(f"{title}: не удалось скачать - {error}{cause}", file=sys.stderr)
            failed = True
        else:
            print(f"{title}: скачан")
    if failed:
        sys.exit(1)
