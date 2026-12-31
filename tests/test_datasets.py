import sys

import pytest
from fastmcp.exceptions import ToolError

from ruts_mcp import datasets
from ruts_mcp.compare import compare_texts, keyness
from ruts_mcp.datasets import (
    DATASETS,
    FILTERS,
    STANZA_WARNING,
    dataset_filters,
    datasets_status,
    find_texts,
    is_writable,
    split_parts,
    text_types,
)
from ruts_mcp.inputs import read_file, read_sources, restrict_files
from ruts_mcp.tools import analyze_text
from tests.conftest import CAT, PUSHKIN

CAT_TEXT = f"{CAT}. "


def test_find_texts(texts_by_grade):
    """Фильтры ruTS отбирают записи, ссылки ведут на их тексты, текст в ответ не попадает"""
    result = find_texts("texts_by_grade", grade=1, min_len=100, limit=2)
    assert result["dataset"] == "texts_by_grade"
    assert result["n_found"] == 9
    assert result["query"] == "ruts://datasets/texts_by_grade?grade=1&min_len=100"
    first, second = result["texts"]
    assert first["path"].startswith("ruts://datasets/texts_by_grade/")
    assert first["title"] == "Текст 1-3"
    assert not {"text", "file", "id"} & set(first)
    assert first["n_chars"] == len(read_file(first["path"]))
    assert result["query_chars"] == len(read_file(result["query"])) - 2 * (result["n_found"] - 1)
    assert second["title"] == "Текст 1-4"


def test_query_text(texts_by_grade):
    """Запрос склеивает тексты всех найденных записей через пустую строку"""
    text = read_file("ruts://datasets/texts_by_grade?title=Текст 3-")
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
        (
            "ruts://datasets/texts_by_grade?author=Пушкин",
            r"нет фильтров author; есть: title, grade",
        ),
        ("ruts://datasets/texts_by_grade?grade=99", r"^Некорректно выбран уровень текста"),
        ("ruts://datasets/texts_by_grade?min_len=100000", r"по запросу .* текстов нет"),
        ("ruts://datasets/texts_by_grade?grade=XI", r"параметр grade - не целое число: 'XI'"),
        ("ruts://datasets/texts_by_grade?max_len=10.5", r"параметр max_len - не целое число"),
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
        "title",
        "year_from",
        "year_to",
        "min_len",
        "max_len",
    ]


def test_datasets_status(texts_by_grade):
    text = datasets_status()
    assert "| texts_by_grade | 68 текстов" in text
    assert "| title, grade, min_len, max_len | скачан |" in text
    assert text.count("| не скачан |") == len(DATASETS) - 1
    assert "`ruts-mcp download <набор>`" in text


def test_poetry_records(poetry_corpus):
    """У корпуса поэзии записи без файлов: одноименные стихи различает текст"""
    result = find_texts("poetry_corpus", author="Пушкин")
    assert result["n_found"] == 2
    assert [item["path"] for item in result["texts"]] == [
        "ruts://datasets/poetry_corpus/0",
        "ruts://datasets/poetry_corpus/2",
    ]
    assert read_file("ruts://datasets/poetry_corpus/0") == PUSHKIN
    assert read_file("ruts://datasets/poetry_corpus/2") == "Мороз и солнце; день чудесный!"


def test_text_type(monkeypatch, texts_by_grade):
    """Тип текста ruTS требует точно: ошибка перечисляет допустимые"""
    monkeypatch.setattr("ruts_mcp.datasets.dataset_filters", lambda name: ["text_type"])
    monkeypatch.setattr("ruts_mcp.datasets.text_types", lambda name: ["Статья", "Доклад"])
    with pytest.raises(ToolError, match=r"нет типа текстов 'доклад'; есть: Статья, Доклад$"):
        find_texts("texts_by_grade", text_type="доклад")


def test_query_limit(texts_by_grade, monkeypatch):
    """Лимит длины проверяется до склейки, и ошибка советует сузить запрос"""
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "100")
    with pytest.raises(ToolError, match=r"текстов: 68, символов: \d+ при лимите 100; сузьте"):
        read_file("ruts://datasets/texts_by_grade")


def test_compare_query_texts(texts_by_grade):
    """В корпусе compare_texts ссылка-запрос дает отдельные тексты, а не один"""
    result = compare_texts(
        a_paths=("ruts://datasets/texts_by_grade?grade=11",),
        b_paths=("ruts://datasets/texts_by_grade?grade=17",),
        whole_texts=True,
        top_n=1,
    )
    assert result["n_texts"] == {"a": 15, "b": 15}


def test_text_types(monkeypatch):
    """Типы текстов - значения поля type записей по убыванию числа текстов"""
    records = ({"type": "Сказка"}, {"type": "Рассказ"}, {"type": "Рассказ"}, {"title": "Парус"})
    monkeypatch.setattr(datasets, "dataset_records", lambda name: records)
    assert text_types("sov_chrest_lit") == ["Рассказ", "Сказка"]
    monkeypatch.setattr(datasets, "dataset_records", lambda name: records[3:])
    assert text_types("poetry_corpus") == []


def test_title_filter(poetry_corpus, texts_by_grade):
    """Название ищется подстрокой без учета регистра и ё у всех наборов"""
    result = find_texts("poetry_corpus", title="ЗИМНЕЕ")
    assert [item["path"] for item in result["texts"]] == [
        "ruts://datasets/poetry_corpus/0",
        "ruts://datasets/poetry_corpus/2",
    ]
    assert result["query"] == "ruts://datasets/poetry_corpus?title=ЗИМНЕЕ"
    assert find_texts("texts_by_grade", title="текст 11-1")["n_found"] == 7


def test_merged_repeats(poetry_corpus):
    """Повтор текста ruTS сливает с первой записью, и номера ссылок идут по записям ruTS"""
    result = find_texts("poetry_corpus", author="Пушкин")
    assert [item["path"] for item in result["texts"]] == [
        "ruts://datasets/poetry_corpus/0",
        "ruts://datasets/poetry_corpus/2",
    ]
    assert find_texts("poetry_corpus", title="Мороз")["n_found"] == 0


def test_offset(texts_by_grade):
    """offset листает найденное, предупреждение говорит, сколько осталось"""
    result = find_texts("texts_by_grade", grade=11, limit=4, offset=4)
    assert [item["title"] for item in result["texts"]] == [f"Текст 11-{n}" for n in range(5, 9)]
    assert result["warnings"] == ["Найдено текстов: 15, показаны 5-8; следующие дает offset=8"]
    assert find_texts("texts_by_grade", grade=11, offset=12)["warnings"] == []
    result = find_texts("texts_by_grade", grade=11, offset=20)
    assert result["texts"] == []
    assert result["warnings"] == ["Найдено текстов: 15, а offset=20 пропускает их все"]


def test_empty_hints(poetry_corpus):
    """Пустой результат подсказывает темы набора и авторов с той же фамилией"""
    result = find_texts("poetry_corpus", author="А. С. Пушкин", theme="природа")
    assert result["n_found"] == 0
    assert result["warnings"] == [
        "Значения theme в наборе poetry_corpus (подстрока любого подходит): «О природе»",
        "Авторы набора poetry_corpus с «пушкин»: Александр Пушкин",
    ]
    assert find_texts("poetry_corpus", theme="природа")["warnings"] == result["warnings"][:1]
    assert find_texts("poetry_corpus", author="Шекспир")["warnings"] == []
    # Слова одной длины: фамилия - то, которым кончается имя автора набора, а не имя Михаил
    assert (
        find_texts("poetry_corpus", author="Михаил Пушкин")["warnings"] == result["warnings"][1:]
    )
    assert find_texts("poetry_corpus", author="А. Шекспир")["warnings"] == []


def test_text_parts(texts_by_grade, monkeypatch):
    """Текст длиннее лимита берется по частям: ссылка на часть, ошибки ссылки на целый текст"""
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "100")
    (item,) = find_texts("texts_by_grade", grade=11, title="Текст 11-15")["texts"]
    link = item["path"]
    pieces = split_parts(CAT_TEXT * 15, 100)
    assert item["parts"] == len(pieces) > 1
    with pytest.raises(
        ToolError, match=rf"по частям - {link}\?part=1 \.\.\. {link}\?part={len(pieces)}"
    ):
        read_file(link)
    (source,) = read_sources("", f"{link}?part=2")
    assert source.text == pieces[1]
    assert source.title == f"Текст 11-15, часть 2 из {len(pieces)}"
    assert source.link == f"{link}?part=2"
    with pytest.raises(ToolError, match=rf"частей {len(pieces)}, а не 99$"):
        read_file(f"{link}?part=99")
    with pytest.raises(ToolError, match=r"параметр part - не целое число: 'x'$"):
        read_file(f"{link}?part=x")
    with pytest.raises(ToolError, match=r"есть только параметр part$"):
        read_file(f"{link}?grade=11")
    query = "ruts://datasets/texts_by_grade?grade=11&title=Текст 11-15"
    with pytest.raises(ToolError, match=rf"по частям - {link}\?part=1 "):
        read_file(query)
    with pytest.raises(ToolError, match=r"часть part бывает только у ссылки на запись"):
        read_file("ruts://datasets/texts_by_grade?grade=11&part=1")


def test_repeated_filter(texts_by_grade):
    with pytest.raises(ToolError, match=r"фильтр grade повторяется, а значение у него одно"):
        read_file("ruts://datasets/texts_by_grade?grade=1&grade=2")


def test_read_only_data_dir(data_dir, monkeypatch):
    """В образе Docker каталог закрыт для записи: ошибка советует подключить наборы каталогом"""
    monkeypatch.setattr("ruts_mcp.datasets.is_writable", lambda path: False)
    with pytest.raises(
        ToolError, match=r"закрыт для записи\. В образе Docker .* -v <каталог>/texts:"
    ):
        find_texts("poetry_corpus")


def test_is_writable(tmp_path):
    assert is_writable(tmp_path / "data" / "texts")
    if sys.platform != "win32":
        tmp_path.chmod(0o500)
        try:
            assert not is_writable(tmp_path / "data")
        finally:
            tmp_path.chmod(0o700)


def test_stanza_warning(poetry_corpus):
    """У стихов корпуса поэзии строфы не размечены, и verse об этом предупреждает"""
    warnings = analyze_text(path="ruts://datasets/poetry_corpus/0", groups=("verse",))["warnings"]
    assert STANZA_WARNING in warnings
    assert STANZA_WARNING not in analyze_text(path="ruts://datasets/poetry_corpus/0")["warnings"]
    names = ("verse.meter", "verse.n_stanzas")
    table = analyze_text(path="ruts://datasets/poetry_corpus?author=Пушкин", per_text=names)
    assert f"{STANZA_WARNING.only(['n_stanzas'])} (текстов: 2)" in table["warnings"]
    meter = analyze_text(path="ruts://datasets/poetry_corpus?author=Пушкин", per_text=names[:1])
    assert not any("строфы не размечены" in item for item in meter["warnings"])
