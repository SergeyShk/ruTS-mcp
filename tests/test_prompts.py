from pathlib import Path

import pytest

from ruts_mcp.compare import MIN_WINDOW
from ruts_mcp.prompts import (
    COMPARE_FROM_CONVERSATION,
    COMPARE_ONE_FROM_CONVERSATION,
    COMPARE_PATHS,
    COMPARE_SOURCE,
    FROM_CONVERSATION,
    LIKE_FILE,
    QUOTES,
    READ_WARNINGS,
    SOURCE,
    TRUNCATED,
    compare_review,
    officialese_review,
    readability_review,
    seo_review,
    verse_review,
)

TEXT = "Мама мыла раму."
# В Windows путь без диска не абсолютный
FILE = str(Path(__file__).with_name("письмо.txt"))


@pytest.mark.parametrize(
    ("prompt", "calls"),
    [
        (readability_review, ["analyze_text с группами basic, readability и syntax"]),
        (officialese_review, ["analyze_text с группами style и syntax", "kwic"]),
        (verse_review, ["analyze_text с группами verse и phon"]),
        (seo_review, ["analyze_text с группой style", "keyness без reference"]),
    ],
)
def test_text_prompts(prompt, calls):
    message = prompt(TEXT)
    assert message.endswith(f"Текст:\n\n{TEXT}")
    assert READ_WARNINGS in message
    for call in calls:
        assert call in message


def test_compare_review():
    message = compare_review("Текст первый.", "Текст второй.")
    assert "compare_texts с a = [текст A] и b = [текст B]: размер окна подбирается" in message
    assert "keyness с текстом A и reference = текст B" in message
    assert "окон меньше двух (в тексте меньше 200 слов)" in message
    assert message.endswith("Текст A:\n\nТекст первый.\n\nТекст B:\n\nТекст второй.")


@pytest.mark.parametrize(
    "prompt", [readability_review, officialese_review, verse_review, seo_review]
)
def test_text_from_conversation(prompt):
    """Без текста промпт берет его из разговора: Claude Code делит аргументы по пробелам"""
    assert prompt().endswith(FROM_CONVERSATION)
    assert prompt("  ") == prompt()
    assert "Текст:" not in prompt()


@pytest.mark.parametrize(
    "prompt", [readability_review, officialese_review, verse_review, seo_review]
)
def test_truncated_argument(prompt):
    """Claude Code делит аргументы по пробелам: из текста в кавычках приходит первое слово"""
    message = prompt(' "Мой ')
    assert message.endswith(
        TRUNCATED.format(arguments='"Мой', from_conversation=FROM_CONVERSATION)
    )
    assert "Текст:" not in message


@pytest.mark.parametrize(
    ("arguments", "truncated"),
    [((), None), (('"текст', 'A"'), '"текст, A"')],
    ids=["empty", "truncated"],
)
def test_compare_from_conversation(arguments, truncated):
    """Без полных текстов сравнение берет оба текста из разговора; обрезанным считается слово"""
    message = compare_review(*arguments)
    if truncated is None:
        assert message.endswith(COMPARE_FROM_CONVERSATION)
    else:
        assert message.endswith(
            TRUNCATED.format(arguments=truncated, from_conversation=COMPARE_FROM_CONVERSATION)
        )
    assert "Текст A:" not in message


@pytest.mark.parametrize(
    ("arguments", "given", "missing", "truncated"),
    [
        (("Текст первый.",), "A", "B", None),
        (("", "Текст второй."), "B", "A", None),
        (('"текст', "Текст второй."), "B", "A", '"текст'),
    ],
    ids=["a", "b", "truncated-a"],
)
def test_compare_one_text(arguments, given, missing, truncated):
    """Полный аргумент - текст сравнения, а из разговора берется только недостающий"""
    message = compare_review(*arguments)
    instruction = COMPARE_ONE_FROM_CONVERSATION.format(label=missing)
    if truncated is not None:
        instruction = TRUNCATED.format(arguments=truncated, from_conversation=instruction)
    text = next(argument for argument in arguments if len(argument.split()) > 1)
    assert message.endswith(f"{instruction}\n\nТекст {given}:\n\n{text}")
    assert f"Текст {missing}:" not in message


@pytest.mark.parametrize(
    "path",
    [
        FILE,
        "~/Мои эссе/письмо.txt",
        "file:///data/a.txt",
        "ruts://datasets/poetry_corpus?author=Александр Пушкин",
    ],
)
@pytest.mark.parametrize(
    "prompt", [readability_review, officialese_review, verse_review, seo_review]
)
def test_source(prompt, path):
    """Путь или ссылку на набор модель передает инструментам в path"""
    assert prompt(f" {path}\n").endswith(f"\n\n{SOURCE.format(source=path)} {QUOTES}")


def test_compare_sources():
    """В сравнении путь идет в параметры путей своего корпуса, другой текст - как передан"""
    message = compare_review(FILE, "Текст второй.")
    first = COMPARE_SOURCE.format(label="A", source=FILE, paths=COMPARE_PATHS["A"])
    assert message.endswith(f"\n\n{QUOTES}\n\n{first}\n\nТекст B:\n\nТекст второй.")
    link = "ruts://datasets/poetry_corpus/1"
    second = COMPARE_SOURCE.format(label="B", source=link, paths=COMPARE_PATHS["B"])
    assert compare_review(FILE, link).endswith(f"\n\n{QUOTES}\n\n{first}\n\n{second}")
    assert QUOTES not in compare_review("Текст первый.", "Текст второй.")


@pytest.mark.parametrize("text", ["~ Глава первая ~", "~/письмо.txt\nВторая строка"])
def test_text_not_source(text):
    """Строка с тильдой в начале, которая не путь, и текст из нескольких строк - тексты"""
    assert readability_review(text).endswith(f"Текст:\n\n{text}")


@pytest.mark.parametrize("quote", ["'", '"'])
def test_quoted_source(quote):
    """Кавычки вокруг пути - не его часть"""
    message = verse_review(f"{quote}~/письмо.txt{quote}")
    assert f"\n\n{SOURCE.format(source='~/письмо.txt')} " in message
    message = compare_review(f"{quote}~/письмо.txt{quote}", "Текст второй.")
    assert (
        COMPARE_SOURCE.format(label="A", source="~/письмо.txt", paths=COMPARE_PATHS["A"])
        in message
    )


@pytest.mark.parametrize(
    "argument",
    [
        "письмо.txt",
        "./письмо",
        "@письма/письмо",
        "письма\\письмо.md",
        "https://example.org/a",
        "ru.wikipedia.org/wiki/Кошка",
    ],
)
def test_like_file(argument):
    """Имя файла - не обрезанный клиентом текст: модель ищет его путь"""
    note = LIKE_FILE.format(argument=argument)
    assert readability_review(argument).endswith(f"{note} {QUOTES}")
    message = compare_review(argument, "Текст второй.")
    assert message.endswith(f"\n\nТекст A. {note}\n\n{QUOTES}\n\nТекст B:\n\nТекст второй.")


@pytest.mark.parametrize("argument", ["Уважаемый/ая", "г-н/г-жа", "и/или", "т.е.", "@иван"])
def test_not_file(argument):
    """Первое слово обрезанного письма - не имя файла"""
    assert "пришел неполным" in readability_review(argument)


def test_compare_like_file():
    """Имя файла у одного текста не отменяет места другого: он в разговоре"""
    note = LIKE_FILE.format(argument="письмо.txt")
    for texts, label, other in ((("письмо.txt", ""), "A", "B"), (("", "письмо.txt"), "B", "A")):
        conversation = COMPARE_ONE_FROM_CONVERSATION.format(label=other)
        end = f"Текст {label}. {note}\n\n{conversation}\n\n{QUOTES}"
        assert compare_review(*texts).endswith(end)
    message = compare_review("письмо.txt", "Мой")
    assert f"Текст A. {note}\n\nАргумент промпта пришел неполным (Мой)" in message
    both = compare_review("a.txt", "b.txt")
    assert "Текст A. " in both and "Текст B. " in both and "разговора" not in both


def test_compare_smaller_window():
    """Без значимых различий compare_texts вызывается еще раз с наименьшим окном"""
    assert f"вызови compare_texts еще раз с window = {MIN_WINDOW}" in compare_review()
