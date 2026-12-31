from ruts import BasicStats, ReadabilityStats
from ruts.constants import LEVEL_NORMS_DESC, READABILITY_STATS_DESC
from ruts.readability_stats import LEVEL_NORMS, describe_level_norm, level_features

from ruts_mcp.analysis import NO_WORDS_WARNING, Analysis, Options, clean
from ruts_mcp.groups.basic import basic_group
from ruts_mcp.groups.readability import NORMS_GENRES, READABILITY_STATS, readability_group

RIDDLE = "Ног нет, а хожу, рта нет, а скажу: когда спать, когда вставать, когда работу начинать"


def norms(stats):
    return {name: item for name, item in stats.items() if name.startswith("level_")}


def test_readability_group():
    stats, _ = readability_group(Analysis(RIDDLE))
    stats = {name: item for name, item in stats.items() if name not in norms(stats)}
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
    options = Options(reader_grade=5, norms_genre="fiction")
    short, sentences = readability_group(Analysis(RIDDLE, options))[1]
    assert short.startswith("Слов в тексте: 15, меньше 100. Нормы ступеней сняты с текстов")
    assert sentences.startswith("Предложений в тексте: 1, меньше 30. Формулы удобочитаемости")
    assert "включая сводный класс" in sentences
    assert "reading_time" not in sentences.names
    assert readability_group(Analysis(chekhov, options))[1] == []


def test_readability_no_punctuation():
    """У текста без точек нет предложений, которые можно мерить"""
    options = Options(reader_grade=5, norms_genre="fiction")
    _, warnings = readability_group(Analysis("кот пес " * 101, options))
    assert warnings[0].startswith("В предложении в среднем больше 100 слов")
    assert {"consensus_grade", "level_words_per_sent"} <= set(warnings[0].names)


def test_level_norms(chekhov):
    """С классом читателя признаки ruTS читаются по нормам его ступени, а не ступени сводного класса"""
    options = Options(reader_grade=10, norms_genre="fiction")
    stats, warnings = readability_group(Analysis(chekhov, options))
    levels = norms(stats)
    assert list(levels) == [f"level_{name}" for name in LEVEL_NORMS_DESC]
    for name, value in level_features(chekhov).items():
        item = levels[f"level_{name}"]
        assert item["value"] == clean(value)
        assert item["interpretation"] == describe_level_norm(name, value, 10)
    assert levels["level_words_per_sent"] == {
        "value": 5.854,
        "interpretation": "ниже нормы ступени",
        "stage": "10-11-й класс (15-16 лет)",
        "genre": "fiction",
        "norm": [15.0, 18.4],
        "description": "Слов в предложении против norm - квартилей текстов школьной ступени "
        "stage жанра genre; числа словами не считаются",
    }
    assert warnings == []


def test_level_norms_consensus_grade(chekhov):
    """Без класса читателя ступень - сводного класса, а его самого с ней не сравнивают"""
    stats, warnings = readability_group(Analysis(chekhov, Options(norms_genre="textbook")))
    levels = norms(stats)
    assert list(levels) == [
        f"level_{name}" for name in LEVEL_NORMS_DESC if name != "consensus_grade"
    ]
    assert {item["stage"] for item in levels.values()} == {"4-6-й класс (9-11 лет)"}
    assert {item["genre"] for item in levels.values()} == {"textbook"}
    (warning,) = warnings
    assert warning.startswith("Ступень норм взята по сводному классу")
    assert set(levels) < set(warning.names)


def test_level_norms_no_genre(chekhov):
    """Без жанра нормы - художественных текстов, и ответ об этом говорит"""
    stats, warnings = readability_group(Analysis(chekhov, Options(reader_grade=5)))
    assert {item["genre"] for item in norms(stats).values()} == {"fiction"}
    assert warnings == [
        "norms_genre не задан, и нормы взяты для жанра fiction (художественные тексты): для "
        "учебного текста задайте textbook"
    ]


def test_level_norms_missing(chekhov):
    """Норм художественных текстов 7-9-го класса в ruTS нет, а выше школы - никаких"""
    options = Options(reader_grade=8, norms_genre="fiction")
    stats, warnings = readability_group(Analysis(chekhov, options))
    assert norms(stats) == {}
    assert warnings == [
        "Норм ступени 7-9-й класс (12-14 лет) для жанра fiction (художественные тексты) в ruTS "
        "нет: признаки level_* не посчитаны"
    ]
    officialese = (
        "В целях повышения качества осуществляется проведение мероприятий по модернизации."
    )
    stats, (missing, stage, *others) = readability_group(Analysis(officialese))
    assert stats["consensus_grade"]["value"] > 12
    assert norms(stats) == {}
    assert missing.startswith("Норм ступени аспирантура (старше 22 лет) для жанра fiction ")
    assert stage.startswith("Ступень норм взята по сводному классу")
    assert not any("norms_genre не задан" in item for item in others)
    _, (missing,) = readability_group(Analysis(chekhov, Options(reader_grade=8)))
    assert missing.endswith(
        "признаки level_* не посчитаны; norms_genre не задан, а для учебных текстов (textbook) "
        "нормы этой ступени есть"
    )


def test_level_norms_undefined_mtld():
    """MTLD бесконечна у текста без повторов: значения нет, и прочтения по норме тоже"""
    stats, warnings = readability_group(Analysis("Мама мыла раму. Папа читал газету."))
    assert (
        "Не определены на этом тексте: level_mtld - каждое слово текста встречается один раз"
        in warnings
    )
    assert stats["level_mtld"]["value"] is None
    assert "interpretation" not in stats["level_mtld"]


def test_norms_genres():
    assert set(NORMS_GENRES) == set(LEVEL_NORMS)
