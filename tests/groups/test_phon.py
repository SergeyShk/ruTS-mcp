import pytest
from ruts import PhonStats
from ruts.constants import PHON_STATS_DESC

from ruts_mcp.analysis import Analysis, clean
from ruts_mcp.groups.phon import (
    JUNCTION_REASON,
    NO_SOUNDS_REASON,
    PHON_NOTES,
    PHON_REASONS,
    REPETITION_REASON,
    phon_group,
)


def test_phon_group(chekhov):
    stats, warnings = phon_group(Analysis(chekhov))
    ps = PhonStats(chekhov)
    assert set(PHON_NOTES) | set(PHON_REASONS) <= set(PHON_STATS_DESC)
    assert {name: item["value"] for name, item in stats.items()} == {
        name: clean(value) for name, value in ps.get_stats().items()
    }
    for name, item in stats.items():
        assert item["description"].startswith(PHON_STATS_DESC[name])
    assert stats["p_open_syllables"]["description"] == PHON_STATS_DESC["p_open_syllables"]
    assert f"окна из {ps.window_len} слов" in stats["alliteration"]["description"]
    assert stats["p_heavy_clusters"]["description"].endswith("включая одиночные согласные")
    assert stats["hardness"]["description"].endswith("чем выше, тем жестче звучание")
    assert stats["cv_entropy"]["description"].endswith("разнообразнее фонетическая форма слов")
    assert "без знака и переноса строки" in stats["p_junction_hiatus"]["description"]
    assert warnings == []


@pytest.mark.parametrize(
    ("text", "reasons"),
    [
        ("Мама мыла", [REPETITION_REASON]),
        ("Сад лес дом мир.", [REPETITION_REASON]),
        ("Сад, лес, дом.\nЛад", [JUNCTION_REASON]),
        ("Глава 12", [JUNCTION_REASON, REPETITION_REASON]),
        ("123 456 789", [NO_SOUNDS_REASON, JUNCTION_REASON, REPETITION_REASON]),
    ],
    ids=["short", "no-repetition", "no-junctions", "word-number", "numbers"],
)
def test_phon_undefined(text, reasons):
    """Неопределенные метрики отдаются с причиной: короткий текст, нет повторов, стыков, звуков"""
    stats, warnings = phon_group(Analysis(text))
    warnings = [warning for warning in warnings if warning.startswith("Не определены")]
    assert [warning.split(" - ", 1)[1] for warning in warnings] == reasons
    undefined = {name for name, item in stats.items() if item["value"] is None}
    assert undefined == {name for warning in warnings for name in warning.names}


def test_phon_repetition_outside_window():
    """Гласная «а» повторяется в словах вне одного окна: индекс 0, а не None"""
    stats, _ = phon_group(Analysis("Сад лес дом мир ад."))
    assert stats["assonance"]["value"] == 0.0


@pytest.mark.parametrize(("n_words", "expected"), [(99, 1), (100, 0)])
def test_phon_short_text(n_words, expected):
    """Индексы аллитерации и ассонанса не читаются на тексте короче 100 слов"""
    text = " ".join(["кот спит в доме на окне"] * 17)
    _, warnings = phon_group(Analysis(" ".join(text.split()[:n_words])))
    assert len(warnings) == expected
    assert all(warning.names == ("alliteration", "assonance") for warning in warnings)
