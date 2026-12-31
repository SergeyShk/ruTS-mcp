import pytest
from ruts import LexicalStats
from ruts.constants import LEXICAL_STATS_DESC
from ruts.datasets import FreqDict

from ruts_mcp.analysis import NO_WORDS_WARNING, Analysis, clean
from ruts_mcp.groups.lexical import (
    CONTENT_NOT_FOUND_REASON,
    LEXICAL_NOTES,
    NOT_FOUND_REASON,
    lexical_group,
)
from ruts_mcp.groups.verse import verse_group
from tests.conftest import CAT

DICT_STATS = [
    "coverage",
    "mean_ipm",
    "mean_ipm_content",
    "mean_log_ipm",
    "mean_log_ipm_content",
    "mean_range",
    "mean_dispersion",
    "surprisal",
    "perplexity",
]


def test_lexical_group(dicts):
    stats, warnings = lexical_group(Analysis(CAT))
    expected = LexicalStats(CAT, freq_dict=FreqDict(data_dir=dicts)).get_stats()
    assert set(LEXICAL_NOTES) == set(LEXICAL_STATS_DESC)
    assert {name: item["value"] for name, item in stats.items()} == {
        name: clean(value) for name, value in expected.items()
    }
    for name, item in stats.items():
        assert item["description"].startswith(f"{LEXICAL_STATS_DESC[name]}: ")
    assert stats["coverage"]["value"] == 1.0
    assert warnings == []


def test_lexical_without_dict(data_dir):
    """Без словаря метрики по словарю - None, полосы, плотность и доли имен посчитаны"""
    stats, warnings = lexical_group(Analysis(CAT))
    assert [name for name, item in stats.items() if item["value"] is None] == DICT_STATS
    assert stats["p_top1000"]["value"] == 0.75
    assert stats["lexical_density"]["value"] == 0.625
    assert stats["p_proper_nouns"]["value"] == 0.0
    (warning,) = warnings
    assert warning.startswith(
        f"Частотный словарь Ляшевской и Шарова не скачан: метрики {', '.join(DICT_STATS)} "
        "не посчитаны. Команда ruts-mcp download (при запуске через uvx - uvx ruts-mcp download) "
        f"скачивает его в каталог {data_dir}; запускайте ее с переменной RUTS_DATA_DIR={data_dir}"
    )


NOT_FOUND = (
    "Не определены на этом тексте: mean_ipm, mean_log_ipm, mean_range, mean_dispersion - "
    f"{NOT_FOUND_REASON}"
)
CONTENT_NOT_FOUND = (
    "Не определены на этом тексте: mean_ipm_content, mean_log_ipm_content - "
    f"{CONTENT_NOT_FOUND_REASON}"
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Абырвалг кукарямба", [NOT_FOUND, CONTENT_NOT_FOUND]), ("И на", [CONTENT_NOT_FOUND])],
)
def test_lexical_undefined(dicts, text, expected):
    """Средние без найденных в словаре слов не определены, причина - в предупреждении"""
    stats, warnings = lexical_group(Analysis(text))
    assert warnings == expected
    assert stats["coverage"]["value"] == (0.0 if len(expected) == 2 else 1.0)


@pytest.mark.parametrize("group", [lexical_group, verse_group])
def test_numbers_only(dicts, group):
    """Числа - не слова для lexical и verse: группа пуста, вызов не падает"""
    name = group.__name__.removesuffix("_group")
    assert group(Analysis("2020 5.5")) == ({}, [NO_WORDS_WARNING.format(group=name)])


def test_lexical_new_metric(dicts, monkeypatch):
    """Метрика новой версии ruTS без пояснения сервера отдается с описанием ruTS"""
    monkeypatch.setitem(LEXICAL_STATS_DESC, "rare_share", "Доля редких слов")
    monkeypatch.setattr(LexicalStats, "rare_share", 0.5, raising=False)
    stats, _ = lexical_group(Analysis(CAT))
    assert stats["rare_share"] == {"value": 0.5, "description": "Доля редких слов"}


def test_lexical_damaged_dict(damaged_dict):
    """Поврежденный словарь не роняет вызов: метрики по словарю - None с предупреждением"""
    stats, warnings = lexical_group(Analysis(CAT))
    assert stats["coverage"]["value"] is None
    assert stats["p_top1000"]["value"] is not None
    assert warnings[0].startswith("Частотный словарь Ляшевской и Шарова поврежден: метрики ")
    assert "ruts-mcp download --force" in warnings[0]


def test_lexical_value_error(dicts, monkeypatch):
    """ValueError при целом словаре - ошибка, а не поврежденный словарь"""

    def fail(self):
        raise ValueError("ошибка")

    monkeypatch.setattr("ruts.LexicalStats.coverage", property(fail))
    with pytest.raises(ValueError, match="ошибка"):
        lexical_group(Analysis(CAT))
