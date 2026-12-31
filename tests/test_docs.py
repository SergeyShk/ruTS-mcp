"""Страницы документации: английские пары русских, сигнатуры и параметры по схемам, примеры"""

import asyncio
import json
import re
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
from fastmcp import Client

from ruts_mcp.datasets import DATASETS, find_texts
from ruts_mcp.groups import GROUPS
from ruts_mcp.server import mcp
from ruts_mcp.tools import analyze_text

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
PAGES = sorted(path for path in DOCS.rglob("*.md") if not path.name.endswith(".en.md"))
ALL_PAGES = sorted(DOCS.rglob("*.md"))
# Блок сигнатуры: ``` {.python .signature} с одним вызовом в одной строке
SIGNATURE = re.compile(r"^``` \{\.python \.signature\}\n(\w+)\((.*)\)\n```$", re.MULTILINE)
# Пример: вкладка вызова с JSON tools/call и вкладка результата с JSON ответа
EXAMPLE = re.compile(
    r'^=== "(?:Вызов|Call)"\n\n    ``` json\n(.*?)\n    ```\n\n'
    r'=== "(?:Результат|Result)"\n\n    ``` json\n(.*?)\n    ```$',
    re.MULTILINE | re.DOTALL,
)
TAB = re.compile(r'^=== "(?:Вызов|Call)"$', re.MULTILINE)
FIELD = re.compile(r"`(\w+)`")
PARAMETER = re.compile(r"^\| `(\w+)` \| `([\w\[\]]+)` \| (`[^|]+`|-) \| (.+) \|$", re.MULTILINE)
# Страница навигации mkdocs.yml и заголовок из nav_translations
NAV_PAGE = re.compile(r"^ +- (.+?): ([\w/]+\.md)$", re.MULTILINE)
NAV_SECTION = re.compile(r"^ +- ([^:\n]+):$", re.MULTILINE)
NAV_TRANSLATION = re.compile(r"^ {12}(.+?): .+$", re.MULTILINE)


def anchors(text: str) -> set[str]:
    return set(re.findall(r"\{ #([\w-]+) \}", text))


def links(text: str) -> set[str]:
    """Ссылки на страницы сайта: README на GitHub у каждого языка свой"""
    return set(re.findall(r"\]\((?!https?:)([^)#\s]+\.md)", text))


def page_id(page: Path) -> str:
    return page.relative_to(DOCS).as_posix()


@pytest.fixture(scope="module")
def schemas() -> dict[str, dict[str, Any]]:
    """Схемы параметров инструментов сервера"""

    async def listing() -> dict[str, dict[str, Any]]:
        async with Client(mcp) as client:
            return {tool.name: tool.input_schema for tool in await client.list_tools()}

    return asyncio.run(listing())


def value_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Схема параметра без null"""
    (option,) = [item for item in schema.get("anyOf", [schema]) if item.get("type") != "null"]
    return dict(option)


def type_label(schema: dict[str, Any]) -> str:
    """Тип параметра так, как его пишет таблица, у массива - с типом элементов"""
    option = value_schema(schema)
    if option["type"] == "array":
        return f"array[{option['items']['type']}]"
    return str(option["type"])


def default_text(schema: dict[str, Any]) -> str | None:
    """Значение по умолчанию в JSON; None - параметр обязателен"""
    return json.dumps(schema["default"], ensure_ascii=False) if "default" in schema else None


@pytest.mark.parametrize("page", PAGES, ids=list(map(page_id, PAGES)))
def test_english_page(page):
    english = page.with_name(page.name[:-3] + ".en.md")
    assert english.is_file(), f"нет английской версии {english.relative_to(DOCS)}"
    russian_text = page.read_text(encoding="utf-8")
    english_text = english.read_text(encoding="utf-8")
    assert anchors(english_text) == anchors(russian_text)
    assert links(english_text) == links(russian_text)
    assert russian_text.count("\n## ") == english_text.count("\n## ")
    assert SIGNATURE.findall(english_text) == SIGNATURE.findall(russian_text)
    assert EXAMPLE.findall(english_text) == EXAMPLE.findall(russian_text)


def test_no_orphan_english_pages():
    english = {path.relative_to(DOCS) for path in DOCS.rglob("*.en.md")}
    assert english == {page.relative_to(DOCS).with_suffix(".en.md") for page in PAGES}


def test_navigation():
    """Навигация называет каждую русскую страницу один раз, у каждого заголовка есть перевод"""
    config = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    nav = config.split("\nnav:\n")[1].split("\n\n")[0]
    pages = [path for _, path in NAV_PAGE.findall(nav)]
    assert sorted(pages) == sorted(map(page_id, PAGES))
    titles = {title for title, _ in NAV_PAGE.findall(nav)} | set(NAV_SECTION.findall(nav))
    translations = config.split("nav_translations:\n")[1].split("\n\n")[0]
    assert set(NAV_TRANSLATION.findall(translations)) == titles


@pytest.mark.parametrize("page", ALL_PAGES, ids=list(map(page_id, ALL_PAGES)))
def test_signatures_and_parameters(page, schemas):
    """Сигнатура и таблица параметров страницы инструмента совпадают с его схемой"""
    text = page.read_text(encoding="utf-8")
    for name, written in SIGNATURE.findall(text):
        assert name in schemas, f"{name}: нет такого инструмента"
        properties = schemas[name]["properties"]
        expected = ", ".join(
            param if default_text(schema) is None else f"{param}={default_text(schema)}"
            for param, schema in properties.items()
        )
        assert written == expected
        section = next(
            part for part in text.split("\n## ") if part.startswith(("Параметры", "Parameters"))
        )
        rows = {param: (kind, default) for param, kind, default, _ in PARAMETER.findall(section)}
        assert rows == {
            param: (
                type_label(schema),
                f"`{default_text(schema)}`" if "default" in schema else "-",
            )
            for param, schema in properties.items()
        }
        for param, *_, description in PARAMETER.findall(section):
            option = value_schema(properties[param])
            # Разделители тысяч обоих языков
            description = re.sub(r"(\d)[ ,](\d{3})\b", r"\1\2", description)
            limits = {str(option[key]) for key in ("maximum", "maxItems") if key in option}
            assert limits <= set(re.findall(r"\d+", description)), param
            if bounds := re.search(r"(?:от|from) (\d+) (?:до|to) (\d+)", description):
                low, high = map(int, bounds.groups())
                assert (low, high) == (option["minimum"], option["maximum"]), param
            values = option.get("enum", option.get("items", {}).get("enum", []))
            named = set(re.findall(r"`([\w-]+)`", description))
            if param == "groups":
                named = set(re.findall(r"^\| \[`(\w+)`\]", text, re.MULTILINE))
            assert set(values) <= named, param


def test_tool_pages(schemas):
    """У каждого инструмента своя страница с сигнатурой"""
    names = {name for page in ALL_PAGES for name, _ in SIGNATURE.findall(page.read_text("utf-8"))}
    assert names == set(schemas)


@pytest.mark.parametrize("page", ALL_PAGES, ids=list(map(page_id, ALL_PAGES)))
def test_examples(page):
    """Результат примера - ответ сервера на вызов из примера, таблицы результата - его поля"""
    text = page.read_text(encoding="utf-8")
    examples = EXAMPLE.findall(text)
    assert len(examples) == len(TAB.findall(text)), "вкладка примера не разобрана"

    async def responses() -> list[Any]:
        async with Client(mcp) as client:
            return [
                (await client.call_tool(**json.loads(dedent(call)))).structured_content
                for call, _ in examples
            ]

    if not examples:
        return
    expected = [json.loads(dedent(result)) for _, result in examples]
    assert asyncio.run(responses()) == expected
    section = result_section(text)
    if section is not None and not page.name.startswith("analyze_text"):
        check_result_tables(section, expected[0])


@pytest.mark.parametrize("name", ["analyze_text.md", "analyze_text.en.md"])
def test_statistic_fields(chekhov, name):
    """Таблица полей статистики называет поля, которые дают группы, и только их"""
    response = analyze_text(chekhov, groups=tuple(GROUPS))
    fields = {key for group in GROUPS for stat in response[group].values() for key in stat}
    table = result_section((DOCS / "tools" / name).read_text(encoding="utf-8")).split("\n\n")[2]
    assert set(re.findall(r"^\| `(\w+)`", table, re.MULTILINE)) == fields


@pytest.mark.parametrize("name", ["find_texts.md", "find_texts.en.md"])
def test_find_texts_result(all_datasets, name):
    """Таблицы результата find_texts называют поля ответа и записей каждого набора"""
    section = result_section((DOCS / "tools" / name).read_text(encoding="utf-8"))
    fields, records = [block for block in section.split("\n\n") if block.startswith("| ")]
    response = find_texts("texts_by_grade")
    assert set(re.findall(r"^\| `(\w+)`", fields, re.MULTILINE)) == set(response)
    described = dict(re.findall(r"^\| `(\w+)` \| (.+) \|$", records, re.MULTILINE))
    assert set(described) == set(DATASETS)
    for dataset in DATASETS:
        record = find_texts(dataset)["texts"][0]
        names = set(FIELD.findall(described[dataset])) - {"null"}
        assert names == set(record) - {"path", "n_chars"}


def result_section(text: str) -> str | None:
    """Раздел страницы об ответе инструмента"""
    parts = text.split("\n## ")
    return next((part for part in parts if part.startswith(("Результат", "Result"))), None)


def check_result_tables(section: str, response: dict[str, Any]) -> None:
    """
    Таблицы раздела результата описывают поля ответа примера

    Описание:
        Первая таблица - поля ответа, остальные - поля элементов списков ответа; каждое
        поле элемента названо в разделе
    """
    tables = [
        [row.split(" | ")[0] for row in block.splitlines()[2:]]
        for block in section.split("\n\n")
        if block.startswith("| ")
    ]
    names = [set(FIELD.findall(" ".join(cells))) for cells in tables]
    assert names[0] == set(response)
    elements = [
        item
        for value in response.values()
        if isinstance(value, list)
        for item in value[:1]
        if isinstance(item, dict)
    ]
    keys = {key for item in elements for key in item}
    for extra in names[1:]:
        assert extra <= keys
    assert all(f"`{key}`" in section for key in keys)
