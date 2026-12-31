from pathlib import Path
from typing import get_args

import pandas as pd
import pytest
import ruts.corpus
from anyts.constants import G2_CRITICAL_VALUES, KEYNESS_MEASURES as CORE_KEYNESS_MEASURES
from fastmcp.exceptions import ToolError
from ruts.corpus import compare_corpora, keyness as ruts_keyness, text_features
from ruts.datasets import FreqDict
from ruts.utils import strip_marks

from ruts_mcp.analysis import clean
from ruts_mcp.compare import (
    COMPARISON_FIELDS,
    KEYNESS_MEASURES,
    KEYWORD_FIELDS,
    KeynessMeasure,
    auto_window,
    compare_texts,
    keyness,
)
from ruts_mcp.corpus import sentence_words, text_words
from tests.conftest import CAT, PUSHKIN
from tests.test_corpus import MARKED

REFERENCE = "Кот спал. Собака лаяла на кота, а кот спал на окне. Собака ушла."
CHEKHOV_LONG = (Path(__file__).parent / "data" / "chekhov.txt").read_text(encoding="utf-8") * 4


def rows(keywords):
    return [
        {"word": item.word} | {f: clean(getattr(item, f)) for f in KEYWORD_FIELDS}
        for item in keywords
    ]


def test_keyness_dictionary(dicts):
    """Эталон по умолчанию - частотный словарь: словоформы приводятся к его леммам"""
    result = keyness(CAT, min_freq=1)
    expected = ruts_keyness(CAT, FreqDict(data_dir=dicts), top_n=20)
    assert result["n_words"] == 8
    assert result["reference"] == "частотный словарь Ляшевской и Шарова (НКРЯ, 92 млн слов)"
    assert result["keywords"] == rows(expected)
    assert result["keywords"][0]["word"] == "кот"


def test_keyness_without_dictionary(data_dir):
    with pytest.raises(ToolError) as info:
        keyness(CAT)
    message = str(info.value)
    assert message.startswith("Частотный словарь Ляшевской и Шарова не скачан: ключевые слова")
    assert "ruts-mcp download" in message
    assert message.endswith("эталоном может быть и другой текст (reference)")


def test_keyness_reference():
    result = keyness(REFERENCE, reference=CAT, min_freq=1)
    expected = ruts_keyness(
        text_words(REFERENCE, lemmatize=True), text_words(CAT, lemmatize=True), top_n=20
    )
    assert result["reference"] == "текст-эталон, 8 слов"
    assert result["keywords"] == rows(expected)
    assert result["keywords"][0]["word"] == "собака"
    negative = keyness(REFERENCE, reference=CAT, positive=False, min_freq=1)
    assert all(item["g2"] < 0 for item in negative["keywords"])


def test_keyness_ngrams():
    """Словосочетания из n слов подряд внутри предложения - через пробел, как в тексте"""
    result = keyness(REFERENCE, reference=CAT, n=2, min_freq=1, top_n=3)
    expected = ruts_keyness(
        sentence_words(REFERENCE, lemmatize=True),
        sentence_words(CAT, lemmatize=True),
        n=2,
        top_n=3,
    )
    assert [item["word"] for item in result["keywords"]] == [
        keyword.word.replace("_", " ") for keyword in expected
    ]
    assert all(" " in item["word"] for item in result["keywords"])


def test_keyness_ngrams_sentences(texts_by_grade):
    """Словосочетание не переходит через конец предложения и границу текстов ссылки-запроса"""
    text = "Кот спит. Пес лает. " * 3
    result = keyness(text, reference=CAT, n=2, min_freq=1, lemmatize=False)
    assert [item["word"] for item in result["keywords"]] == ["кот спит", "пес лает"]
    assert result["n_words"] == 12
    words = "Кот сидит. Кот сидит"
    path = "ruts://datasets/texts_by_grade?title=Текст 3-"
    result = keyness(path=path, reference=words, n=2, min_freq=1, lemmatize=False, top_n=200)
    assert "птиц кот" not in [item["word"] for item in result["keywords"]]
    assert result["reference"] == "текст-эталон, 4 слова"


def test_keyness_underscore_word():
    """Слово с подчеркиванием - одно слово, а не словосочетание: «_» остается при n=1"""
    result = keyness("user_id хранит user_id", reference=CAT, min_freq=1, lemmatize=False)
    assert "user_id" in [item["word"] for item in result["keywords"]]


def test_keyness_ngrams_dictionary(dicts):
    with pytest.raises(ToolError, match=r"^Частотный словарь хранит слова: N-граммам"):
        keyness(REFERENCE, n=2)


def test_keyness_measures():
    assert list(get_args(KeynessMeasure)) == list(KEYNESS_MEASURES)
    assert set(KEYNESS_MEASURES) == set(CORE_KEYNESS_MEASURES)
    measure = keyness(REFERENCE, reference=CAT)["measure"]
    for level, value in G2_CRITICAL_VALUES.items():
        assert f"{value} - p < {level}" in measure
    result = keyness(REFERENCE, reference=CAT, measure="log_ratio", min_freq=1)
    assert result["measure"].startswith("log_ratio: Log Ratio (Hardie 2014)")
    assert [item["score"] for item in result["keywords"]] == [
        item["log_ratio"] for item in result["keywords"]
    ]


def test_keyness_no_keywords():
    """При min_freq=1 уменьшать нечего: предупреждение говорит, что таких слов нет"""
    assert keyness(CAT, reference=CAT, min_freq=1)["warnings"] == [
        "Слов, которые в тексте чаще, чем в эталоне, нет"
    ]
    assert keyness(CAT, reference=CAT, positive=False, min_freq=1)["warnings"] == [
        "Слов, которые в тексте реже, чем в эталоне, нет"
    ]


def test_keyness_dictionary_words(dicts):
    """Со словарем числа и латиница не сравниваются и не входят в n_words"""
    assert keyness(f"{CAT} 2020 Python", min_freq=1)["n_words"] == 8


def test_keyness_warnings():
    result = keyness(REFERENCE, reference="The cat sleeps", min_freq=10)
    assert result["warnings"] == [
        "Эталон: Букв русского алфавита - только 0%: ruTS считает статистики по правилам "
        "русского языка, для текста на другом языке значения не имеют смысла",
        "Ключевых слов с частотой от 10 нет: уменьшите min_freq",
    ]


def test_compare_texts(chekhov):
    a, b = [chekhov] * 5, [PUSHKIN * 12] * 5
    result = compare_texts(a, b, window=100, top_n=5)
    table = compare_corpora(a, b, window=100, labels=("A", "B"))
    assert result["window"] == 100
    assert result["n_windows"] == {"a": 10, "b": 10}
    assert result["n_texts"] == {"a": 5, "b": 5}
    by_feature = dict(table.iterrows())
    for item in result["features"]:
        row = by_feature[item["feature"]]
        assert item == {"feature": item["feature"]} | {
            field: clean(float(row[column])) for field, column in COMPARISON_FIELDS.items()
        }
    assert abs(result["features"][0]["cliff_delta"]) == table["cliff_delta"].abs().max()
    assert result["features"][0]["p_holm"] < 0.05


def test_compare_texts_description(chekhov):
    """Описание называет число признаков ruTS и все их префиксы"""
    features = text_features(chekhov)
    assert f"считаются {len(features)} признаков ruTS" in compare_texts.__doc__
    for prefix in {name.split("_")[0] for name in features}:
        assert f"{prefix}_ - " in compare_texts.__doc__


def test_compare_texts_ties(chekhov):
    """При равной дельте Клиффа выше признак с большей относительной разностью медиан"""
    result = compare_texts([chekhov], [PUSHKIN * 12], window=100, top_n=10)
    features = result["features"]
    assert all(abs(item["cliff_delta"]) == 1 for item in features)
    relative = [
        abs(item["median_diff"]) / max(abs(item["mean_a"]), abs(item["mean_b"]))
        for item in features
    ]
    assert relative == sorted(relative, reverse=True)
    assert result["warnings"][-1].startswith(
        "Еще 108 признаков с тем же модулем дельты Клиффа 1.0 - за пределами top_n"
    )
    everything = compare_texts([chekhov], [PUSHKIN * 12], window=100, top_n=200)
    assert not any(item.startswith("Еще ") for item in everything["warnings"])


def test_compare_texts_significant_first(chekhov, monkeypatch):
    """Значимые признаки идут первыми, как у ruTS: редкий признак со случайно большой дельтой
    не обгоняет их, а признак без статистик - в конце"""
    table = pd.DataFrame(
        {
            "n_texts_A": 2,
            "n_texts_B": 2,
            "mean_A": [1.0, 1.0, 1.0, 1.0],
            "mean_B": [2.0, 2.0, 2.0, 2.0],
            "median_diff": [-1.0, -1.0, -1.0, float("nan")],
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "cliff_delta": [-1.0, 0.5, -0.8, float("nan")],
            "p_holm": [1.0, 0.02, 0.01, float("nan")],
        },
        index=["rare", "weak", "strong", "empty"],
    )
    monkeypatch.setattr(ruts.corpus, "compare_corpora", lambda *args, **kwargs: table)
    result = compare_texts([chekhov] * 2, [chekhov] * 2, window=100)
    assert [item["feature"] for item in result["features"]] == ["strong", "weak", "rare", "empty"]


def test_compare_texts_single_texts(chekhov):
    """По два окна из одного текста: оговорка об одном тексте и о незначимости"""
    result = compare_texts([chekhov], [PUSHKIN * 12], window=100)
    assert result["n_windows"] == {"a": 2, "b": 2}
    assert result["n_texts"] == {"a": 1, "b": 1}
    assert result["features"][0]["ci_low"] is None
    one_text, not_significant = (
        next(item for item in result["warnings"] if item.startswith(start))
        for start in ("В корпусе A один текст", "Ни одно различие не значимо")
    )
    assert one_text.startswith("В корпусе A один текст: интервал разности медиан не определен")
    assert not_significant.startswith("Ни одно различие не значимо после поправки Холма")
    assert "окон в A - 2, в B - 2" in not_significant


def test_compare_texts_lost_remainders(chekhov):
    """Остатки текстов короче окна не сравниваются: ответ говорит, сколько слов не вошло"""
    result = compare_texts([chekhov], [PUSHKIN * 12] * 2, window=120)
    assert [
        item for item in result["warnings"] if item.startswith("Не вошли в сравнение слова")
    ] == [
        "Не вошли в сравнение слова корпуса B в остатках текстов короче окна в 120 слов: 216 из "
        "456 слов; окно поменьше теряет меньше текста"
    ]
    auto = compare_texts([chekhov], [PUSHKIN * 12])
    assert not any("Не вошли в сравнение" in item for item in auto["warnings"])


def test_compare_texts_min_window(chekhov):
    """При наименьшем окне совет уменьшить окно не дается"""
    warnings = compare_texts([chekhov], [PUSHKIN * 12], window=100)["warnings"]
    assert [item for item in warnings if item.startswith("Не вошли в сравнение слова")] == [
        f"Не вошли в сравнение слова корпуса {label} в остатках текстов короче окна в 100 слов: "
        f"{lost} из {total}; окно меньше 100 слов не задается, тексты целиком "
        "сравнивает whole_texts=true"
        for label, lost, total in (("A", 40, "240 слов"), ("B", 28, "228 слов"))
    ]
    significance = next(item for item in warnings if item.startswith("Ни одно различие"))
    assert "нужно больше текста, а дельта Клиффа" in significance


def test_compare_texts_auto_window(chekhov):
    """Окно по самому короткому тексту: в нем 228 слов, и он делится на два окна по 114"""
    result = compare_texts([chekhov], [PUSHKIN * 12])
    assert result["window"] == auto_window({"A": [228], "B": [228]}) == 114
    assert result["n_windows"] == {"a": 2, "b": 2}


def test_compare_texts_whole(chekhov):
    result = compare_texts([chekhov, chekhov * 2], [PUSHKIN * 12, PUSHKIN * 20], whole_texts=True)
    assert result["window"] is None
    assert result["n_windows"] == result["n_texts"] == {"a": 2, "b": 2}
    assert any("нужно больше текстов, а дельта Клиффа" in item for item in result["warnings"])


def test_compare_texts_equal(chekhov):
    """Без различий 20 окон и 4000 слов хватает, чтобы так и сказать; тексты короче окна не в счет"""
    result = compare_texts([chekhov * 17], [chekhov * 17], window=200)
    assert result["n_windows"] == {"a": 20, "b": 20}
    assert {item["cliff_delta"] for item in result["features"]} == {0.0}
    assert result["warnings"][-1].endswith(
        "в A - 20, в B - 20. Текста достаточно, и различий между корпусами не найдено"
    )
    short = [PUSHKIN] * 150
    few_words = compare_texts([chekhov * 13, *short], [chekhov * 17], window=150)
    few_windows = compare_texts([chekhov * 17], [chekhov * 17], window=250)
    whole = compare_texts([PUSHKIN * 5] * 25, [PUSHKIN * 5] * 25, whole_texts=True)
    for less, a, needed in (
        (few_words, 20, "больше текста"),
        (few_windows, 16, "больше текста"),
        (compare_texts([chekhov], [chekhov]), 2, "больше текста"),
        (whole, 25, "больше текстов"),
    ):
        assert less["n_windows"]["a"] == a
        expected = f"Такой объем не доказывает, что корпуса схожи: нужно {needed}, а"
        assert any(expected in warning for warning in less["warnings"])


@pytest.mark.parametrize(
    ("a", "b", "window"),
    [
        ([950], [950], 105),
        ([1000], [1000], 100),
        ([4000], [4000], 400),
        ([9500], [9500], 950),
        ([20_000], [20_000], 1000),
        ([600] * 4, [5000], 200),
        ([1500] * 10, [1500] * 10, 750),
        ([300], [5000], 100),
        ([600, 0, *[1000] * 20], [1000] * 20, 300),
    ],
)
def test_auto_window(a, b, window):
    """Окно по умолчанию - 10 окон; остатки текстов не складываются, а если слов мало - не теряются"""
    assert auto_window({"A": a, "B": b}) == auto_window({"A": b, "B": a}) == window


@pytest.fixture
def comparison(chekhov, monkeypatch):
    """Сравнение без признаков: таблица с одним различием и заданным p_holm"""

    def compare(a, b, p_holm=1.0, **kwargs):
        row = dict.fromkeys(COMPARISON_FIELDS.values(), 1.0) | {"p_holm": p_holm}
        counts = {"n_texts_A": len(a), "n_texts_B": len(b)}
        table = pd.DataFrame(row | counts, index=["feature"])
        monkeypatch.setattr(ruts.corpus, "compare_corpora", lambda *args, **kwargs: table)
        return compare_texts([chekhov * n for n in a], [chekhov * n for n in b], **kwargs)

    return compare


@pytest.mark.parametrize("p_holm", [0.01, 1.0])
def test_compare_texts_few_windows_given(comparison, p_holm):
    """Со своим окном, которого мало для критерия, ответ называет окно по умолчанию; значимость на это не влияет"""
    default = comparison([8], [8], p_holm)
    assert default["n_windows"] == {"a": 10, "b": 10}
    assert not any("Для критерия мало окон" in item for item in default["warnings"])
    given = comparison([8], [8], p_holm, window=300)
    assert 5 <= given["n_windows"]["a"] < 10
    assert any("Для критерия мало окон" in item for item in given["warnings"])
    window = default["window"]
    assert any(f"окно по умолчанию, {window} слов" in item for item in given["warnings"])
    enough = comparison([16], [16], p_holm, window=300)
    assert not any("Для критерия мало окон" in item for item in enough["warnings"])
    for a, b, window in ((1, 1, 100), (1, 1, None), (2, 16, 200)):
        short = comparison([a], [b], p_holm, window=window)
        assert not any("Для критерия мало окон" in item for item in short["warnings"])
    longer = comparison([8], [50], p_holm, window=300)
    assert any("Для критерия мало окон" in item for item in longer["warnings"])


def test_compare_texts_lengths(comparison):
    """О тексте вдвое длиннее другого ответ предупреждает, только если есть значимые различия"""
    for a, b, passage in (
        (8, 16, "возьмите отрывок текста B"),
        (16, 8, "возьмите отрывок текста A"),
    ):
        (warning,) = [w for w in comparison([a], [b], 0.01)["warnings"] if "намного длиннее" in w]
        assert warning.endswith(passage)
        assert not any("намного длиннее" in w for w in comparison([a], [b], 1.0)["warnings"])
    # Окон 2 и 4, а слов больше в полтора раза
    given = comparison([10], [15], 0.01, window=900)
    assert given["n_windows"] == {"a": 2, "b": 4}
    for result in (given, comparison([8], [8, 8], 0.01)):
        assert not any("намного длиннее" in w for w in result["warnings"])


def test_compare_texts_paths(tmp_path, chekhov):
    paths = []
    for name, text in (("a.txt", chekhov), ("b.txt", PUSHKIN * 12)):
        paths.append(str(tmp_path / name))
        Path(paths[-1]).write_text(text, encoding="utf-8")
    expected = compare_texts([chekhov, chekhov], [PUSHKIN * 12, PUSHKIN * 12], window=100)
    assert (
        compare_texts(
            [chekhov], b_paths=[paths[1]], a_paths=[paths[0]], b=[PUSHKIN * 12], window=100
        )
        == expected
    )


def test_compare_texts_dropped(chekhov):
    result = compare_texts([chekhov, chekhov, "Короткий текст."], [PUSHKIN * 12] * 2, window=121)
    assert result["n_texts"] == {"a": 2, "b": 2}
    assert (
        "Не вошли в сравнение тексты корпуса A короче окна в 121 слово: 1 из 3"
        in result["warnings"]
    )
    whole = compare_texts([chekhov, chekhov, "..."], [chekhov, PUSHKIN * 12], whole_texts=True)
    assert "Не вошли в сравнение тексты корпуса A без слов: 1 из 3" in whole["warnings"]


def test_compare_texts_lost_texts(chekhov):
    """Слова текстов короче окна тоже не сравниваются и входят в число потерянных"""
    result = compare_texts([chekhov, chekhov, PUSHKIN * 5], [chekhov] * 2, window=120)
    assert (
        "Не вошли в сравнение слова корпуса A в остатках текстов и в текстах короче окна в 120 "
        "слов: 95 из 575 слов; окно поменьше теряет меньше текста" in result["warnings"]
    )


def test_compare_texts_text_lengths():
    """Тексты корпусов разной длины: признаки, зависящие от длины, различаются и из-за нее"""
    whole = compare_texts([CHEKHOV_LONG] * 2, [PUSHKIN] * 2, whole_texts=True)
    warning = next(item for item in whole["warnings"] if "Средняя длина" in item)
    assert warning.startswith("Средняя длина текста в A - 960 слов, в B - 19: ")
    assert warning.endswith("сравнивайте окнами (whole_texts=false)")
    windows = compare_texts([PUSHKIN * 7] * 3, [CHEKHOV_LONG] * 2, window=100)
    assert not any("Средняя длина" in item for item in windows["warnings"])


def test_compare_texts_one_window(chekhov):
    with pytest.raises(
        ToolError, match=r"^Окон в A - 1, в B - 1: .*передайте хотя бы по два текста"
    ):
        compare_texts([chekhov], [PUSHKIN * 6], whole_texts=True)


def test_compare_texts_no_words(chekhov):
    with pytest.raises(ToolError, match=r"^Корпус B: в текстах нет слов$"):
        compare_texts([chekhov], ["", "..."])


def test_compare_texts_empty(chekhov):
    with pytest.raises(
        ToolError, match=r"^Корпус A пуст: передайте тексты в a или пути к файлам в a_paths$"
    ):
        compare_texts(b=[chekhov])


def test_compare_texts_language(chekhov):
    """Язык проверяется у каждого корпуса: короткий английский корпус не теряется в склейке"""
    english = "The cat sleeps on the window and the dog barks at the cat. " * 20
    result = compare_texts([chekhov] * 2, [english] * 2, window=100)
    assert result["warnings"][0].startswith("Корпус B: Букв русского алфавита - только 0%")


def test_compare_texts_short():
    """Окно уже наименьшее: совет - сравнить тексты целиком, а не уменьшить окно"""
    with pytest.raises(
        ToolError, match=r"наименьшего окна в 100 слов: сравните тексты целиком \(whole_texts=true"
    ):
        compare_texts(["Короткий текст"], ["Другой текст"])


def test_compare_texts_window_too_large(chekhov):
    with pytest.raises(ToolError, match=r"окна в 1000 слов: задайте window поменьше"):
        compare_texts([chekhov] * 2, [PUSHKIN * 12] * 2, window=1000)


def test_compare_texts_limit(monkeypatch, chekhov):
    """Лимит длины действует на сумму длин текстов корпуса, без разделителей"""
    monkeypatch.setenv("RUTS_MCP_MAX_TEXT_LENGTH", str(2 * len(chekhov)))
    compare_texts([chekhov, chekhov], [PUSHKIN * 12] * 2, window=100)
    with pytest.raises(
        ToolError, match=rf"^Корпус B длиннее лимита сервера \(символов: {2 * len(chekhov) + 1},"
    ):
        compare_texts([chekhov, chekhov], [chekhov, chekhov + "."])


@pytest.fixture
def pronouns(data_dir):
    """Словарь со статьями, которые лемматизатор не дает: «его» и «во» приводятся к «он» и «в»"""
    rows = (
        ("в", "pr", 30000.0),
        ("во", "pr", 600.0),
        ("со", "pr", 900.0),
        ("значит", "conj", 700.0),
        ("трудно", "adv", 250.0),
        ("товарищ", "s", 300.0),
        ("его", "apro", 2000.0),
        ("ее", "apro", 1500.0),
        ("она", "spro", 9000.0),
        ("род", "s", 300.0),
        ("родиться", "v", 200.0),
        ("кот", "s", 40.3),
        ("он", "spro", 15000.0),
        ("сон", "s", 100.0),
        ("черт", "s", 50.0),
        ("черта", "s", 60.0),
        ("видеть", "v", 800.0),
    )
    path = data_dir / "dicts"
    path.mkdir(parents=True)
    lines = ["Lemma\tPoS\tFreq(ipm)\tR\tD\tDoc"] + [
        f"{lemma}\t{pos}\t{ipm}\t90\t90\t1000" for lemma, pos, ipm in rows
    ]
    path.joinpath("freqrnc2011.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_keyness_unreachable_entries(pronouns):
    """«Его» в тексте - форма «он», поэтому статья «его» не бывает реже в тексте"""
    text = "Кот видел его во сне. Его кот спал."
    words = [item["word"] for item in keyness(text, positive=False, min_freq=1)["keywords"]]
    assert "его" not in words
    assert "во" not in words


def test_keyness_reachable_entries(pronouns):
    """Статья остается, если к ней приводится другая форма: «род» - «родиться», но «рода» - «род»;
    «его» и «ее» - леммы притяжательных, а «во», «со» и леммы не первого разбора («значит»,
    «трудно») не дает ни одна форма"""
    words = [item["word"] for item in keyness("Кот спал.", positive=False, min_freq=1)["keywords"]]
    assert {"род", "черт", "черта", "она", "его", "ее"} <= set(words)
    assert not {"во", "со", "значит", "трудно"} & set(words)


def test_keyness_abbreviations(pronouns):
    """Сокращение без своей статьи, которое ruMorph раскрывает (тов. - товарищ), отбрасывается,
    а нераскрытое (СССР) - слово вне словаря"""
    result = keyness("Тов. Петров и тов. Сидоров видели кота в СССР.", min_freq=1)
    words = [item["word"] for item in result["keywords"]]
    assert "товарищ" not in words
    assert "ссср" in words
    assert result["n_words"] == 7


def test_keyness_yo_pronoun(pronouns):
    """«Её» и «ее» - одно слово «она», как в тексте без ё"""
    with_yo = keyness("Её кот видел её.", min_freq=1)
    without_yo = keyness("Ее кот видел ее.", min_freq=1)
    assert with_yo["keywords"] == without_yo["keywords"]
    assert "она" in [item["word"] for item in with_yo["keywords"]]


def test_keyness_dictionary_yo(pronouns):
    """Слово с ё лемматизируется до замены ё: «чёрт» - «черт», а не «черта»"""
    words = [item["word"] for item in keyness("Чёрт, чёрт побери!", min_freq=1)["keywords"]]
    assert "черт" in words
    assert "черта" not in words


def test_keyness_damaged_dictionary(damaged_dict):
    with pytest.raises(
        ToolError, match=r"^Частотный словарь Ляшевской и Шарова поврежден: ключевые слова"
    ):
        keyness(CAT)


def test_keyness_no_cyrillic(dicts):
    with pytest.raises(
        ToolError, match=r"^Со словарем сравниваются только слова из кириллических"
    ):
        keyness("iPhone iPhone Wi-Fi 2020")


def test_keyness_rare_hint():
    """Совет уменьшить min_freq - только когда с min_freq=1 ключевые слова есть"""
    assert keyness(CAT, reference=CAT)["warnings"] == [
        "Слов, которые в тексте чаще, чем в эталоне, нет"
    ]


@pytest.mark.parametrize(
    ("text", "reference", "message"),
    [
        ("...", CAT, r"^В тексте нет слов$"),
        (CAT, "...", r"^В эталоне нет слов$"),
        (CAT, "", r"^Эталон не задан: передайте текст или путь к файлу$"),
    ],
    ids=["text", "reference", "empty-reference"],
)
def test_keyness_reference_errors(text, reference, message):
    with pytest.raises(ToolError, match=message):
        keyness(text, reference=reference)


def test_keyness_short_ngrams():
    """Ошибка ruTS о N-граммах с эталоном не подменяется сообщением о словаре"""
    with pytest.raises(ToolError, match=r"^В источнике данных нет N-грамм"):
        keyness("Привет.", reference=CAT, n=2)


def test_keyness_paths(tmp_path):
    text, reference = tmp_path / "text.txt", tmp_path / "reference.txt"
    text.write_text(REFERENCE, encoding="utf-8")
    reference.write_text(CAT, encoding="utf-8")
    result = keyness(path=str(text), reference_path=str(reference), min_freq=1)
    assert result == keyness(REFERENCE, reference=CAT, min_freq=1)


def test_keyness_log_ratio_note():
    measure = keyness(REFERENCE, reference=CAT, measure="log_ratio")["measure"]
    assert "при нулевой частоте в эталоне она заменяется на 0,5" in measure


@pytest.mark.parametrize("text", MARKED, ids=["marks", "nfd"])
def test_stress_marks(dicts, chekhov, text):
    """Знаки ударения, мягкие переносы и NFD не меняют ключевых слов и сравнения корпусов"""
    plain = strip_marks(text)
    for options in ({}, {"positive": False}, {"reference": CAT}):
        assert keyness(text, min_freq=1, **options) == keyness(plain, min_freq=1, **options)
    marked = text * 20
    assert compare_texts([marked] * 2, [chekhov] * 2) == compare_texts(
        [strip_marks(marked)] * 2, [chekhov] * 2
    )


def test_keyness_empty_path(dicts):
    """Пустой путь - путь не задан: эталон - словарь"""
    assert keyness(CAT, reference_path="") == keyness(CAT)


def test_keyness_weak():
    """Ключевые слова, отличие которых может быть случайным, названы"""
    result = keyness(CAT, reference=REFERENCE, min_freq=1)
    weak = [item["word"] for item in result["keywords"] if item["p_value"] >= 0.05]
    assert weak
    assert result["warnings"][-1].startswith(
        f"Ключевые слова с p_value от 0.05: {', '.join(weak)} "
    )
