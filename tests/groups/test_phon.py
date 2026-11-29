from ruts import PhonStats
from ruts.constants import PHON_STATS_DESC

from ruts_mcp.analysis import Analysis, clean
from ruts_mcp.groups.phon import JUNCTION_REASON, PHON_NOTES, PHON_REASONS, phon_group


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


def test_phon_undefined():
    """Текст короче окна аллитерации не дает индексов повторов"""
    stats, warnings = phon_group(Analysis("Мама мыла"))
    assert stats["alliteration"]["value"] is None
    assert stats["assonance"]["value"] is None
    (warning,) = warnings
    assert warning.startswith("Не определены на этом тексте: alliteration, assonance - текст ")


def test_phon_no_repeated_sound():
    """Индекс не определен, если ни один звук не встречается в двух словах текста"""
    stats, warnings = phon_group(Analysis("Сад лес дом мир."))
    assert stats["assonance"]["value"] is None
    (warning,) = warnings
    assert "ни один звук не встречается в двух словах текста" in warning
    # гласная «а» повторяется в словах вне одного окна: индекс 0, а не None
    stats, warnings = phon_group(Analysis("Сад лес дом мир ад."))
    assert stats["assonance"]["value"] == 0.0
    assert warnings == []


def test_phon_no_junctions():
    """Доли стыков не определены, если между всеми соседними словами знак или перенос строки"""
    stats, warnings = phon_group(Analysis("Сад, лес, дом.\nМир"))
    assert stats["p_junction_hiatus"]["value"] is None
    assert stats["p_junction_clusters"]["value"] is None
    assert warnings[-1] == (
        f"Не определены на этом тексте: p_junction_hiatus, p_junction_clusters - {JUNCTION_REASON}"
    )
