"""Скилл ruts: метаданные, полнота относительно сервера и имена в тексте скилла"""

import json
import re
from pathlib import Path

import pytest
import yaml
from fastmcp import Client

from ruts_mcp.groups import GROUPS
from ruts_mcp.prompts import compare_review
from ruts_mcp.server import mcp

ROOT = Path(__file__).parents[1]
PLUGIN = ROOT / "plugins" / "ruts"
SKILL = PLUGIN / "skills" / "ruts" / "SKILL.md"
TEXT = SKILL.read_text(encoding="utf-8")
# Плагин, команда Claude Code, поля конфигурации и ответа, переменная
OTHER_NAMES = {
    "ruts",
    "mcp",
    "mcpServers",
    "RUTS_DATA_DIR",
    "null",
    "value",
    "share",
    "interpretation",
    "description",
    "found",
    "p_holm",
    "warnings",
    "query",
    "nausea_words",
}

pytestmark = pytest.mark.anyio


def commands(names: set[str]) -> set[str]:
    """Имена инструментов или промптов в Claude Code: сервер подключен вручную и из плагина"""
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    (server,) = json.loads((PLUGIN / ".mcp.json").read_text("utf-8"))["mcpServers"]
    prefixes = (f"mcp__{server}__", f"mcp__plugin_{plugin['name']}_{server}__")
    return {prefix + name for prefix in prefixes for name in names}


def test_frontmatter():
    empty, header, _ = TEXT.split("---\n", 2)
    meta = yaml.safe_load(header)
    assert not empty
    assert meta["name"] == SKILL.parent.name
    assert 0 < len(meta["description"]) <= 1024


async def test_server_coverage():
    """Скилл называет каждый инструмент, группу, ресурс и промпт сервера"""
    async with Client(mcp) as client:
        names = [tool.name for tool in await client.list_tools()]
        names += [str(resource.uri) for resource in await client.list_resources()]
        names += [prompt.name for prompt in await client.list_prompts()]
    names += list(GROUPS)
    assert [name for name in names if f"`{name}`" not in TEXT] == []


async def test_names():
    """Скилл называет только то, что есть у сервера: инструменты, группы, промпты, параметры и их значения"""
    async with Client(mcp) as client:
        tools = await client.list_tools()
        names = {item.name for item in [*tools, *await client.list_prompts()]}
    parameters = {
        name: schema for tool in tools for name, schema in tool.input_schema["properties"].items()
    }
    values = {
        value
        for schema in parameters.values()
        for value in schema.get("anyOf", [schema])[0].get("enum", [])
    }
    known = names | commands(names) | set(GROUPS) | set(parameters) | values | OTHER_NAMES
    assert set(re.findall(r"`/?(\w+)`", TEXT)) <= known
    pairs = re.findall(r"`(\w+): (\w+)`", TEXT)
    assert pairs
    for name, value in pairs:
        schema = parameters[name].get("anyOf", [parameters[name]])[0]
        if schema["type"] == "integer":
            assert schema.get("minimum", 0) <= int(value) <= schema.get("maximum", int(value))
        else:
            assert value in (["true", "false"] if schema["type"] == "boolean" else schema["enum"])


def test_install_commands():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for command in ("claude mcp add ruts -- uvx ruts-mcp", "uvx ruts-mcp download"):
        assert command in TEXT
        assert command in readme


async def test_compare_step():
    """Отрывок длинного текста и последний шаг сравнения в скилле - те же, что в промпте"""
    (step,) = re.findall(r"^4\. .*`p_holm`.*$", TEXT, re.MULTILINE)
    (passage,) = re.findall(r"Если один текст хотя бы вдвое.*?\.(?= )", TEXT)
    for part in (passage, step):
        assert part.replace("`", "") in compare_review()
