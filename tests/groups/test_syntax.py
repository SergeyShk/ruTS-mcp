import re

import pytest
from ruts import SyntaxStats
from ruts.constants import SYNTAX_STATS_DESC
from ruts.exceptions import SourceError

from ruts_mcp.analysis import Analysis, clean
from ruts_mcp.groups.syntax import SYNTAX_NOTES, SYNTAX_REASONS, syntax_group


def test_syntax_group(chekhov):
    stats, warnings = syntax_group(Analysis(chekhov))
    assert set(SYNTAX_NOTES) | set(SYNTAX_REASONS) <= set(SYNTAX_STATS_DESC)
    assert {name: item["value"] for name, item in stats.items()} == {
        name: clean(value) for name, value in SyntaxStats(chekhov).get_stats().items()
    }
    for name, item in stats.items():
        assert item["description"].startswith(SYNTAX_STATS_DESC[name])
    assert stats["tree_depth"]["description"].endswith("от вершины предложения до слова")
    assert stats["infinitive_clauses_per_sent"]["description"].endswith(
        "входит в клаузы, но не в придаточные"
    )
    description = stats["complex_nominals_per_clause"]["description"]
    assert "клаузы - без однородных сказуемых с общим подлежащим" in description
    assert warnings == []


def test_syntax_no_words(monkeypatch):
    """Текст без букв и цифр не разбирается: слов в нем нет"""
    monkeypatch.setattr("ruts.SyntaxStats", lambda source: pytest.fail("разбор"))
    with pytest.raises(SourceError, match=r"^В источнике данных отсутствуют слова$"):
        syntax_group(Analysis("..." * 1000))


def test_syntax_undefined():
    """Неопределенные статистики сгруппированы по причине"""
    _, warnings = syntax_group(Analysis("Мама мыла раму."))
    assert warnings == [
        f"Не определены на этом тексте: {name} - {SYNTAX_REASONS[name]}"
        for name in (
            "mean_coordination_chain_len",
            "mean_participle_clause_len",
            "mean_converb_clause_len",
            "p_agentless_passive",
        )
    ] + [
        "Не определены на этом тексте: pos_edit_distance, syntax_similarity - схожесть "
        "считается по парам соседних предложений, а в тексте одно предложение"
    ]
    _, warnings = syntax_group(Analysis("Дождь."))
    assert warnings[0] == (
        "Не определены на этом тексте: mean_dependency_distance, std_dependency_distance, "
        "max_dependency_distance, p_adjacent_dependencies - в предложениях текста нет связей "
        "между словами"
    )


def test_syntax_no_verbs():
    """Связка - вспомогательный глагол, а доли считаются от глаголов"""
    _, warnings = syntax_group(Analysis("Она была врачом."))
    base = "кроме вспомогательных и связок"
    assert (
        f"Не определены на этом тексте: verb_valency - в тексте нет финитных глаголов, {base}"
        in warnings
    )
    assert (
        "Не определены на этом тексте: p_passive, noun_verb_ratio - в тексте нет глаголов, "
        f"{base}" in warnings
    )


def test_syntax_new_metric(monkeypatch):
    """Статистика новой версии ruTS без пояснения сервера отдается с описанием ruTS"""
    monkeypatch.setitem(SYNTAX_STATS_DESC, "n_ellipses", "Эллипсисов на предложение")
    monkeypatch.setattr(SyntaxStats, "n_ellipses", 0.5, raising=False)
    stats, _ = syntax_group(Analysis("Мама мыла раму."))
    assert stats["n_ellipses"] == {"value": 0.5, "description": "Эллипсисов на предложение"}


def test_syntax_no_punctuation(chekhov):
    """Без знаков препинания весь текст - одно предложение, и статистики по длине предложения растут с ним"""
    assert syntax_group(Analysis(chekhov))[1] == []
    joined = " ".join(re.findall(r"\w+", chekhov))
    stats, warnings = syntax_group(Analysis(joined))
    assert warnings[0].startswith("В предложении в среднем больше 100 слов")
    names = {"mean_dependency_distance", "tree_depth", "mean_t_unit_len"}
    names |= {"words_before_root", "p_complex_sents", "syntax_similarity"}
    names |= {name for name in stats if name.endswith("_per_sent")}
    assert names < set(warnings[0].names) < set(stats)
    assert not {"p_passive", "noun_verb_ratio", "max_genitive_chain_len"} & set(warnings[0].names)
