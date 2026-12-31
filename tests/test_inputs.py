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
    read_sources,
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
    """После load_ruts, load_corpus и load_visualizers инструменты не импортируют модулей ruTS, anyTS и
    matplotlib вне блокировки, а kwic, collocations и dispersion не загружают pandas и scipy.stats"""
    code = (
        "import sys\n"
        "from ruts_mcp.compare import compare_texts, keyness\n"
        "from ruts_mcp.corpus import collocations, dispersion, kwic\n"
        "from ruts_mcp.groups import GROUPS\n"
        "from ruts_mcp.inputs import load_corpus, load_ruts, load_visualizers\n"
        "from ruts_mcp.tools import analyze_text\n"
        "from ruts_mcp.visualize import PLOTS, visualize\n"
        "def new(before, prefixes=('ruts.', 'anyts.')):\n"
        "    return sorted(name for name in set(sys.modules) - before if name.startswith(prefixes))\n"
        "load_ruts()\n"
        "before = set(sys.modules)\n"
        "text = open(sys.argv[1], encoding='utf-8').read()\n"
        "analyze_text(text, groups=tuple(GROUPS))\n"
        "print(new(before, 'ruts.corpus'))\n"
        "calls = [\n"
        "    ('kwic', lambda: kwic('тонкий', text, by_lemma=True)),\n"
        "    ('collocations', lambda: collocations(text, node='тонкий')),\n"
        "    ('dispersion', lambda: dispersion(text, words=['тонкий'])),\n"
        "    ('keyness', lambda: (keyness(text), keyness(text, reference=text[:500], n=2))),\n"
        "    ('compare', lambda: compare_texts([text] * 2, [text] * 2, window=100)),\n"
        "]\n"
        "for module, call in calls:\n"
        "    load_corpus(module)\n"
        "    before = set(sys.modules)\n"
        "    call()\n"
        "    print(new(before))\n"
        "    if module == 'dispersion':\n"
        "        print(sorted({'pandas', 'scipy.stats'} & set(sys.modules)))\n"
        "load_visualizers()\n"
        "before = set(sys.modules)\n"
        "for chart in PLOTS:\n"
        "    visualize(chart, text, words=['тонкий'])\n"
        "print(new(before, ('ruts.', 'anyts.', 'matplotlib', 'mpl_toolkits')))\n"
    )
    chekhov = Path(__file__).parent / "data" / "chekhov.txt"
    run = subprocess.run(
        [sys.executable, "-c", code, str(chekhov)], capture_output=True, text=True, check=True
    )
    assert run.stdout.split() == ["[]"] * 8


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
            r"^Текст: файл .*cp1251\.txt - не текст в UTF-8 .*передайте текст аргументом$",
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


def test_read_file_bom(tmp_path):
    """Метка UTF-8 в начале файла - не символ текста"""
    path = tmp_path / "text.txt"
    path.write_text("Мама мыла раму", encoding="utf-8-sig")
    assert read_file(str(path)) == "Мама мыла раму"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (r"{\rtf1\ansi Мама мыла раму.}", r"- документ RTF, и его разметка считалась бы словами"),
        ("<!DOCTYPE html>\n<p>Мама</p>", r"- документ HTML, и его разметка считалась бы словами"),
        ('<?xml version="1.0"?>\n<html><p>Мама</p></html>', r"- документ HTML"),
        ('<?xml version="1.0"?>\n<FictionBook><p>Мама</p></FictionBook>', r"- документ FB2"),
        (" \n", r"text\.txt пуст$"),
    ],
    ids=["rtf", "html", "xhtml", "fb2", "empty"],
)
def test_read_file_content(tmp_path, content, message):
    """Разметка файла не считается словами, а пустой файл назван"""
    path = tmp_path / "text.txt"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ToolError, match=message):
        read_file(str(path))


def test_read_file_uri(tmp_path):
    """Путь к файлу принимается и как URI file://"""
    path = tmp_path / "мой текст.txt"
    path.write_text("Мама мыла раму", encoding="utf-8")
    assert read_file(path.as_uri()) == "Мама мыла раму"


def test_page_address():
    with pytest.raises(ToolError, match=r"^Текст: https://example\.org/a - адрес страницы"):
        read_file("https://example.org/a")


def test_empty_path():
    """Пустой путь - путь не задан"""
    assert read_source("Мороз", "") == "Мороз"
    assert [item.text for item in read_sources("Мороз", "")] == ["Мороз"]
    with pytest.raises(ToolError, match=r"^Текст не задан"):
        read_source("", "")


LABELS = pytest.mark.parametrize(
    ("label", "parameter"),
    [("Текст", "path"), ("Эталон", "reference_path"), ("Корпус A", "a_paths")],
)


@LABELS
def test_prepare_text_link(label, parameter):
    """Ссылка на набор, переданная текстом, не разбирается как текст из нескольких слов"""
    link = "ruts://datasets/poetry_corpus?author=Александр Пушкин"
    with pytest.raises(ToolError, match=rf"ссылка на набор данных, .* в {parameter}$"):
        prepare_text(f"{link}\n", label)
    assert prepare_text(f"{link}\nМороз") == f"{link}\nМороз"


@LABELS
@pytest.mark.parametrize(
    "path",
    [
        "/тексты/мое письмо.txt",
        "~/письмо.md",
        "file:///data/a.txt",
        r"C:\тексты\a.txt",
        "C:/тексты/мое письмо.txt",
    ],
)
def test_prepare_text_path(path, label, parameter):
    """Путь к файлу, переданный текстом, не разбирается как текст из нескольких слов"""
    with pytest.raises(ToolError, match=rf"путь к файлу, а не текст: .* в {parameter}$"):
        prepare_text(f"{path}\n", label)
    for text in (f"Смотри {path}", f"{path} - это файл.", f"{path}\n{path}"):
        assert prepare_text(text) == text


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
