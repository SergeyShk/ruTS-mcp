import os
import socket
import subprocess
import sys
import urllib.error
import urllib.request

import anyio
import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

import ruts_mcp
from ruts_mcp.corpus import kwic
from ruts_mcp.prompts import verse_review
from ruts_mcp.resources import data_status
from ruts_mcp.server import INSTRUCTIONS, mcp
from ruts_mcp.tools import analyze_text

TEXT = "Мама мыла раму. Папа читал газету."
SOURCE_ARGUMENT = (
    "абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих "
    "сообщений разговора"
)
TEXT_ARGUMENT = f"Текст на русском языке, {SOURCE_ARGUMENT}"

pytestmark = pytest.mark.anyio


async def test_server_info():
    async with Client(mcp) as client:
        assert client.server_info.name == "ruTS-mcp"
        assert client.server_info.version == ruts_mcp.__version__
        assert client.instructions == INSTRUCTIONS
        # Claude Code обрезает более длинные инструкции
        assert len(INSTRUCTIONS) <= 4096


async def test_tools():
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    assert {name: tool.title for name, tool in tools.items()} == {
        "analyze_text": "Анализ русского текста",
        "kwic": "Конкорданс",
        "collocations": "Коллокации",
        "dispersion": "Дисперсия слов",
        "keyness": "Ключевые слова",
        "compare_texts": "Сравнение корпусов",
        "visualize": "Графики текста",
        "find_texts": "Тексты наборов данных",
    }
    for tool in tools.values():
        # Claude Code обрезает более длинное описание инструмента, загруженного сразу
        assert len(tool.description) <= 4096
        assert tool.annotations.read_only_hint
        assert tool.annotations.idempotent_hint
        assert not tool.annotations.open_world_hint
    assert tools["kwic"].input_schema["required"] == ["keyword"]
    for name in ("analyze_text", "collocations", "dispersion", "keyness", "compare_texts"):
        assert "required" not in tools[name].input_schema
    assert tools["keyness"].input_schema["properties"]["path"]["anyOf"][0]["type"] == "string"
    measure = tools["collocations"].input_schema["properties"]["measure"]
    assert measure["enum"][0] == measure["default"] == "logdice"
    tool = tools["analyze_text"]
    assert tool.description.startswith("Измерить русский текст")
    groups = tool.input_schema["properties"]["groups"]
    assert groups["items"]["enum"] == [
        "basic",
        "readability",
        "diversity",
        "morph",
        "phon",
        "cohesion",
        "style",
        "lexical",
        "verse",
        "syntax",
        "unadapted_readability",
    ]
    assert groups["default"] == ["basic", "readability"]
    preset = tool.input_schema["properties"]["readability_preset"]
    assert preset["enum"] == ["plainrussian", "fiction", "academic"]


async def test_call():
    async with Client(mcp) as client:
        result = await client.call_tool("analyze_text", {"text": TEXT, "distributions": True})
    assert result.structured_content == analyze_text(TEXT, distributions=True)


async def test_dispersion_words_limit():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "dispersion", {"text": TEXT, "words": ["мама"] * 201}, raise_on_error=False
        )
    assert result.is_error
    assert "at most 200 items" in result.content[0].text


async def test_resources():
    async with Client(mcp) as client:
        resources = {str(item.uri): item for item in await client.list_resources()}
        data = await client.read_resource("ruts://data")
    assert {uri: item.title for uri, item in resources.items()} == {
        "ruts://scales/readability": "Шкалы удобочитаемости",
        "ruts://scales/style": "Нормы стиля",
        "ruts://data": "Данные сервера",
        "ruts://datasets": "Наборы данных",
    }
    assert all(item.mime_type == "text/markdown" for item in resources.values())
    assert data[0].text == data_status()
    assert [uri for uri in resources if uri not in INSTRUCTIONS] == []


async def test_prompts():
    async with Client(mcp) as client:
        prompts = {item.name: item for item in await client.list_prompts()}
        result = await client.get_prompt("verse_review", {"text": TEXT})
    assert {name: item.title for name, item in prompts.items()} == {
        "readability_review": "Удобочитаемость текста",
        "officialese_review": "Канцелярит",
        "verse_review": "Разбор стихотворения",
        "seo_review": "SEO-проверка текста",
        "compare_review": "Сравнение двух текстов",
    }
    assert {
        name: [(argument.name, argument.description) for argument in item.arguments]
        for name, item in prompts.items()
    } == {
        "readability_review": [("text", TEXT_ARGUMENT)],
        "officialese_review": [("text", TEXT_ARGUMENT)],
        "verse_review": [("text", TEXT_ARGUMENT)],
        "seo_review": [("text", TEXT_ARGUMENT)],
        "compare_review": [
            ("text_a", f"Первый текст (A), {SOURCE_ARGUMENT}"),
            ("text_b", f"Второй текст (B), {SOURCE_ARGUMENT}"),
        ],
    }
    assert not any(argument.required for item in prompts.values() for argument in item.arguments)
    assert ":param" not in prompts["compare_review"].description
    (message,) = result.messages
    assert message.role == "user"
    assert message.content.text == verse_review(TEXT)


async def test_call_kwic():
    async with Client(mcp) as client:
        result = await client.call_tool("kwic", {"text": TEXT, "keyword": "раму", "window": 1})
    assert result.structured_content == kwic("раму", TEXT, window=1)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"text": ""}, "Текст не задан: передайте текст или путь к файлу"),
        ({}, "Текст не задан: передайте текст или путь к файлу"),
        ({"text": "..."}, "В источнике данных отсутствуют слова"),
        ({"text": TEXT, "groups": []}, "Группы статистик не заданы; группы: basic, "),
        (
            {"text": TEXT, "groups": ["unknown"]},
            "Input should be 'basic', 'readability', 'diversity', 'morph', 'phon', "
            "'cohesion', 'style', 'lexical', 'verse', 'syntax' or 'unadapted_readability'",
        ),
    ],
)
async def test_call_errors(arguments, message):
    async with Client(mcp) as client:
        result = await client.call_tool("analyze_text", arguments, raise_on_error=False)
    assert result.is_error
    assert message in result.content[0].text


def test_lazy_ruts():
    """Сервер запускается и отдает список инструментов, не импортируя ruTS"""
    code = (
        "import asyncio, sys\n"
        "from fastmcp import Client\n"
        "from ruts_mcp.server import mcp\n"
        "async def main():\n"
        "    async with Client(mcp) as client:\n"
        "        await client.list_tools()\n"
        "asyncio.run(main())\n"
        "print(sorted(name for name in ('ruts', 'anyts', 'rusyntax', 'matplotlib') if name in sys.modules))\n"
    )
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert run.stdout.strip() == "[]"


async def test_stdio():
    """Клиент старого протокола, как большинство клиентов, запускает сервер его командой"""
    transport = StdioTransport(sys.executable, ["-m", "ruts_mcp"])
    async with Client(transport, mode="legacy") as client:
        assert client.initialize_result.server_info.name == "ruTS-mcp"
        result = await client.call_tool("analyze_text", {"text": TEXT})
    assert result.structured_content["basic"]["n_words"]["value"] == 6


async def test_http(tmp_path):
    """По HTTP те же инструменты и лимит текста, файлы без RUTS_MCP_FILES_DIR не читаются, чужой Host отклоняется"""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    environ = {k: v for k, v in os.environ.items() if k != "RUTS_MCP_FILES_DIR"}
    command = [sys.executable, "-m", "ruts_mcp", "--transport", "http", "--port", str(port)]
    server = subprocess.Popen(
        command, env=environ | {"RUTS_MCP_MAX_TEXT_LENGTH": "100"}, stderr=subprocess.DEVNULL
    )
    path = tmp_path / "text.txt"
    path.write_text(TEXT, encoding="utf-8")
    client = Client(f"http://127.0.0.1:{port}/mcp")
    try:
        for _ in range(200):
            try:
                async with client:
                    break
            except Exception:
                await anyio.sleep(0.1)
        async with client:
            assert len(await client.list_tools()) == 8
            result = await client.call_tool("analyze_text", {"text": TEXT})
            assert result.structured_content["basic"]["n_words"]["value"] == 6
            long = await client.call_tool(
                "kwic", {"keyword": "а", "text": "а " * 100}, raise_on_error=False
            )
            assert "длиннее лимита сервера" in long.content[0].text
            denied = await client.call_tool(
                "analyze_text", {"path": str(path)}, raise_on_error=False
            )
            assert "сервер работает по HTTP" in denied.content[0].text
        # Страница чужого сайта, которой DNS rebinding отдал адрес 127.0.0.1, получает отказ
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}',
            headers={"Host": "attacker.example", "Origin": "http://attacker.example"},
        )
        with pytest.raises(urllib.error.HTTPError) as info:
            urllib.request.urlopen(request, timeout=10)
        assert info.value.code == 421
    finally:
        server.terminate()
        server.wait(10)
