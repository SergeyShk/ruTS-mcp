import pytest
from ruts import ReadabilityStats
from ruts.constants import GRADE_AGE_LEVELS, POSTGRADUATE_LEVEL, STYLE_NORMS

from ruts_mcp.resources import data_status, readability_scales, style_norms


def test_readability_scales():
    text = readability_scales()
    assert "| 1-3-й класс | 7.4-10.3 | 4.55-4.96 | 0.0-0.019 | 103-169 | 0.9-3.1 |" in text
    assert "### textbook: учебные тексты" in text
    _, last, stage, age = GRADE_AGE_LEVELS[0]
    assert f"| до {last} | {stage} | {age} |" in text
    for first, last, stage, age in GRADE_AGE_LEVELS[1:]:
        assert f"| {first}-{last} | {stage} | {age} |" in text
    assert "округляется арифметически (6,5 - до 7)" in text
    assert f"| больше 17 | {' | '.join(POSTGRADUATE_LEVEL)} |" in text
    for scale in ReadabilityStats.level_scales.values():
        for _, label in scale:
            assert f" | {label} |" in text
    assert "| [90; ∞) | 5-й класс |" in text
    assert "| (-∞; 30) | выпускник университета |" in text
    assert "| [7,2; ∞) | университет и выше |" in text
    assert "| (-∞; 0,2) | 1-й класс |" in text


def test_style_norms():
    """Полосы «больше X» читаются без включения X, как в таблице норм документации ruTS"""
    text = style_norms()
    for name, bands in STYLE_NORMS.items():
        assert f"## {name}: " in text
        for _, label in bands:
            assert f" | {label} |" in text
    assert "| (7; ∞) | выше нормы Advego |" in text
    assert "| (5; 7] | у верхней границы нормы Advego |" in text
    assert "| [5; 15] | норма Advego |" in text
    assert "| [15; 30] | избыточная водность по Text.ru |" in text


def test_data_status(data_dir):
    text = data_status()
    assert f"Каталог данных: {data_dir}" in text
    assert "| lexical, keyness | не скачан |" in text
    assert "| verse, visualize (rhythm) | не скачан |" in text
    assert "syntax" not in text
    assert "Команда ruts-mcp download (при запуске через uvx - " in text


def test_data_status_stress_missing(dicts):
    (dicts / "all_accents.tsv").unlink()
    text = data_status()
    assert "| lexical, keyness | скачан |" in text
    assert "| verse, visualize (rhythm) | не скачан |" in text
    assert "Команда ruts-mcp download (при запуске через uvx - " in text


def test_data_status_downloaded(dicts):
    text = data_status()
    assert "| lexical, keyness | скачан |" in text
    assert "| verse, visualize (rhythm) | скачан |" in text
    assert "ruts-mcp download" not in text


def test_data_status_damaged(damaged_dict, data_dir):
    text = data_status()
    assert "| lexical, keyness | поврежден |" in text
    assert "Команда ruts-mcp download --force (при запуске через uvx - " in text
    assert f"скачивает словари заново в каталог {data_dir}" in text


@pytest.mark.parametrize("resource", [readability_scales, style_norms, data_status])
def test_markdown(resource):
    assert resource().startswith("# ")
    assert resource().endswith("\n")
