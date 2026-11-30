import unicodedata

import pytest
from fastmcp.exceptions import ToolError
from ruts.constants import MORPHOLOGY_STATS_DESC
from ruts.utils import strip_marks

from ruts_mcp.analysis import NO_WORDS_WARNING, Analysis, Options
from ruts_mcp.compare import compare_texts
from ruts_mcp.groups import GROUPS
from ruts_mcp.tools import analyze_text

TEXT = "Мама мыла раму. Папа читал газету."


def test_analyze_text():
    analysis = Analysis(TEXT)
    basic, _ = GROUPS["basic"](analysis)
    readability, readability_warnings = GROUPS["readability"](analysis)
    assert analyze_text(TEXT) == {
        "basic": basic,
        "readability": readability,
        "warnings": readability_warnings,
    }


def test_analyze_text_options():
    result = analyze_text(
        TEXT,
        groups=("diversity", "basic", "basic"),
        distributions=True,
        readability_preset="fiction",
    )
    assert list(result) == ["diversity", "basic", "warnings"]
    assert result["basic"] == GROUPS["basic"](Analysis(TEXT, Options(distributions=True)))[0]
    fiction = analyze_text(TEXT, groups=("readability",), readability_preset="fiction")
    assert (
        fiction["readability"]
        == GROUPS["readability"](Analysis(TEXT, Options(preset="fiction")))[0]
    )


def test_analyze_text_warnings():
    warnings = analyze_text("The text is in English.", groups=("basic", "diversity"))["warnings"]
    assert warnings[0].startswith("Букв русского алфавита - только 0%")
    assert warnings[1].startswith("Слов в тексте: 5, меньше 50")


def test_analyze_text_errors(monkeypatch):
    with pytest.raises(ToolError, match=r"^В источнике данных отсутствуют слова$"):
        analyze_text("...")
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", "10")
    with pytest.raises(ToolError, match="лимит: 10"):
        analyze_text(TEXT)


def test_analyze_text_descriptions():
    result = analyze_text(TEXT, groups=("basic", "style"), descriptions=False)
    full = analyze_text(TEXT, groups=("basic", "style"))
    for group in ("basic", "style"):
        assert all("description" not in item for item in result[group].values())
        assert {
            name: item | {"description": full[group][name]["description"]}
            for name, item in result[group].items()
        } == full[group]


def test_analyze_text_path(tmp_path):
    path = tmp_path / "text.txt"
    path.write_text(TEXT, encoding="utf-8")
    assert analyze_text(path=str(path)) == analyze_text(TEXT)


@pytest.mark.parametrize(
    "text",
    [
        "Ма\u0301ма мы\u0301ла ра\u00adму. Па\u0301па чита\u0301л газе\u0301ту.",
        unicodedata.normalize("NFD", "Мой ёжик. Папа читал газету."),
    ],
    ids=["marks", "nfd"],
)
def test_analyze_text_accents(dicts, text):
    """Ударения, мягкие переносы и NFD не меняют статистик, кроме стиха"""
    groups = tuple(group for group in GROUPS if group != "verse")
    assert analyze_text(text, groups=groups) == analyze_text(strip_marks(text), groups=groups)


def test_analyze_text_no_letters():
    warnings = analyze_text("123 456 7.89 2024", groups=("basic", "readability"))["warnings"]
    assert warnings[0].startswith("В тексте нет букв")
    assert NO_WORDS_WARNING.format(group="readability") in warnings


def test_morph_descriptions():
    """Описания инструментов называют столько признаков морфологии, сколько их в ruTS"""
    assert f"{len(MORPHOLOGY_STATS_DESC) - 1} грамматических признаков" in analyze_text.__doc__
    single = [
        f"morph_{name}_{next(iter(feature['values']))}"
        for name, feature in MORPHOLOGY_STATS_DESC.items()
        if len(feature["values"]) == 1
    ]
    assert single == ["morph_polarity_Neg", "morph_style_variant_Short"]
    assert all(name in compare_texts.__doc__ for name in single)


def test_per_text(texts_by_grade):
    """per_text: строка на текст ссылки-запроса со значениями статистик и сводка по корпусу"""
    result = analyze_text(
        path="ruts://datasets/texts_by_grade?title=Текст 3-",
        per_text=("basic.n_words", "readability.consensus_grade", "basic.n_words"),
    )
    table = result["per_text"]
    assert table["stats"] == ["basic.n_words", "readability.consensus_grade"]
    assert [(row["title"], row["basic.n_words"]) for row in table["rows"]] == [
        ("Текст 3-1", 8),
        ("Текст 3-2", 16),
        ("Текст 3-3", 24),
    ]
    first = table["rows"][0]
    expected = analyze_text(path=first["path"])["readability"]["consensus_grade"]["value"]
    assert first["readability.consensus_grade"] == expected
    assert table["summary"]["basic.n_words"] == {"n": 3, "mean": 16, "min": 8, "max": 24}
    assert set(result) == {"per_text", "warnings"}


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"text": TEXT}, r"^per_text считается по ссылке-запросу на набор данных в path"),
        ({"path": "ruts://datasets/texts_by_grade/0"}, r"по ссылке-запросу"),
        ({"path": "ruts://datasets/texts_by_grade?grade=1", "names": ("n_words",)}, r"не «группа"),
        (
            {"path": "ruts://datasets/texts_by_grade?grade=1", "names": ("basic.n_word",)},
            r"^В группе basic нет статистики n_word; есть: n_sents, n_words",
        ),
    ],
)
def test_per_text_errors(texts_by_grade, arguments, message):
    names = arguments.pop("names", ("basic.n_words",))
    with pytest.raises(ToolError, match=message):
        analyze_text(**arguments, per_text=names)
