import importlib
import io
import json
import re
import runpy
import signal
import subprocess
import sys
from importlib.metadata import version

import pytest
from ruts.datasets import FreqDict, StressDict
from ruts.exceptions import DownloadError

import ruts_mcp
from ruts_mcp import inputs
from ruts_mcp.cli import main
from ruts_mcp.server import mcp


@pytest.fixture(autouse=True)
def interrupt_handler():
    """Сервер по stdio меняет обработчик Ctrl+C всего процесса"""
    handler = signal.getsignal(signal.SIGINT)
    yield
    signal.signal(signal.SIGINT, handler)


@pytest.fixture
def runs(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp, "run", lambda **kwargs: calls.append(kwargs))
    return calls


def test_version(capsys):
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out == f"ruts-mcp {ruts_mcp.__version__}, ruts {version('ruts')}\n"


def test_run(runs):
    main([])
    assert runs == [{"show_banner": False}]


def test_run_http(runs, monkeypatch):
    """По HTTP сервер слушает заданный адрес и читает файлы только из RUTS_MCP_FILES_DIR"""
    monkeypatch.setattr(inputs, "_files_restricted", False)
    main(["--transport", "http", "--port", "9000"])
    assert runs == [
        {
            "transport": "http",
            "host": "127.0.0.1",
            "port": 9000,
            "show_banner": False,
            "host_origin_protection": "auto",
        }
    ]
    assert inputs._files_restricted


def test_invalid_settings(monkeypatch, runs, capsys):
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "many")
    with pytest.raises(SystemExit) as info:
        main([])
    assert info.value.code == 2
    assert (
        "RUTS_MCP_MAX_TEXT_LENGTH должна быть целым положительным числом, получено 'many'"
        in capsys.readouterr().err
    )
    assert runs == []


def test_module(monkeypatch, runs):
    monkeypatch.setattr(sys, "argv", ["ruts_mcp"])
    monkeypatch.delitem(sys.modules, "ruts_mcp.__main__", raising=False)
    runpy.run_module("ruts_mcp", run_name="__main__")
    assert runs == [{"show_banner": False}]


def test_module_import(runs):
    importlib.import_module("ruts_mcp.__main__")
    assert runs == []


@pytest.fixture
def downloads(monkeypatch):
    """Загрузка словарей без сети: пишет пустые файлы и запоминает force"""
    calls = []

    def download(self, force=False):
        calls.append((type(self).__name__, force))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._filepath.touch()

    monkeypatch.setattr(FreqDict, "download", download)
    monkeypatch.setattr(StressDict, "download", download)
    return calls


def test_download(downloads, runs, capsys, data_dir):
    main(["download"])
    assert capsys.readouterr().out.splitlines() == [
        f"Каталог данных: {data_dir}",
        "Частотный словарь Ляшевской и Шарова: скачивается...",
        "Частотный словарь Ляшевской и Шарова: скачан",
        "Словарь ударений Козиева: скачивается...",
        "Словарь ударений Козиева: скачан",
    ]
    main(["download"])
    assert capsys.readouterr().out.splitlines()[1:] == [
        "Частотный словарь Ляшевской и Шарова: уже скачан",
        "Словарь ударений Козиева: уже скачан",
    ]
    main(["download", "--force"])
    # Скачанное тоже идет в download(): ruTS удаляет там архивы прежних версий
    assert downloads == [
        ("FreqDict", False),
        ("StressDict", False),
        ("FreqDict", False),
        ("StressDict", False),
        ("FreqDict", True),
        ("StressDict", True),
    ]
    assert runs == []


def test_download_removes_old_model(downloads, capsys, data_dir):
    """Модель spaCy, которую скачивали прежние версии, удаляется вместе с ее каталогом"""
    model = data_dir / "spacy" / "ru_core_news_sm-3.8.0"
    model.mkdir(parents=True)
    (model / "meta.json").write_text("{}", encoding="utf-8")
    main(["download"])
    assert capsys.readouterr().out.splitlines()[1] == (
        f"Модель spaCy прежних версий сервера удалена: {data_dir / 'spacy'}"
    )
    assert not (data_dir / "spacy").exists()
    main(["download"])
    assert "Модель spaCy" not in capsys.readouterr().out


def test_download_error(downloads, monkeypatch, capsys):
    """Сбой одного словаря не отменяет другой, причина печатается, код выхода 1"""

    def fail(self, force=False):
        url = "http://dict.ruslang.ru/Freq2011.zip"
        raise DownloadError(f"Cannot download the file {url}") from OSError("connection refused")

    monkeypatch.setattr(FreqDict, "download", fail)
    with pytest.raises(SystemExit) as info:
        main(["download"])
    assert info.value.code == 1
    output = capsys.readouterr()
    assert output.err == (
        "Частотный словарь Ляшевской и Шарова: не удалось скачать - Cannot download the file "
        "http://dict.ruslang.ru/Freq2011.zip (connection refused)\n"
    )
    assert output.out.splitlines()[-1] == "Словарь ударений Козиева: скачан"
    assert downloads == [("StressDict", False)]


def test_download_names(downloads, capsys, monkeypatch, texts_by_grade):
    """Имена скачивают свои словари и наборы данных; скачанный набор пропускается"""
    fetched = []
    monkeypatch.setattr(
        "ruts.datasets.PoetryCorpus.download", lambda self, force=False: fetched.append(force)
    )
    main(["download", "stress_dict", "poetry_corpus", "texts_by_grade"])
    assert capsys.readouterr().out.splitlines()[1:] == [
        "Словарь ударений Козиева: скачивается...",
        "Словарь ударений Козиева: скачан",
        "Набор данных poetry_corpus: скачивается...",
        "Набор данных poetry_corpus: скачан",
        "Набор данных texts_by_grade: уже скачан",
    ]
    assert downloads == [("StressDict", False)]
    assert fetched == [False]


def test_download_unknown(capsys, downloads):
    with pytest.raises(SystemExit) as info:
        main(["download", "pushkin"])
    assert info.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "ruts-mcp download: ошибка: аргумент ДАННЫЕ: неизвестное значение 'pushkin' (допустимые: "
        "freq2011, stress_dict, texts_by_grade, sov_chrest_lit, stalin_works, poetry_corpus, "
        "russian_literature)"
    )
    assert downloads == []


def test_download_help(capsys):
    with pytest.raises(SystemExit):
        main(["download", "--help"])
    output = capsys.readouterr().out
    assert output.startswith("использование: ruts-mcp download [-h] [--force]")
    assert "словарь ударений Козиева" in output
    assert "spaCy" not in output


def test_help_russian(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    output = capsys.readouterr().out
    assert output.startswith(
        "использование: ruts-mcp [-h] [--version] [--transport {stdio,http}] [--host ХОСТ] "
        "[--port ПОРТ] [КОМАНДА ...]"
    )
    assert "\nпараметры:\n" in output
    assert "options" not in output


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["foo"], r"аргумент КОМАНДА: неизвестное значение 'foo' \(допустимые: '?download'?\)"),
        (["download", "--x"], "неизвестные аргументы: --x"),
        (["--version=1"], "аргумент --version: лишнее значение '1'"),
        (["--port", "abc"], "аргумент --port: не целое число 'abc'"),
        (["--port", "99999"], "аргумент --port: порт 99999 вне диапазона 1-65535"),
    ],
    ids=["choice", "unrecognized", "explicit", "int", "port"],
)
def test_errors_russian(capsys, runs, argv, message):
    with pytest.raises(SystemExit) as info:
        main(argv)
    assert info.value.code == 2
    error = capsys.readouterr().err
    assert error.startswith("использование: ruts-mcp")
    assert re.search(f"\nruts-mcp: ошибка: {message}\n$", error)
    assert runs == []


@pytest.mark.parametrize("argv", [[], ["download"]])
def test_interrupted(monkeypatch, capsys, argv):
    """Ctrl+C завершает сервер и загрузку с кодом 130 без трейсбека"""

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(mcp, "run", interrupt)
    monkeypatch.setattr(FreqDict, "download", interrupt)
    with pytest.raises(SystemExit) as info:
        main(argv)
    assert info.value.code == 130
    assert capsys.readouterr().err == ""


def test_download_error_cause_once(downloads, monkeypatch, capsys):
    """Причина, которую сообщение загрузки уже содержит, второй раз не печатается"""
    cause = OSError("connection refused")

    def fail(self, force=False):
        raise DownloadError(f"Не удалось загрузить файл: {cause}") from cause

    monkeypatch.setattr(FreqDict, "download", fail)
    with pytest.raises(SystemExit):
        main(["download", "freq2011"])
    assert capsys.readouterr().err.count("connection refused") == 1


def test_download_os_error(downloads, monkeypatch, capsys):
    def fail(self, force=False):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(StressDict, "download", fail)
    with pytest.raises(SystemExit) as info:
        main(["download"])
    assert info.value.code == 1
    assert capsys.readouterr().err == (
        "Словарь ударений Козиева: не удалось скачать - [Errno 13] Permission denied\n"
    )


def test_output_errors_replace(monkeypatch, runs):
    """Справка печатается и на консоли без кириллицы: символы заменяются, а не роняют команду"""
    buffer = io.BytesIO()
    stdout = io.TextIOWrapper(buffer, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    with pytest.raises(SystemExit):
        main(["--help"])
    stdout.flush()
    assert buffer.getvalue().startswith(b"?????????????: ruts-mcp")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows не шлет SIGINT дочернему процессу")
def test_interrupt_stdio():
    """Ctrl+C завершает сервер, который ждет следующего запроса"""
    server = subprocess.Popen(
        [sys.executable, "-m", "ruts_mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }
    request = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
    try:
        server.stdin.write(json.dumps(request).encode() + b"\n")
        server.stdin.flush()
        assert json.loads(server.stdout.readline())["id"] == 1
        server.send_signal(signal.SIGINT)
        assert server.wait(10) == -signal.SIGINT
    finally:
        server.kill()
        server.communicate()
