import base64
import re
import struct
from typing import get_args

import pytest
from fastmcp.exceptions import ToolError
from ruts import DiversityStats
from ruts.corpus import dispersion as ruts_dispersion

from ruts_mcp.corpus import dispersion_warnings, text_words
from ruts_mcp.groups.diversity import DIVERSITY_STATS, length_warnings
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
        f"zipf_alpha: 0.4818 - {DIVERSITY_STATS['zipf_alpha']}\nСлов: 240, разных: 154; "
        "самые частые: и (11)"
    )
    assert unpack(visualize("heaps", chekhov))[2].startswith(
        f"heaps_beta: {round(ds.heaps_beta, 4)} - {DIVERSITY_STATS['heaps_beta']}"
    )
    assert (
        "светло-серые клетки после последнего сегмента пусты"
        in unpack(visualize("fingerprinting", chekhov))[2]
    )
    assert unpack(visualize("sentence_lengths", chekhov))[2] == (
        "Предложений: 41; слов в предложении - в среднем 5.854, наименьшее 1, наибольшее 20; "
        "линия - скользящее среднее по 10 предложениям"
    )


def test_dispersion(chekhov):
    """Слова сравниваются леммами, как в инструменте dispersion"""
    _, _, summary = unpack(visualize("dispersion", chekhov, words=("тонкого", "вокзала", "слон")))
    lines = summary.splitlines()
    assert lines[:2] == ["тонкий: 6 вхождений, DP 0.5", "вокзал: 2 вхождения, DP 0.9"]
    assert lines[3:] == dispersion_warnings(
        [
            ruts_dispersion(text_words(chekhov, True), parts=10, word=word)[0]
            for word in ("тонкий", "вокзал", "слон")
        ],
        10,
    )
    assert lines[3] == "Слов нет в тексте: слон"
    with pytest.raises(ToolError, match=r"^Для chart=dispersion задайте слова в words$"):
        visualize("dispersion", chekhov)


def test_dispersion_lemma():
    """Подпись говорит, сколько вхождений формы имеют другую лемму"""
    text = "Нож из стали дорогой. Вилка тоже из стали. Дома в городе стали выше."
    _, _, summary = unpack(visualize("dispersion", text, words=("стали",)))
    assert "стали: посчитаны вхождения формы с леммой сталь - 2 из 3" in summary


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


def test_short_text_warning():
    """Сводки мер diversity предупреждают о коротком тексте, как группа diversity"""
    text = "Кот сидел на окне и смотрел на птиц, а птицы сидели на ветке."
    _, _, summary = unpack(visualize("zipf", text))
    assert summary.splitlines()[-1] == length_warnings(len(DiversityStats(text).words))[0]


def test_sentence_window(chekhov):
    """Окно скользящего среднего растет с числом предложений: 2 %, не меньше 10"""
    _, _, summary = unpack(visualize("sentence_lengths", chekhov * 20))
    assert summary.endswith("линия - скользящее среднее по 16 предложениям")


def test_sentence_window_short():
    """У текста короче окна линии скользящего среднего нет, и сводка о ней молчит"""
    _, _, summary = unpack(visualize("sentence_lengths", "Кот спит. Пес лает."))
    assert (
        summary == "Предложений: 2; слов в предложении - в среднем 2, наименьшее 2, наибольшее 2"
    )


def test_rhythm_prose(dicts, chekhov):
    """У прозы строка - абзац, и ритм предупреждает, что о метре картинка не говорит"""
    _, _, summary = unpack(visualize("rhythm", chekhov))
    assert re.search(r"\nСтрок длиннее 25 слогов: \d+ из \d+\. Так бывает в прозе", summary)


def test_rhythm_without_meter(dicts):
    _, _, summary = unpack(visualize("rhythm", "Кот\nи пес\nпод окном"))
    assert summary.splitlines()[-1].startswith("Метр не определен: ударения не складываются")
