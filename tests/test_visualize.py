import base64
import io
import struct
from collections import Counter
from typing import get_args

import pytest
from fastmcp.exceptions import ToolError
from matplotlib.figure import Figure
from matplotlib.image import imread
from numpy.ma import masked
from ruts import DiversityStats, VerseStats
from ruts.corpus import dispersion as ruts_dispersion
from ruts.visualizers import sentence_lengths

from ruts_mcp.corpus import dispersion_warnings, text_words
from ruts_mcp.data import stress_dict
from ruts_mcp.groups.diversity import DIVERSITY_STATS, length_warnings
from ruts_mcp.groups.verse import ladder_warnings
from ruts_mcp.visualize import PLOTS, Chart, legend_below, visualize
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
        "Предложений: 41; слов в предложении - в среднем 5.854, медиана 5, стандартное отклонение "
        "4.502, наименьшее 1, наибольшее 20; линия - скользящее среднее по 10 предложениям"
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


@pytest.mark.parametrize(
    ("chart", "text", "message"),
    [
        ("sentence_lengths", "...", "В тексте нет предложений со словами"),
        ("zipf", "...", "В источнике данных отсутствуют слова"),
        ("rhythm", "...", "В источнике данных отсутствуют слова"),
        ("rhythm", "The cat sat", "В тексте нет строк с русскими словами"),
    ],
)
def test_errors(dicts, chart, text, message):
    with pytest.raises(ToolError, match=f"^{message}$"):
        visualize(chart, text)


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
    assert summary == (
        "Предложений: 2; слов в предложении - в среднем 2, медиана 2, стандартное отклонение 0, "
        "наименьшее 2, наибольшее 2"
    )


def test_rhythm_prose(dicts, chekhov):
    """У прозы строка - абзац: метра нет, а длинные строки без перевеса коротких не обрезаны"""
    text = " ".join(chekhov.split("\n"))
    text = f"Толстый и тонкий\n{text}"
    _, _, summary = unpack(visualize("rhythm", text))
    lines = summary.splitlines()
    assert lines[0] == "Строк: 2; метр (meter группы verse): не определен"
    assert lines[1] == "Строка - ряд слогов, ударные выделены цветом"
    assert lines[2].startswith("Метр не определен: текст не силлабо-тонический")
    assert lines[2].endswith("; картинка показывает ряды слогов без метра")
    assert lines[3:] == [
        "Строк длиннее 30 слогов, как абзацы прозы и длинные строки верлибра: 1 из 2"
    ]
    right = max(map(len, VerseStats(text, stress_dict=stress_dict()).patterns)) + 0.5
    assert axes("rhythm", text).get_xlim()[1] == right


def test_rhythm_ladder(dicts, monkeypatch):
    """О метре, который может быть случайным, предупреждение то же, что у группы verse"""
    monkeypatch.setattr("ruts_mcp.groups.verse.LADDER_PYRRHICS", 0.1)
    (warning,) = ladder_warnings(VerseStats(PUSHKIN, stress_dict=stress_dict()))
    assert unpack(visualize("rhythm", PUSHKIN))[2].splitlines()[2:] == [warning]


def test_rhythm_paragraph(dicts):
    """Метр, найденный в абзаце прозы, - случайный"""
    text = "Когда не в шутку занемог и лучше выдумать не мог, " * 2
    lines = unpack(visualize("rhythm", text))[2].splitlines()
    assert lines[0].startswith("Строк: 1; метр (meter группы verse): ямб")
    assert lines[-1].endswith("верлибра: 1 из 1; у прозы такой метр случаен")


def test_rhythm_dedication(dicts):
    """Строка прозы среди стихов их не сжимает: картинка обрезана по самому длинному стиху"""
    text = (
        "Посвящается тому, кто своей щедростью сделал возможным издание этих стихов, написанных "
        f"за многие годы и во многих городах нашей страны.\n\n{PUSHKIN}"
    )
    _, _, summary = unpack(visualize("rhythm", text))
    assert summary.splitlines()[-1] == (
        "Строк длиннее 30 слогов, как абзацы прозы и длинные строки верлибра: 1 из 5; картинка "
        "обрезана по самой длинной из остальных строк"
    )
    assert axes("rhythm", text).get_xlim()[1] == 9.5


def axes(chart, text, words=()):
    """Оси с графиком в раскладке картинки 800x500"""
    draw, _ = PLOTS[chart](text, words)
    figure = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    ax = figure.subplots()
    draw(ax)
    legend_below(ax)
    figure.draw_without_rendering()
    return ax


def test_zipf_picture(chekhov):
    """Частоты всех слов по рангу с подгонкой"""
    ax = axes("zipf", chekhov)
    curve, fit = ax.get_lines()
    counts = sorted(Counter(DiversityStats(chekhov).words).values(), reverse=True)
    assert list(curve.get_ydata()) == counts
    assert fit.get_label().startswith("Ципф-Мандельброт")


@pytest.mark.parametrize("chart", ["zipf", "heaps", "sentence_lengths", "rhythm"])
def test_legend(dicts, chekhov, chart):
    """На небольшой картинке легенда целиком стоит под графиком и осей не сжимает"""
    ax = axes(chart, chekhov)
    ax.figure.set_size_inches(4, 3)
    ax.figure.draw_without_rendering()
    (legend,) = ax.figure.legends
    extent = legend.get_window_extent()
    assert ax.get_legend() is None
    assert len(legend.get_texts()) == 2
    assert not extent.overlaps(ax.get_tightbbox())
    assert 0 <= extent.x0 < extent.x1 <= 400
    assert ax.get_window_extent().width > 250


def test_heaps_picture(chekhov):
    curve, _ = axes("heaps", chekhov).get_lines()
    words = DiversityStats(chekhov).words
    assert (curve.get_xdata()[-1], curve.get_ydata()[-1]) == (len(words), len(set(words)))


def test_spectrum_picture(chekhov):
    (points,) = axes("spectrum", chekhov).get_lines()
    spectrum = Counter(Counter(DiversityStats(chekhov).words).values())
    assert dict(zip(points.get_xdata(), points.get_ydata(), strict=True)) == spectrum


def test_sentence_lengths_picture(chekhov):
    """Все предложения и окно из сводки"""
    curve, average = axes("sentence_lengths", chekhov * 20).get_lines()
    assert list(curve.get_ydata()) == sentence_lengths(chekhov * 20)
    assert average.get_label() == "Скользящее среднее (16)"


def test_dispersion_picture(chekhov):
    """Строка на каждую лемму запроса и штрих на каждое вхождение"""
    ax = axes("dispersion", chekhov, ("тонкого", "вокзала"))
    assert [label.get_text() for label in ax.get_yticklabels()] == ["тонкий", "вокзал"]
    assert len(ax.collections[0].get_positions()) == 6


def test_fingerprinting_picture(chekhov):
    """Блок сегментов из сводки заполняет оси"""
    ax = axes("fingerprinting", chekhov)
    (mesh,) = ax.collections
    values = mesh.get_array()
    # 240 слов: 39 сегментов из 50 слов со сдвигом на 5
    assert values.count() == 39
    n_rows, n_cols = values.shape
    width, height = (abs(high - low) for low, high in (ax.get_xlim(), ax.get_ylim()))
    assert width / height == pytest.approx(n_cols / n_rows)


def test_rhythm_picture(dicts):
    """Клетки ударных слогов равны 1"""
    grid = axes("rhythm", PUSHKIN).get_images()[0].get_array()
    patterns = [
        "".join("C" if cell else "c" for cell in row if cell is not masked) for row in grid
    ]
    assert patterns == list(VerseStats(PUSHKIN, stress_dict=stress_dict()).patterns)


@pytest.mark.parametrize(("width", "height"), [(800, 500), (400, 300), (1200, 900)])
@pytest.mark.parametrize("times", [1, 5], ids=["narrow", "wide"])
def test_color_bar_labels(chekhov, times, width, height):
    """Подписи шкалы цвета не обрезаны: края картинки пусты"""
    image, _ = visualize("fingerprinting", chekhov * times, width=width, height=height).content
    pixels = imread(io.BytesIO(base64.b64decode(image.data)))
    assert (pixels[-2:] == 1).all()
    assert (pixels[:, -2:] == 1).all()


def test_rhythm_without_meter(dicts):
    _, _, summary = unpack(visualize("rhythm", "Кот\nи пес\nпод окном"))
    assert summary.splitlines()[-1].startswith("Метр не определен: текст не силлабо-тонический")
