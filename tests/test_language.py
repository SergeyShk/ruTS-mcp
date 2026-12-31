import pytest

from ruts_mcp.language import NO_LETTERS, language_warnings, markup_warnings

TEXT = "Не имей сто рублей, а имей сто друзей. Мама мыла раму — и т. д.!"


UKRAINIAN = "Він прийшов додому пізно ввечері, і мати вже спала. Київ засинав."


@pytest.mark.parametrize(
    ("text", "start"),
    [
        ("Hello world", "Букв русского алфавита - только 0%: "),
        ("ab" * 501 + "аб" * 499, "Букв русского алфавита - только 49%: "),
        ("аб abc", "Букв русского алфавита - только 40%: "),
        ("а" * 29 + " " + "a" * 71, "Букв русского алфавита - только 29%: "),
        (UKRAINIAN, "Букв кириллицы не из русского алфавита - 9% (і, ї): "),
        ("Србија и Југославија", "Букв кириллицы не из русского алфавита - 16% (ј): "),
    ],
    ids=["latin", "floor", "mixed", "exact", "ukrainian", "serbian"],
)
def test_language_warnings(text, start):
    (warning,) = language_warnings(text)
    assert warning.startswith(start)


@pytest.mark.parametrize(
    "text",
    [
        TEXT,
        "абв abc",
        "Это API для LLM-агента, а не SDK",
        "Он вернулся из Киева поздно вечером и вспоминал Київ.",
        "Мѐд и мѝр, чтó и где\u0301.",
    ],
    ids=["russian", "half", "terms", "name", "stress-marks"],
)
def test_no_language_warnings(text):
    assert language_warnings(text) == []


def test_no_letters():
    assert language_warnings("123 456 7.89 2024") == [NO_LETTERS]


def test_both_language_warnings():
    assert len(language_warnings("Він hello world")) == 2


@pytest.mark.parametrize(
    "markup",
    [
        "```python\nfor word in words:\n    print(word)\n```",
        "<div class='note'><b>Note</b></div>",
        "https://example.org/a/long/address/of/a/page",
        "| Имя | Число |\n| --- | ----- |\n| кот | 1 |",
    ],
    ids=["code", "html", "link", "table"],
)
def test_markup(markup):
    """О разметке больше 5 % символов есть предупреждение, о ссылке в длинном тексте - нет"""
    text = "Мама мыла раму, а папа читал газету. "
    (warning,) = markup_warnings(f"{text}\n{markup}\n{text}")
    assert warning.startswith("Код, теги HTML, ссылки и строки таблиц занимают ")
    assert markup_warnings(f"{text * 40}\n{markup}\n{text * 40}") == []
    assert markup_warnings(text + "2 < 3 | 5 > 4 | а") == []
