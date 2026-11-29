import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError

from ruts_mcp import inputs
from ruts_mcp.inputs import (
    check_length,
    load_ruts,
    normalize,
    prepare_text,
    read_file,
    read_source,
)


def test_load_ruts_concurrent(monkeypatch):
    monkeypatch.setattr(inputs, "_imported", set())
    calls = []
    monkeypatch.setattr(inputs, "importlib", SimpleNamespace(import_module=calls.append))
    threads = [threading.Thread(target=load_ruts) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert calls == list(inputs.RUTS_MODULES)
    load_ruts()
    assert len(calls) == len(inputs.RUTS_MODULES)


def test_load_ruts_modules(dicts):
    """После load_visualizers инструменты не импортируют модулей ruTS, anyTS и matplotlib вне блокировки"""
    code = (
        "import sys\n"
        "from ruts_mcp.compare import compare_texts, keyness\n"
        "from ruts_mcp.corpus import collocations, dispersion, kwic\n"
        "from ruts_mcp.groups import GROUPS\n"
        "from ruts_mcp.inputs import load_visualizers\n"
        "from ruts_mcp.tools import analyze_text\n"
        "from ruts_mcp.visualize import PLOTS, visualize\n"
        "load_visualizers()\n"
        "before = set(sys.modules)\n"
        "text = open(sys.argv[1], encoding='utf-8').read()\n"
        "analyze_text(text, groups=tuple(GROUPS))\n"
        "kwic(text, 'тонкий')\n"
        "collocations(text)\n"
        "dispersion(text, words=['тонкий'])\n"
        "keyness(text)\n"
        "compare_texts([text] * 2, [text] * 2, window=100)\n"
        "for chart in PLOTS:\n"
        "    visualize(chart, text, words=['тонкий'])\n"
        "new = set(sys.modules) - before\n"
        "print(sorted(name for name in new if name.startswith(('ruts.', 'anyts.', 'matplotlib'))))\n"
    )
    chekhov = Path(__file__).parent / "data" / "chekhov.txt"
    run = subprocess.run(
        [sys.executable, "-c", code, str(chekhov)], capture_output=True, text=True, check=True
    )
    assert run.stdout.strip() == "[]"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Да\r\nнет\rда", "Да\nнет\nда"),
        ("Моро\u0301з и со\u00adлнце", "Моро\u0301з и со\u00adлнце"),
        ("Мороз и солнце", "Мороз и солнце"),
    ],
    ids=["newlines", "marks", "plain"],
)
def test_normalize(text, expected):
    """Знаки ударения и мягкие переносы остаются: их снимает ruTS"""
    assert normalize(text) == expected


def test_check_length(monkeypatch):
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "1000")
    check_length(1000, "Корпус A")
    with pytest.raises(
        ToolError, match=r"^Корпус A длиннее лимита сервера \(символов: 1001, лимит: 1000\)"
    ):
        check_length(1001, "Корпус A")


def test_prepare_text(monkeypatch):
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "10")
    assert prepare_text("Моро\u0301з\r\n") == "Моро\u0301з\n"
    with pytest.raises(ToolError, match=r"^Эталон длиннее лимита"):
        prepare_text("а" * 11, "Эталон")
    assert prepare_text("а" * 11, check=False) == "а" * 11


def test_prepare_text_surrogate():
    with pytest.raises(ToolError, match=r"^Текст поврежден: в нем есть одиночные суррогатные"):
        prepare_text("Привет \ud800 мир")


def test_read_file(tmp_path, monkeypatch):
    path = tmp_path / "text.txt"
    path.write_text("Мама мыла раму", encoding="utf-8")
    assert read_file(str(path)) == "Мама мыла раму"
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path))
    assert read_file("~/text.txt") == "Мама мыла раму"


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("missing.txt", None, r"^Текст: не удалось прочитать файл .*missing\.txt - "),
        (
            "cp1251.txt",
            "Мама".encode("cp1251"),
            r"^Текст: файл .*cp1251\.txt не в кодировке UTF-8$",
        ),
        (
            "big.txt",
            b"a" * 41,
            r"^Текст: файл .*big\.txt больше лимита сервера \(41 байт при лимите 10",
        ),
    ],
    ids=["missing", "not-utf8", "too-big"],
)
def test_read_file_errors(tmp_path, monkeypatch, name, content, message):
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "10")
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ToolError, match=message):
        read_file(str(path))


def test_read_file_files_dir(tmp_path, monkeypatch):
    """С RUTS_MCP_FILES_DIR файл читается только из каталога, и ссылка из него не выводит"""
    root, outside = tmp_path / "texts", tmp_path / "secret.txt"
    root.mkdir()
    (root / "text.txt").write_text("Мама мыла раму", encoding="utf-8")
    outside.write_text("пароль", encoding="utf-8")
    monkeypatch.setenv("RUTS_MCP_FILES_DIR", str(root))
    assert read_file(str(root / "text.txt")) == "Мама мыла раму"
    outer = r"^Текст: файл .* вне каталога .*RUTS_MCP_FILES_DIR"
    for path in (outside, root / ".." / "secret.txt"):
        with pytest.raises(ToolError, match=outer):
            read_file(str(path))
    try:
        (root / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("символические ссылки создает только администратор Windows")
    with pytest.raises(ToolError, match=outer):
        read_file(str(root / "link.txt"))


def test_read_file_restricted(tmp_path, monkeypatch):
    """По HTTP без RUTS_MCP_FILES_DIR файлы не читаются, с ним - только из каталога"""
    monkeypatch.setattr(inputs, "_files_restricted", False)
    inputs.restrict_files()
    path = tmp_path / "text.txt"
    path.write_text("Мама мыла раму", encoding="utf-8")
    with pytest.raises(ToolError, match=r"^Эталон: сервер работает по HTTP .* не задан"):
        read_file(str(path), "Эталон")
    monkeypatch.setenv("RUTS_MCP_FILES_DIR", str(tmp_path))
    assert read_file(str(path)) == "Мама мыла раму"


def test_read_file_relative():
    with pytest.raises(ToolError, match=r"^Эталон: путь text\.txt относительный"):
        read_file("text.txt", "Эталон")


def test_read_source(tmp_path):
    path = tmp_path / "text.txt"
    path.write_bytes("Моро\u0301з\r\n".encode())
    assert read_source("", str(path)) == "Моро\u0301з\n"
    assert read_source("Мороз", None) == "Мороз"


@pytest.mark.parametrize(
    ("text", "path", "message"),
    [
        ("Мороз", "/tmp/text.txt", r"^Текст: задайте или текст, или путь к файлу, но не оба$"),
        ("", None, r"^Текст не задан: передайте текст или путь к файлу$"),
    ],
    ids=["both", "none"],
)
def test_read_source_errors(text, path, message):
    with pytest.raises(ToolError, match=message):
        read_source(text, path)
