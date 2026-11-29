import base64
import struct
from typing import get_args

import pytest
from fastmcp.exceptions import ToolError
from ruts import DiversityStats

from ruts_mcp.visualize import PLOTS, Chart, visualize
from tests.conftest import PUSHKIN


def unpack(result):
    """Размер картинки PNG по ее заголовку IHDR и текст сводки"""
    image, summary = result.content
    png = base64.b64decode(image.data)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    return (width, height), len(png), summary.text


def test_charts_listed():
    assert set(get_args(Chart)) == set(PLOTS)
    for chart in PLOTS:
        assert f"- {chart}: " in visualize.__doc__


@pytest.mark.parametrize(
    "chart", ["zipf", "heaps", "spectrum", "sentence_lengths", "fingerprinting"]
)
def test_charts(chekhov, chart):
    """Картинка заданного размера и сводка с числами ruTS"""
    size, _, summary = unpack(visualize(chart, chekhov, width=640, height=400))
    assert size == (640, 400)
    assert summary


def test_summaries(chekhov):
    ds = DiversityStats(chekhov)
    assert unpack(visualize("zipf", chekhov))[2].startswith(
        "Наклон закона Ципфа (zipf_alpha группы diversity): 0.4818\nСлов: 240, разных: 154; "
        "самые частые: и (11)"
    )
    assert (
        f"(heaps_beta группы diversity): {round(ds.heaps_beta, 4)}"
        in unpack(visualize("heaps", chekhov))[2]
    )
    assert unpack(visualize("sentence_lengths", chekhov))[2] == (
        "Предложений: 41; слов в предложении - в среднем 5.854, наименьшее 1, наибольшее 20"
    )


def test_dispersion(chekhov):
    """Слова сравниваются леммами, как в инструменте dispersion"""
    _, _, summary = unpack(visualize("dispersion", chekhov, words=("тонкого", "вокзала")))
    assert summary.splitlines()[:2] == [
        "тонкий: 6 вхождений, DP 0.5",
        "вокзал: 2 вхождения, DP 0.9",
    ]
    with pytest.raises(ToolError, match=r"^Для chart=dispersion задайте слова в words$"):
        visualize("dispersion", chekhov)


def test_rhythm(dicts):
    _, _, summary = unpack(visualize("rhythm", PUSHKIN))
    assert summary.startswith("Строк: 4; метр (meter группы verse): ямб, стоп: 4\n")


def test_rhythm_without_dict(data_dir):
    with pytest.raises(ToolError, match=r"^Словарь ударений Козиева не скачан: ритм не построен"):
        visualize("rhythm", PUSHKIN)


def test_largest_image(chekhov):
    """Самая большая картинка остается небольшой: ответ не раздувает контекст агента"""
    size, length, _ = unpack(visualize("sentence_lengths", chekhov * 20, width=1200, height=900))
    assert size == (1200, 900)
    assert length < 250_000


def test_errors():
    with pytest.raises(ToolError, match=r"^В тексте нет предложений со словами$"):
        visualize("sentence_lengths", "...")
    with pytest.raises(ToolError, match=r"отсутствуют слова"):
        visualize("zipf", "...")


def test_language_warning():
    _, _, summary = unpack(visualize("heaps", "The cat sat on the mat and looked at the birds"))
    assert summary.splitlines()[-1].startswith("Букв русского алфавита - только 0%")
