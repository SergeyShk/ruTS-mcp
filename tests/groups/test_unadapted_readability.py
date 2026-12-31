from ruts import UnadaptedReadabilityStats
from ruts.constants import UNADAPTED_READABILITY_STATS_DESC

from ruts_mcp.analysis import NO_WORDS_WARNING, Analysis, clean
from ruts_mcp.groups.unadapted_readability import UNADAPTED_NOTES, unadapted_readability_group


def test_unadapted_readability_group(chekhov):
    stats, warnings = unadapted_readability_group(Analysis(chekhov))
    expected = UnadaptedReadabilityStats(chekhov, filter_nums=True).get_stats()
    assert set(UNADAPTED_NOTES) == set(UNADAPTED_READABILITY_STATS_DESC)
    assert {name: item["value"] for name, item in stats.items()} == {
        name: clean(value) for name, value in expected.items()
    }
    assert all("interpretation" not in item for item in stats.values())
    assert stats["gulpease"]["description"].endswith("чем больше, тем легче текст")
    assert warnings[0].startswith("Формулы unadapted_readability созданы для других языков")


def test_unadapted_readability_numbers():
    """Числа не входят в слова формул, как в группе readability"""
    text = "В 2026 году 5-й класс прочитал книгу. Это хорошо."
    stats, _ = unadapted_readability_group(Analysis(text))
    assert stats["forcast"]["value"] == clean(
        UnadaptedReadabilityStats(text, filter_nums=True).forcast
    )
    assert unadapted_readability_group(Analysis("123 456")) == (
        {},
        [NO_WORDS_WARNING.format(group="unadapted_readability")],
    )


def test_unadapted_readability_no_punctuation():
    """У текста без точек нет предложений, которые можно мерить"""
    warning = unadapted_readability_group(Analysis("кот пес " * 101))[1][1]
    assert warning.startswith("В предложении в среднем больше 100 слов")
    assert "forcast" not in warning.names
