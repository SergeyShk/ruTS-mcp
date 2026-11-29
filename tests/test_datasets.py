import pytest
from fastmcp.exceptions import ToolError

from ruts_mcp.compare import keyness
from ruts_mcp.datasets import DATASETS, FILTERS, dataset_filters, datasets_status, find_texts
from ruts_mcp.inputs import read_file, restrict_files
from ruts_mcp.tools import analyze_text
from tests.conftest import CAT


def test_find_texts(texts_by_grade):
    """Фильтры ruTS отбирают записи, ссылки ведут на их тексты, текст в ответ не попадает"""
    result = find_texts("texts_by_grade", grade=1, min_len=100, limit=2)
    assert result["dataset"] == "texts_by_grade"
    assert result["n_found"] == 9
    assert result["query"] == "ruts://datasets/texts_by_grade?grade=1&min_len=100"
    first, second = result["texts"]
    assert first["path"].startswith("ruts://datasets/texts_by_grade/")
    assert first["subject"] == "Текст 1-3"
    assert "text" not in first and "file" not in first
    assert first["n_chars"] == len(read_file(first["path"]))
    assert second["subject"] == "Текст 1-4"


def test_query_text(texts_by_grade):
    """Запрос склеивает тексты всех найденных записей через пустую строку"""
    text = read_file("ruts://datasets/texts_by_grade?subject=Текст 3-")
    assert text.count(CAT) == 1 + 2 + 3
    assert text.count("\n\n") == 2
    assert analyze_text(path="ruts://datasets/texts_by_grade/0")["basic"]["n_words"]["value"] > 0
    result = keyness(CAT, reference_path="ruts://datasets/texts_by_grade?grade=17", min_freq=1)
    assert result["reference"].startswith("текст-эталон")


def test_dataset_links_over_http(texts_by_grade, monkeypatch):
    """Ссылки на наборы - не файлы машины: по HTTP они читаются и без RUTS_MCP_FILES_DIR"""
    from ruts_mcp import inputs

    monkeypatch.setattr(inputs, "_files_restricted", False)
    restrict_files()
    assert CAT in read_file("ruts://datasets/texts_by_grade/0")


@pytest.mark.parametrize(
    ("uri", "message"),
    [
        ("ruts://datasets/unknown/1", r"неизвестный набор"),
        ("ruts://datasets/texts_by_grade/68", r"нет записи 68, номера - от 0 до 67"),
        ("ruts://datasets/texts_by_grade/abc", r"нет записи abc"),
        ("ruts://datasets/texts_by_grade?author=Пушкин", r"нет фильтров author; есть: subject"),
        ("ruts://datasets/texts_by_grade?grade=99", r"^Некорректно выбран уровень текста"),
        ("ruts://datasets/texts_by_grade?min_len=100000", r"по запросу .* текстов нет"),
    ],
)
def test_link_errors(texts_by_grade, uri, message):
    with pytest.raises(ToolError, match=message):
        read_file(uri, "Эталон")


def test_not_downloaded(data_dir):
    with pytest.raises(ToolError, match=r"^Набор данных poetry_corpus не скачан: .* download"):
        find_texts("poetry_corpus", author="Пушкин")
    with pytest.raises(ToolError, match=r"^Набор данных texts_by_grade не скачан"):
        read_file("ruts://datasets/texts_by_grade/0")


def test_unknown_filter(texts_by_grade):
    with pytest.raises(ToolError, match=r"^У набора texts_by_grade нет фильтров author, genre"):
        find_texts("texts_by_grade", author="Пушкин", genre="prose")


def test_filters():
    """Каждый фильтр find_texts есть хотя бы у одного набора, у каждого набора есть фильтры"""
    by_dataset = {name: dataset_filters(name) for name in DATASETS}
    assert {key for keys in by_dataset.values() for key in keys} == set(FILTERS)
    assert by_dataset["russian_literature"] == [
        "author",
        "genre",
        "year_from",
        "year_to",
        "min_len",
        "max_len",
    ]


def test_datasets_status(texts_by_grade):
    text = datasets_status()
    assert "| texts_by_grade | 68 текстов" in text
    assert "| subject, grade, min_len, max_len | скачан |" in text
    assert text.count("| не скачан |") == len(DATASETS) - 1
    assert "`ruts-mcp download <набор>`" in text
