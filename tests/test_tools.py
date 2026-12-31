import re
import unicodedata

import pytest
from fastmcp.exceptions import ToolError
from ruts.constants import MORPHOLOGY_STATS_DESC
from ruts.utils import strip_marks

from ruts_mcp.analysis import NO_WORDS_WARNING, UNDEFINED_PREFIX, Analysis, Options
from ruts_mcp.compare import compare_texts
from ruts_mcp.groups import GROUPS
from ruts_mcp.inputs import read_file
from ruts_mcp.language import markup_warnings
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


def test_analyze_text_no_groups():
    with pytest.raises(ToolError, match=r"^Группы статистик не заданы; группы: basic, "):
        analyze_text(TEXT, groups=())


def test_analyze_text_markup():
    text = f"{TEXT}\n\n```\nfor cat in house:\n    eat(cat)\n```"
    warnings = analyze_text(text, groups=("basic",))["warnings"]
    assert warnings[-1].startswith("Код, теги HTML, ссылки и строки таблиц занимают ")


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
        ({"text": TEXT}, r"^per_text считается по ссылке на набор данных в path"),
        ({"path": "/texts/1.txt"}, r"^per_text считается по ссылке на набор данных"),
        ({"path": "ruts://datasets/texts_by_grade?grade=1", "names": ("n_words",)}, r"не «группа"),
        (
            {"path": "ruts://datasets/texts_by_grade?grade=1", "names": ("basic.n_word",)},
            r"^Статистики basic.n_word нет ни у одного текста; группа basic дала: n_sents, n_words",
        ),
    ],
)
def test_per_text_errors(texts_by_grade, arguments, message):
    names = arguments.pop("names", ("basic.n_words",))
    with pytest.raises(ToolError, match=message):
        analyze_text(**arguments, per_text=names)


def test_per_text_links(texts_by_grade):
    """Таблицу дает и ссылка-запрос без фильтров, и ссылка на одну запись"""
    names = ("basic.n_words",)
    assert (
        len(
            analyze_text(path="ruts://datasets/texts_by_grade", per_text=names)["per_text"]["rows"]
        )
        == 68
    )
    (row,) = analyze_text(path="ruts://datasets/texts_by_grade/0", per_text=names)["per_text"][
        "rows"
    ]
    assert row["path"] == "ruts://datasets/texts_by_grade/0"


def test_per_text_partial_key(texts_by_grade, monkeypatch):
    """Статистика, которую группа дает не у всех текстов, у остальных - null, а не ошибка"""

    def group(analysis):
        stats = {"n_words": {"value": len(analysis.text)}}
        if analysis.text.count("Кот") > 1:
            stats["extra"] = {"value": 1}
        return stats, []

    monkeypatch.setitem(GROUPS, "basic", group)
    result = analyze_text(
        path="ruts://datasets/texts_by_grade?title=Текст 3-", per_text=("basic.extra",)
    )
    assert [row["basic.extra"] for row in result["per_text"]["rows"]] == [None, 1, 1]
    assert result["per_text"]["summary"]["basic.extra"] == {"n": 2, "mean": 1, "min": 1, "max": 1}


def test_per_text_warnings(texts_by_grade):
    """Предупреждения текстов сводятся по шаблону, о неопределенных - только запрошенные"""
    result = analyze_text(
        path="ruts://datasets/texts_by_grade?title=Текст 3-", per_text=("diversity.ttr",)
    )
    warnings = result["warnings"]
    assert len(warnings) == len({warning.split(":")[0] for warning in warnings})
    assert any(
        re.search(r"^Слов в тексте: 8-24, меньше \d+.* \(текстов: 3\)$", w) for w in warnings
    )
    assert not any(warning.startswith(UNDEFINED_PREFIX) for warning in warnings)


QUERY = "ruts://datasets/texts_by_grade?title=Текст 3-"


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("readability.consensus_grade", ["Предложений в тексте: 1-3, меньше 30"]),
        ("readability.reading_time", []),
        (
            "readability.level_mtld",
            ["Ступень норм взята", "norms_genre не задан", "Слов в тексте: 8-24, меньше 100"],
        ),
        ("lexical.mean_ipm", ["Частотный словарь Ляшевской и Шарова не скачан"]),
        ("lexical.lexical_density", []),
        ("style.spam", ["Слов в тексте: 8-24, меньше 200"]),
        ("style.cliches", []),
        ("diversity.hdd", ["Не определены на этом тексте: hdd - ", "Слов в тексте: 8-24"]),
    ],
)
def test_per_text_other_warnings(texts_by_grade, name, shown):
    """Предупреждения о статистиках, которых нет в таблице, опускаются"""
    warnings = analyze_text(path=QUERY, per_text=(name,))["warnings"]
    assert all(any(item.startswith(start) for item in warnings) for start in shown), warnings
    assert bool(warnings) is bool(shown), warnings


def test_repeated_warning():
    """О потерянных знаках предупреждают несколько групп, а в ответе это одно предупреждение"""
    groups = ("readability", "syntax", "unadapted_readability")
    warnings = analyze_text("кот пес " * 101, groups=groups)["warnings"]
    assert sum(item.startswith("В предложении в среднем больше 100") for item in warnings) == 1


def test_per_text_no_norms(texts_by_grade):
    """Статистика, которой нет ни у одного текста по известной причине, - None с предупреждением"""
    name = "readability.level_mtld"
    result = analyze_text(path=QUERY, per_text=(name,), reader_grade=8)
    assert [row[name] for row in result["per_text"]["rows"]] == [None] * 3
    (warning,) = result["warnings"]
    assert warning.startswith("Норм ступени 7-9-й класс (12-14 лет) для жанра fiction ")
    name = "readability.level_consensus_grade"
    result = analyze_text(path=QUERY, per_text=(name,), norms_genre="textbook")
    assert result["per_text"]["summary"][name]["n"] == 0
    assert any("без него нет и level_consensus_grade" in item for item in result["warnings"])


def test_per_text_markup(texts_by_grade):
    """О разметке в тексте говорит и таблица"""
    path = texts_by_grade / "grade_3" / "1"
    path.write_text(path.read_text(encoding="utf-8") + "<p>Кот</p> <b>спит</b>", encoding="utf-8")
    (expected,) = markup_warnings(read_file("ruts://datasets/texts_by_grade?title=Текст 3-1"))
    warnings = analyze_text(path=QUERY, per_text=("basic.n_words",))["warnings"]
    assert warnings == [f"{expected} (текстов: 1)"]


def test_per_text_dictionary_names(texts_by_grade):
    """Предупреждение о словаре называет только статистики таблицы"""
    (warning,) = analyze_text(path=QUERY, per_text=("lexical.mean_ipm",))["warnings"]
    assert "метрики mean_ipm не посчитаны" in warning


def test_per_text_distributions(texts_by_grade):
    names = ("basic.c_letters",)
    with pytest.raises(ToolError, match=r"; распределения дает distributions=true$"):
        analyze_text(path=QUERY, per_text=names)
    result = analyze_text(path=QUERY, per_text=names, distributions=True)
    assert result["per_text"]["summary"]["basic.c_letters"]["n"] == 3


def test_per_text_budget(texts_by_grade, monkeypatch):
    """Строки ограничены, а сводка - по всем текстам"""
    monkeypatch.setattr("ruts_mcp.tools.RESPONSE_BUDGET", 200)
    result = analyze_text(path=QUERY, per_text=("basic.n_words",))
    assert [row["title"] for row in result["per_text"]["rows"]] == ["Текст 3-1", "Текст 3-2"]
    assert result["per_text"]["summary"]["basic.n_words"]["n"] == 3
    assert result["warnings"][0].startswith("Показано строк: 2 из 3: ответ ограничен 200 ")


def test_per_text_dicts(poetry_corpus):
    """Сводка статистики-словаря - сложенные частоты по текстам"""
    result = analyze_text(
        path="ruts://datasets/poetry_corpus?author=Пушкин", per_text=("morph.pos",)
    )
    rows = [row["morph.pos"] for row in result["per_text"]["rows"]]
    totals = result["per_text"]["summary"]["morph.pos"]["totals"]
    assert totals["Имя существительное"] == sum(row.get("Имя существительное", 0) for row in rows)
