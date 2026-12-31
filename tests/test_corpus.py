import json
import unicodedata
from collections import Counter
from typing import get_args

import pytest
from anyts.constants import (
    COLLOCATION_MEASURES as CORE_COLLOCATION_MEASURES,
    DISPERSION_STATS_DESC,
)
from fastmcp.exceptions import ToolError
from ruts.corpus import collocations as ruts_collocations, dispersion as ruts_dispersion
from ruts.utils import strip_marks

from ruts_mcp.analysis import clean
from ruts_mcp.corpus import (
    COLLOCATION_MEASURES,
    DISPERSION_FIELDS,
    CollocationMeasure,
    collocations,
    dispersion,
    kwic,
    lemma_warnings,
    one_word,
    text_words,
)

TEXT = "Кот спит. Коты играют в саду, а кот смотрит на котов. Кошка спит."
MARKED = (
    "Ко\u0301т спит. Коты\u0301 играют, а ко\u00adт смотрит на ещё одного кота\u0301.",
    unicodedata.normalize("NFD", "Кот спит. Коты играют, а кот смотрит на ещё одного кота."),
)


def test_kwic():
    result = kwic("кот", TEXT, window=2)
    assert result == {
        "n_matches": 2,
        "matches": [
            {"left": "", "keyword": "Кот", "right": "спит. Коты"},
            {"left": "саду, а", "keyword": "кот", "right": "смотрит на"},
        ],
        "warnings": [],
    }
    assert kwic("кот", TEXT, by_lemma=True)["n_matches"] == 4


def test_kwic_limit():
    result = kwic("кот", TEXT, by_lemma=True, limit=3)
    assert len(result["matches"]) == 3
    assert result["warnings"] == [
        "Вхождений: 4, показаны первые 3; больше строк дает параметр limit"
    ]


def test_kwic_max_limit(monkeypatch):
    monkeypatch.setattr("ruts_mcp.corpus.KWIC_LIMIT", 3)
    result = kwic("кот", TEXT, by_lemma=True, limit=3)
    assert result["warnings"] == [
        "Вхождений: 4, показаны первые 3; больше 3 строк за вызов не показывается"
    ]


def test_kwic_budget(monkeypatch):
    """Объем ответа ограничен: строк меньше limit, предупреждение советует уменьшить window"""
    monkeypatch.setattr("ruts_mcp.corpus.RESPONSE_BUDGET", 40)
    result = kwic("кот", TEXT, by_lemma=True, window=3)
    assert 1 <= len(result["matches"]) < 4
    assert result["warnings"] == [
        f"Вхождений: 4, показаны первые {len(result['matches'])}: ответ ограничен 40 символами "
        "строк; уменьшите window, чтобы увидеть больше строк"
    ]


def test_kwic_budget_json(monkeypatch):
    """Объем - символы строк в JSON, вместе с именами полей"""
    lines = kwic("кот", TEXT, by_lemma=True, window=3)["matches"]
    sizes = [len(json.dumps(line, ensure_ascii=False)) for line in lines]
    monkeypatch.setattr("ruts_mcp.corpus.RESPONSE_BUDGET", sizes[0] + sizes[1])
    assert kwic("кот", TEXT, by_lemma=True, window=3)["matches"] == lines[:2]


def test_kwic_stress_marks(tmp_path):
    """Знаки ударения и мягкие переносы не мешают поиску, а контекст - как в тексте"""
    path = tmp_path / "text.txt"
    path.write_text("Моро\u0301з и со\u00adлнце; день чуде\u0301сный!", encoding="utf-8")
    result = kwic("чуде\u0301сный", path=str(path))
    assert result["matches"] == [
        {"left": "Моро\u0301з и со\u00adлнце; день", "keyword": "чуде\u0301сный", "right": ""}
    ]
    assert kwic("чудесный", path=str(path))["matches"] == result["matches"]
    assert kwic("мороз", path=str(path))["n_matches"] == 1


@pytest.mark.parametrize("text", MARKED, ids=["marks", "nfd"])
def test_corpus_stress_marks(text):
    """Знаки ударения, мягкие переносы и NFD не меняют коллокаций и дисперсии"""
    plain = strip_marks(text)
    assert collocations(text, node="ко\u0301т", min_freq=1) == collocations(
        plain, node="кот", min_freq=1
    )
    words = ["кот", "еще"]
    assert dispersion(text, words=words, parts=2) == dispersion(plain, words=words, parts=2)


def test_kwic_not_found():
    """Без вхождений по словоформе предупреждение подсказывает поиск по лемме"""
    assert kwic("котам", TEXT)["warnings"] == [
        "Вхождений нет. Поиск шел по словоформе: другие формы слова находит by_lemma"
    ]
    assert kwic("собака", TEXT, by_lemma=True)["warnings"] == []


def test_kwic_errors():
    with pytest.raises(ToolError):
        kwic("...", TEXT)


def test_collocations(chekhov):
    result = collocations(chekhov, top_n=5)
    expected = ruts_collocations(text_words(chekhov, lemmatize=True), top_n=5)
    assert result["n_words"] == 240
    assert [
        (pair["left"], pair["right"], pair["freq_pair"], pair["score"])
        for pair in result["collocations"]
    ] == [(pair.left, pair.right, pair.freq_pair, clean(pair.score)) for pair in expected]
    assert result["measure"].startswith("logdice: logDice (Rychlý 2008)")
    assert "всегда стоит рядом, получает 11.7," in result["measure"]
    assert result["warnings"] == []


def test_collocations_node(chekhov):
    """Узел приводится к лемме, как слова текста"""
    result = collocations(chekhov, node="Тонкого", top_n=3)
    assert all("тонкий" in (pair["left"], pair["right"]) for pair in result["collocations"])
    assert collocations(chekhov, node="Тонкий", lemmatize=False)["collocations"]
    with pytest.raises(ToolError, match=r"^Нужно одно слово, получено 'толстый и тонкий'$"):
        collocations(chekhov, node="толстый и тонкий")


def test_collocations_side(chekhov):
    """side оставляет слова только с одной стороны node; без node это ошибка ruTS"""
    left = collocations(chekhov, node="толстый", side="left", min_freq=1)["collocations"]
    right = collocations(chekhov, node="толстый", side="right", min_freq=1)["collocations"]
    assert left and right
    assert all(pair["right"] == "толстый" for pair in left)
    assert all(pair["left"] == "толстый" for pair in right)
    with pytest.raises(ToolError, match=r"^Параметру side нужен node$"):
        collocations(chekhov, side="left")


def test_collocations_measures():
    assert list(get_args(CollocationMeasure)) == list(COLLOCATION_MEASURES)
    assert set(COLLOCATION_MEASURES) == set(CORE_COLLOCATION_MEASURES)
    result = collocations(TEXT, window=1, measure="mi", min_freq=1)
    assert result["measure"].startswith("mi: взаимная информация MI")


def test_collocations_window_scales():
    """Шкалы Дайс-мер зависят от окна: частота пары в мере делится на window"""
    assert "всегда стоит рядом, получает 0.2," in collocations(TEXT, measure="dice")["measure"]
    assert "получает 1," in collocations(TEXT, window=1, measure="min_sensitivity")["measure"]


def test_collocations_yo():
    """Буква ё сводится к е, как в kwic: «ещё» и «еще» - одно слово"""
    result = collocations("Ещё раз, и еще раз.", window=1, lemmatize=False)
    assert result["collocations"][0]["left"] == "еще"
    assert result["collocations"][0]["freq_pair"] == 2


def test_collocations_absent_node():
    assert collocations(TEXT, node="собака", min_freq=1)["warnings"] == [
        "Слова нет в тексте: собака"
    ]
    assert collocations(TEXT, node="Собаками", min_freq=1)["warnings"] == [
        "Слова нет в тексте: Собаками (собака)"
    ]


def test_collocations_not_found():
    result = collocations(TEXT, min_freq=5)
    assert result["collocations"] == []
    assert result["warnings"] == [
        "Пар, которые встречаются вместе от 5 раз на расстоянии до 5 слов, нет: "
        "уменьшите min_freq или увеличьте window"
    ]


def test_dispersion(chekhov):
    result = dispersion(chekhov, words=["Тонкого", "тонкий", "жена", "слон"], parts=5)
    sequence = text_words(chekhov, lemmatize=True)
    assert result["n_words"] == len(sequence)
    assert [item["word"] for item in result["words"]] == ["тонкий", "жена", "слон"]
    expected = ruts_dispersion(sequence, parts=5, word="тонкий")[0]
    assert result["words"][0] == {"word": "тонкий", "freq": expected.freq} | {
        field: clean(getattr(expected, field)) for field in DISPERSION_FIELDS
    }
    assert result["words"][2]["freq"] == 0
    assert result["words"][2]["dp"] is None
    assert result["warnings"] == [
        "Слов нет в тексте: слон",
        "Частота слов меньше числа частей (5): жена. Такое слово не может попасть во все части, "
        "и меры дисперсии показывают сосредоточенность даже при самом ровном распределении; "
        "для них уменьшите parts",
    ]


def test_dispersion_frequent(chekhov):
    """Слово с частотой не меньше числа частей предупреждений не получает"""
    assert dispersion(chekhov, words=["тонкий"], parts=5)["warnings"] == []


def test_dispersion_top(chekhov):
    result = dispersion(chekhov, top_n=3)
    # «его» в тексте - притяжательные («его жена»), а не формы «он»
    assert [item["word"] for item in result["words"]] == ["и", "ты", "тонкий"]
    assert set(DISPERSION_FIELDS) == set(DISPERSION_STATS_DESC)


def test_dispersion_errors():
    with pytest.raises(ToolError):
        dispersion("Кот спит", parts=5)


def test_query_lemma_in_text():
    """Слово запроса без контекста - та из его лемм, что встречается в тексте"""
    text = "Нож из стали крепкий. Нож из стали острый."
    assert collocations(text, node="стали", min_freq=1)["warnings"] == []
    found = dispersion(text, words=["стали"], parts=2)["words"][0]
    assert (found["word"], found["freq"]) == ("сталь", 2)
    # Словоформы запроса в тексте нет: лемма - из ее разборов
    other = "Сталь крепкая. Сталью режут металл. Сталь дорогая."
    assert collocations(other, node="стали", min_freq=1)["warnings"] == []
    # Словоформа запроса - сама лемма и есть в тексте: она важнее более частой леммы
    village = "Село стояло у реки. Дед сел на лавку, бабка села рядом, внуки сели у печи."
    assert dispersion(village, words=["село"], parts=2)["words"][0]["word"] == "село"


def test_query_lemma_of_form():
    """Слово запроса идет по лемме своей формы в тексте, а не по частой лемме другого слова"""
    text = "Дом из стали. Мост из стали. Мы стали ждать. Он стал выше. Она стала ниже. Оно стало."
    result = dispersion(text, words=["стали"], parts=2)
    assert result["words"][0]["word"] == "сталь"
    # Словоформа запроса - сама лемма, но только у другого слова текста
    wine = "Он пил вино. Бутылка вина стояла на столе. Стакан вина он выпил. Он признал свою вину."
    assert dispersion(wine, words=["вина"], parts=2)["words"][0]["word"] == "вино"
    # Словоформы запроса в тексте нет: сама лемма важнее более частой
    absent = "Он пил вино. Вино было красным. Он признал свою вину."
    assert dispersion(absent, words=["вина"], parts=2)["words"][0]["word"] == "вина"
    # Одно вхождение формы с другой леммой не важнее леммы запроса
    saws = "Пилы острые. Две пилы лежат в сарае. Она пила чай."
    result = dispersion(saws, words=["пила"], parts=2)
    assert (result["words"][0]["word"], result["words"][0]["freq"]) == ("пила", 2)
    assert any("другие леммы: пить (1)" in item for item in result["warnings"])


def test_lemma_warnings():
    """Вхождения формы с другой леммой не считаются, и ответ говорит, сколько их"""
    text = "Нож из стали дорогой. Вилка тоже из стали. Дома в городе стали выше."
    expected = (
        "стали: посчитаны вхождения формы с леммой сталь - 2 из 3, другие леммы: стать (1); саму "
        "форму считает lemmatize=false"
    )
    assert expected in dispersion(text, words=["стали"])["warnings"]
    assert expected in collocations(text, node="стали", min_freq=1)["warnings"]
    for result in (
        dispersion(text, words=["стали"], lemmatize=False),
        collocations(text, node="стали", min_freq=1, lemmatize=False),
        dispersion(text, words=["вилка", "море"]),
    ):
        assert not any("вхождения формы" in item for item in result["warnings"])


def test_lemma_warnings_share():
    """Одно вхождение из ста с другой леммой предупреждения не стоит"""
    assert lemma_warnings({"стали": "стать"}, {"стали": Counter(стать=99, сталь=1)}) == []
    assert lemma_warnings({"стали": "стать"}, {"стали": Counter(стать=95, сталь=5)}) != []


@pytest.mark.parametrize("window", [3, 5])
def test_collocations_chance(chekhov, window):
    """Пары ниже критического значения G², деленного на окно, как и частота пары"""
    result = collocations(chekhov, measure="log_likelihood", window=window, top_n=200)
    critical = 3.84 / window
    chance = sum(abs(item["score"]) < critical for item in result["collocations"])
    assert 0 < chance < len(result["collocations"])
    assert result["warnings"][-1].endswith(
        f"{critical:.3g}): {chance} из {len(result['collocations'])}"
    )
    assert f"окна {window}: {critical:.3g} - p < 0.05, " in result["measure"]
    strong = collocations(chekhov, measure="log_likelihood", window=window, top_n=1)
    assert strong["warnings"] == []


def test_one_word():
    assert one_word("Котами", lemmatize=True) == "кот"
    assert one_word("Котами", lemmatize=False) == "котами"
    with pytest.raises(ToolError):
        one_word("...", lemmatize=True)


def test_language_warnings():
    for tool in (kwic, collocations, dispersion):
        arguments = {"keyword": "cat"} if tool is kwic else {}
        result = tool(text="The cat sleeps and the cat eats and the cat runs", **arguments)
        assert result["warnings"][0].startswith("Букв русского алфавита - только 0%")


def test_kwic_query_texts(texts_by_grade):
    """Тексты ссылки-запроса просматриваются по отдельности: строка называет свой текст"""
    path = "ruts://datasets/texts_by_grade?title=Текст 3-"
    result = kwic("птиц", path=path, window=3)
    assert result["n_matches"] == 1 + 2 + 3
    first, second = result["matches"][:2]
    assert first["title"] == "Текст 3-1"
    assert first["path"].startswith("ruts://datasets/texts_by_grade/")
    assert second["title"] == "Текст 3-2"
    assert first["right"] == ""
    assert second["left"] == "и смотрел на"
    one = kwic("птиц", path="ruts://datasets/texts_by_grade?title=Текст 3-1")
    for line in (kwic("кот", TEXT)["matches"][0], one["matches"][0]):
        assert set(line) == {"left", "keyword", "right"}


def test_dispersion_query_texts(texts_by_grade):
    """Частями дисперсии ссылки-запроса служат ее тексты, а не parts"""
    path = "ruts://datasets/texts_by_grade?title=Текст 3-"
    result = dispersion(path=path, words=["кот"], parts=5)
    assert result["n_parts"] == 3
    assert result["words"][0]["freq"] == 1 + 2 + 3
    assert result["words"][0]["dp"] == 0
    assert result["warnings"] == []
    assert dispersion(TEXT, parts=2)["n_parts"] == 2
