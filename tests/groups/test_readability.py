from ruts import BasicStats, ReadabilityStats
from ruts.constants import READABILITY_STATS_DESC
from ruts.readability_stats import describe_level_norm, level_features

from ruts_mcp.analysis import NO_WORDS_WARNING, Analysis, Options, clean
from ruts_mcp.groups.basic import basic_group
from ruts_mcp.groups.readability import READABILITY_STATS, readability_group

RIDDLE = "Ног нет, а хожу, рта нет, а скажу: когда спать, когда вставать, когда работу начинать"


def test_readability_group():
    stats, _ = readability_group(Analysis(RIDDLE))
    stats = {name: item for name, item in stats.items() if not name.startswith("level_")}
    rs = ReadabilityStats(RIDDLE)
    assert list(stats) == list(READABILITY_STATS)
    assert set(READABILITY_STATS) == set(READABILITY_STATS_DESC)
    assert {name: item["value"] for name, item in stats.items()} == {
        name: clean(value) for name, value in rs.get_stats().items()
    }
    assert stats["smog_index"]["description"] == (
        f"Индекс SMOG: число лет обучения по словам от {rs.smog_complex_syl_factor} слогов "
        "на предложение"
    )
    assert f"от {rs.lix_long_word_letter_factor} букв" in stats["rix"]["description"]
    assert f"скорости {rs.reading_speed} слов" in stats["reading_time"]["description"]
    assert all("{" not in item["description"] for item in stats.values())
    for name, item in stats.items():
        assert item.get("interpretation") == rs.describe(name)
    assert stats["consensus_grade"]["interpretation"] == "1-3-й класс (6-8 лет)"
    # Индекс Флеша 87.17 - 6-й класс, RIX 2.0 - 6-й класс, LIX 28.33 - ниже 30
    assert stats["flesch_reading_ease"]["interpretation"] == "6-й класс"
    assert stats["rix"]["interpretation"] == "6-й класс"
    assert stats["lix"]["interpretation"] == "очень простые тексты, детские книги"
    assert "interpretation" not in stats["matskovsky_index"]
    assert "interpretation" not in stats["tuldava"]
    assert "interpretation" not in stats["reading_time"]


def test_readability_preset():
    stats, _ = readability_group(Analysis(RIDDLE, Options(preset="fiction")))
    fiction = ReadabilityStats(RIDDLE, preset="fiction").flesch_kincaid_grade
    assert stats["flesch_kincaid_grade"]["value"] == clean(fiction)
    assert fiction != ReadabilityStats(RIDDLE).flesch_kincaid_grade


def test_readability_numbers():
    """Числа не входят в слова формул, как у ReadabilityStats ruTS, а группа basic их считает"""
    text = "В 2026 году 5-й класс прочитал 1 250 000 страниц. Это много."
    analysis = Analysis(text)
    stats, _ = readability_group(analysis)
    grade = stats["flesch_kincaid_grade"]["value"]
    assert grade == clean(ReadabilityStats(text).flesch_kincaid_grade)
    assert grade != clean(ReadabilityStats(BasicStats(text)).flesch_kincaid_grade)
    assert basic_group(analysis)[0]["n_words"]["value"] == BasicStats(text).n_words


def test_readability_numbers_only():
    """Числа - не слова для формул: группа пуста, вызов не падает"""
    expected = ({}, [NO_WORDS_WARNING.format(group="readability")])
    assert readability_group(Analysis("123 456 7.89 2024")) == expected


def test_readability_warnings(chekhov):
    _, warnings = readability_group(Analysis(RIDDLE))
    short, sentences = warnings
    assert short.startswith("Слов в тексте: 15, меньше 100. Нормы ступеней сняты с текстов")
    assert sentences.startswith("Предложений в тексте: 1, меньше 30. Формулы удобочитаемости")
    assert "включая сводный класс" in sentences
    assert readability_group(Analysis(chekhov))[1] == []


def test_level_norms(chekhov):
    """Признаки ruTS читаются по нормам ступени сводного класса художественных текстов,
    а сам сводный класс без класса читателя с ними не сравнивается"""
    stats, _ = readability_group(Analysis(chekhov))
    grade = stats["consensus_grade"]["value"]
    features = level_features(chekhov)
    del features["consensus_grade"]
    assert [name for name in stats if name.startswith("level_")] == [
        f"level_{name}" for name in features
    ]
    for name, value in features.items():
        item = stats[f"level_{name}"]
        assert item["value"] == clean(value)
        assert item["interpretation"] == describe_level_norm(name, value, grade)
    assert stats["level_words_per_sent"] == {
        "value": 5.854,
        "interpretation": "ниже нормы ступени",
        "description": "Слов в предложении по нормам ступени сводного класса текста "
        "(4-6-й класс (9-11 лет), художественные тексты): квартили - 10.1-14.6",
    }


def test_level_norms_reader(chekhov):
    """Класс читателя и жанр выбирают ступень и нормы; у ступени без норм прочтения нет"""
    options = Options(reader_grade=5, norms_genre="textbook")
    stats, warnings = readability_group(Analysis(chekhov, options))
    assert (
        "ступени класса читателя (4-6-й класс (9-11 лет), учебные тексты)"
        in (stats["level_mtld"]["description"])
    )
    assert stats["level_consensus_grade"]["value"] == stats["consensus_grade"]["value"]
    assert stats["level_consensus_grade"]["interpretation"] == describe_level_norm(
        "consensus_grade", stats["consensus_grade"]["value"], 5, genre="textbook"
    )
    assert warnings == []
    stats, warnings = readability_group(Analysis(chekhov, Options(reader_grade=8)))
    assert not any(name.startswith("level_") for name in stats)
    assert warnings == [
        "Норм ступени 7-9-й класс (12-14 лет) для жанра fiction (художественные тексты) в ruTS "
        "нет: признаки level_* не посчитаны"
    ]
    stats, warnings = readability_group(Analysis(chekhov, Options(reader_grade=11)))
    assert "level_mtld" in stats
    officialese = (
        "В целях повышения качества осуществляется проведение мероприятий по модернизации."
    )
    stats, warnings = readability_group(Analysis(officialese))
    assert stats["consensus_grade"]["value"] > 12
    assert not any(name.startswith("level_") for name in stats)
    assert not any("Норм ступени" in warning for warning in warnings)


def test_level_norms_undefined_mtld():
    """MTLD бесконечна у текста без повторов: значения нет, и прочтения по норме тоже"""
    stats, _ = readability_group(Analysis("Мама мыла раму. Папа читал газету."))
    assert stats["level_mtld"]["value"] is None
    assert "interpretation" not in stats["level_mtld"]


def test_level_norms_textbook_without_grade(chekhov):
    """Учебные нормы по сводному классу: предупреждение задать класс читателя"""
    _, warnings = readability_group(Analysis(chekhov, Options(norms_genre="textbook")))
    assert warnings[-1].startswith("Учебные тексты сводный класс завышает")
    _, warnings = readability_group(
        Analysis(chekhov, Options(norms_genre="textbook", reader_grade=4))
    )
    assert not any("завышает" in warning for warning in warnings)
