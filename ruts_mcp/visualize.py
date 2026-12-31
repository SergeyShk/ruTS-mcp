import io
from collections import Counter
from collections.abc import Callable, Sequence
from statistics import mean, median, pstdev
from typing import TYPE_CHECKING, Annotated, Literal, cast

from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from fastmcp.utilities.types import Image
from pydantic import Field

from .analysis import clean, plural
from .corpus import dispersion_warnings, query_words, word_pairs
from .data import STRESS_DICT_TITLE, missing_warning, stress_dict
from .errors import ruts_errors
from .groups.diversity import DIVERSITY_STATS, length_warnings
from .groups.verse import METER_REASON, NO_LINES_REASON, ladder_warnings
from .inputs import PATH, TEXT, load_visualizers, read_source
from .language import language_warnings

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

Chart = Literal[
    "zipf", "heaps", "spectrum", "sentence_lengths", "dispersion", "fingerprinting", "rhythm"
]
Plot = tuple[Callable[["Axes"], object], list[str]]
DPI = 100
DISPERSION_PARTS = 10
# Окно скользящего среднего - 2 % предложений, не меньше 10: иначе у романа оно ничего не сглаживает
MIN_SENTENCE_WINDOW = 10
SENTENCE_WINDOW_SHARE = 0.02
# Дюймы справа от шкалы цвета и под ней для ее подписей: раскладка не оставляет им места
COLOR_BAR_LABELS = (0.55, 0.1)
# Строки книжной прозы доходят до 30 слогов: строка длиннее - абзац
VERSE_SYLLABLES = 30
TOP_WORDS = 5
OCCURRENCE_FORMS = ("вхождение", "вхождения", "вхождений")


def zipf_plot(text: str, words: Sequence[str]) -> Plot:
    """Закон Ципфа: частоты слов по рангу с подгонкой Ципфа-Мандельброта"""
    from ruts import DiversityStats
    from ruts.visualizers import zipf

    ds = DiversityStats(text)
    counts = Counter(ds.words)
    top = ", ".join(f"{word} ({count})" for word, count in counts.most_common(TOP_WORDS))
    return lambda ax: zipf(counts, ax=ax, show_fit=True), [
        diversity_line("zipf_alpha", ds.zipf_alpha),
        f"Слов: {len(ds.words)}, разных: {len(counts)}; самые частые: {top}",
        *length_warnings(len(ds.words)),
    ]


def heaps_plot(text: str, words: Sequence[str]) -> Plot:
    """Закон Хипса: рост словаря с длиной текста"""
    from ruts import DiversityStats
    from ruts.visualizers import heaps_plot as ruts_heaps_plot

    ds = DiversityStats(text)
    return lambda ax: ruts_heaps_plot(ds.words, ax=ax), [
        diversity_line("heaps_beta", ds.heaps_beta),
        f"Слов: {len(ds.words)}, разных: {len(set(ds.words))}",
        *length_warnings(len(ds.words)),
    ]


def spectrum_plot(text: str, words: Sequence[str]) -> Plot:
    """Частотный спектр: сколько разных слов встречается 1, 2, 3 и больше раз"""
    from ruts import DiversityStats
    from ruts.visualizers import frequency_spectrum_plot

    ds = DiversityStats(text)
    spectrum = Counter(Counter(ds.words).values())
    return lambda ax: frequency_spectrum_plot(ds.words, ax=ax), [
        diversity_line("hapax_ratio", ds.hapax_ratio),
        f"Разных слов с частотой 1: {spectrum[1]}, 2: {spectrum[2]}, 3: {spectrum[3]}",
        *length_warnings(len(ds.words)),
    ]


def sentence_lengths_plot(text: str, words: Sequence[str]) -> Plot:
    """Длины предложений по порядку со скользящим средним и распределением"""
    from ruts.visualizers import sentence_lengths, sentence_lengths_plot

    lengths = sentence_lengths(text)
    if not lengths:
        raise ToolError("В тексте нет предложений со словами")
    window = max(MIN_SENTENCE_WINDOW, round(len(lengths) * SENTENCE_WINDOW_SHARE))
    summary = (
        f"Предложений: {len(lengths)}; слов в предложении - в среднем {clean(mean(lengths)):g}, "
        f"медиана {clean(median(lengths)):g}, стандартное отклонение "
        f"{clean(pstdev(lengths)):g}, наименьшее {min(lengths)}, наибольшее {max(lengths)}"
    )
    # Скользящее среднее ruTS рисует, только если предложений не меньше окна
    if len(lengths) >= window:
        summary += f"; линия - скользящее среднее по {window} предложениям"
    return lambda ax: sentence_lengths_plot(lengths, window=window, ax=ax), [summary]


def dispersion_plot(text: str, words: Sequence[str]) -> Plot:
    """Места слов в тексте: каждое вхождение - штрих на линии текста"""
    from ruts.corpus import dispersion
    from ruts.visualizers import dispersion_plot as ruts_dispersion_plot

    if not words:
        raise ToolError("Для chart=dispersion задайте слова в words")
    pairs = word_pairs(text, lemmatize=True)
    sequence = [word for _, word in pairs]
    chosen, lemma_notes = query_words(words, pairs, lemmatize=True)
    targets = list(dict.fromkeys(chosen.values()))
    found = [dispersion(sequence, parts=DISPERSION_PARTS, word=target)[0] for target in targets]
    lines = [
        f"{item.word}: {plural(item.freq, OCCURRENCE_FORMS)}, DP {clean(item.dp)}"
        for item in found
        if item.freq
    ]
    lines.append(
        f"DP - отклонение пропорций Гриса по {DISPERSION_PARTS} частям: 0 - слово распределено "
        "по тексту равномерно, около 0.9 - все вхождения в одной части"
    )
    lines += dispersion_warnings(found, DISPERSION_PARTS) + lemma_notes
    return lambda ax: ruts_dispersion_plot(sequence, targets, ax=ax), lines


def fingerprinting_plot(text: str, words: Sequence[str]) -> Plot:
    """Литературная дактилоскопия: TTR скользящих сегментов текста цветом"""
    from ruts import DiversityStats
    from ruts.visualizers import fingerprinting

    ds = DiversityStats(text)
    segment = ds.mattr_window_len

    def draw(ax: "Axes") -> None:
        fingerprinting([list(ds.words)], segment_len=segment, ax=ax)
        # Область рассчитана на блоки многих текстов, а у одного оси сжимаются до его блока
        ax.autoscale(enable=True, tight=True)
        figure = cast("Figure", ax.figure)
        right, bottom = COLOR_BAR_LABELS / figure.get_size_inches()
        figure.set_layout_engine("constrained", rect=(0, bottom, 1 - right, 1 - bottom))

    return draw, [
        f"Квадрат - сегмент из {segment} слов со сдвигом на {max(segment // 10, 1)}, квадраты "
        "идут по строкам слева направо, цвет - TTR сегмента: однородный цвет - ровная лексика, "
        "пятна - места, где она беднее или богаче; светло-серые клетки после последнего "
        "сегмента пусты",
        diversity_line("mattr", ds.mattr, window=segment),
        *length_warnings(len(ds.words)),
    ]


def rhythm_plot(text: str, words: Sequence[str]) -> Plot:
    """Ритм стиха: строка - ряд слогов, ударные выделены"""
    from ruts import VerseStats
    from ruts.constants import VERSE_MIN_STRESSES
    from ruts.exceptions import DatasetNotFoundError
    from ruts.visualizers import rhythm_plot as ruts_rhythm_plot

    try:
        vs = VerseStats(text, stress_dict=stress_dict())
    except DatasetNotFoundError:
        raise ToolError(missing_warning(STRESS_DICT_TITLE, "ритм не построен")) from None
    if not vs.n_lines:
        raise ToolError(NO_LINES_REASON.capitalize())
    meter = f"{vs.meter}, стоп: {vs.n_feet}" if vs.meter else "не определен"
    lines = [
        f"Строк: {vs.n_lines}; метр (meter группы verse): {meter}",
        "Строка - ряд слогов, ударные выделены цветом",
    ]
    if vs.meter:
        lines[-1] += (
            ": столбцы ударений показывают метр, выпавшие из столбца ударения - отклонения от него"
        )
        lines += ladder_warnings(vs)
    else:
        reason = METER_REASON.format(min_stresses=VERSE_MIN_STRESSES).capitalize()
        lines.append(f"{reason}; картинка показывает ряды слогов без метра")
    lengths = [len(pattern) for pattern in vs.patterns]
    verses = [length for length in lengths if length <= VERSE_SYLLABLES]
    n_long = vs.n_lines - len(verses)
    # Абзацы посвящения в книге стихов сжимают строки до полоски в несколько пикселей
    is_cut = 0 < n_long < len(verses)
    if n_long:
        note = ""
        if is_cut:
            note = "; картинка обрезана по самой длинной из остальных строк"
        elif vs.meter:
            note = "; у прозы такой метр случаен"
        lines.append(
            f"Строк длиннее {VERSE_SYLLABLES} слогов, как абзацы прозы и длинные строки "
            f"верлибра: {n_long} из {vs.n_lines}{note}"
        )

    def draw(ax: "Axes") -> None:
        ruts_rhythm_plot(vs.patterns, "C", ax=ax)
        if is_cut:
            ax.set_xlim(right=max(verses) + 0.5)

    return draw, lines


def chart_figure(draw: Callable[["Axes"], object], width: int, height: int) -> "Figure":
    """Картинка графика заданного размера в пикселях"""
    from matplotlib.figure import Figure

    figure = Figure(figsize=(width / DPI, height / DPI), dpi=DPI, layout="constrained")
    ax = figure.subplots()
    draw(ax)
    legend_below(ax)
    return figure


def legend_below(ax: "Axes") -> None:
    """Легенда под графиком: на небольшой картинке она закрывает данные или сжимает оси"""
    if legend := ax.get_legend():
        labels = [text.get_text() for text in legend.get_texts()]
        handles = [handle for handle in legend.legend_handles if handle]
        legend.remove()
        ax.figure.legend(handles, labels, loc="outside lower center", fontsize="x-small")


def diversity_line(name: str, value: float, **params: object) -> str:
    """Строка сводки с мерой группы diversity: имя, значение и описание, как в analyze_text"""
    return f"{name}: {clean(value)} - {DIVERSITY_STATS[name].format(**params)}"


PLOTS: dict[str, Callable[[str, Sequence[str]], Plot]] = {
    "zipf": zipf_plot,
    "heaps": heaps_plot,
    "spectrum": spectrum_plot,
    "sentence_lengths": sentence_lengths_plot,
    "dispersion": dispersion_plot,
    "fingerprinting": fingerprinting_plot,
    "rhythm": rhythm_plot,
}


def visualize(
    chart: Annotated[Chart, Field(description="График (см. описание инструмента)")],
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    words: Annotated[
        tuple[str, ...],
        Field(description="Слова для chart=dispersion, до 10", max_length=10),
    ] = (),
    width: Annotated[int, Field(description="Ширина картинки в пикселях", ge=400, le=1200)] = 800,
    height: Annotated[int, Field(description="Высота картинки в пикселях", ge=300, le=900)] = 500,
) -> ToolResult:
    """Нарисовать график текста по визуализаторам ruTS: картинка PNG и короткая сводка числами.

    Используйте, когда распределение нагляднее показать, чем пересказать: пользователь видит картинку, а сводка дает числа для выводов. Графики chart:
    - zipf: закон Ципфа - частоты слов по рангу в логарифмическом масштабе с подгонкой Ципфа-Мандельброта; сводка - наклон и самые частые слова.
    - heaps: закон Хипса - рост числа разных слов с длиной текста; сводка - показатель закона.
    - spectrum: частотный спектр - сколько разных слов встречается 1, 2, 3 и больше раз; сводка - доля гапаксов.
    - sentence_lengths: длины предложений по порядку со скользящим средним и распределением; сводка - число, средняя и медианная длина, стандартное отклонение, наименьшая и наибольшая длина и окно скользящего среднего (2 % предложений, не меньше 10), если линия есть: у текста короче 10 предложений ее нет.
    - dispersion: места слов words (леммы) в тексте; сводка - частота и DP Гриса каждого слова.
    - fingerprinting: литературная дактилоскопия - TTR скользящих сегментов цветом, видны места, где лексика беднее или богаче; сводка - MATTR.
    - rhythm: ритм стиха - строки как ряды слогов с ударными; нужен скачанный словарь ударений; сводка - число строк и метр, предупреждение, если он не определен, как у прозы, или может быть случайным, и число строк длиннее 30 слогов: если их меньшинство, картинка обрезана по самой длинной из остальных.

    Подписи графиков - по-русски. В результате картинка и текст сводки; последние строки сводки - предупреждения, если они есть.
    """
    load_visualizers()
    text = read_source(text, path)
    with ruts_errors():
        draw, lines = PLOTS[chart](text, words)
        buffer = io.BytesIO()
        chart_figure(draw, width, height).savefig(buffer, format="png")
    summary = "\n".join(lines + language_warnings(text))
    return ToolResult(content=[Image(data=buffer.getvalue(), format="png"), summary])
