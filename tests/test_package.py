import importlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

import ruts_mcp
from ruts_mcp.settings import Settings

ROOT = Path(__file__).parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.dev\d+)?", ruts_mcp.__version__)
    assert ruts_mcp.__version__ != "0.0.0"


def test_metadata():
    assert "русского текста" in ruts_mcp.__description__
    assert "__version__" in ruts_mcp.__all__
    assert ruts_mcp.__all__ == sorted(ruts_mcp.__all__)


def test_version_fallback(monkeypatch):
    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    try:
        assert importlib.reload(ruts_mcp).__version__ == "0.0.0"
    finally:
        monkeypatch.undo()
        importlib.reload(ruts_mcp)
    assert ruts_mcp.__version__ != "0.0.0"


def test_entry_point():
    (point,) = importlib.metadata.entry_points(group="console_scripts", name="ruts-mcp")
    assert point.value == "ruts_mcp.cli:main"


def test_package_data():
    assert (Path(ruts_mcp.__file__).parent / "py.typed").is_file()


@pytest.mark.skipif(shutil.which("uv") is None, reason="колесо собирает uv")
def test_wheel_contents(tmp_path):
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(ROOT)],
        capture_output=True,
        check=True,
    )
    (wheel,) = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert "ruts_mcp/py.typed" in names
    assert all(name.startswith(("ruts_mcp/", "ruts_mcp-")) for name in names)


def test_dockerfile():
    """Образ собирает uv файла блокировки из файлов контекста, словари ищутся там, куда скачаны"""
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    hooks = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    (version,) = re.findall(r"uv-pre-commit\n\s+rev: (\S+)", hooks)
    assert f"uv=={version}\n" in dockerfile
    context = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    copied = " ".join(re.findall(r"^COPY (?!--from)(.+) \S+$", dockerfile, re.MULTILINE)).split()
    assert sorted(f"!{name}" for name in copied) == sorted(
        line for line in context if line.startswith("!")
    )
    assert all((ROOT / name).exists() for name in copied)
    assert re.findall(r"RUTS_DATA_DIR=(\S+)", dockerfile) == ["/opt/ruts-mcp/data"] * 2
    assert "COPY --from=build /opt/ruts-mcp/data /opt/ruts-mcp/data\n" in dockerfile


def test_image():
    """Образ подписан именем сервера в реестре MCP и слушает порт, который публикует server.json"""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert f'io.modelcontextprotocol.server.name="{server["name"]}"' in dockerfile
    (image,) = [item for item in server["packages"] if item["registryType"] == "oci"]
    (port,) = re.findall(r'"--port", "(\d+)"', dockerfile)
    assert image["runtimeArguments"][0]["value"] == f"127.0.0.1:{port}:{port}"
    assert image["transport"] == {
        "type": "streamable-http",
        "url": f"http://localhost:{port}/mcp",
    }


def test_registry_server():
    """server.json реестра MCP согласован с pyproject.toml и README, который видит PyPI"""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    package, image, bundle = server["packages"]
    readme = (ROOT / PROJECT["readme"]).read_text(encoding="utf-8")
    assert f"<!-- mcp-name: {server['name']} -->" in readme
    assert server["description"] == PROJECT["description"]
    assert server["repository"]["url"] == PROJECT["urls"]["Repository"]
    assert server["websiteUrl"] == PROJECT["urls"]["Documentation"]
    assert package["identifier"] == PROJECT["name"]
    assert package["version"] == server["version"]
    assert image["identifier"] == f"ghcr.io/sergeyshk/ruts-mcp:{server['version']}"
    version = server["version"]
    assert bundle["identifier"] == (
        f"https://github.com/SergeyShk/ruTS-mcp/releases/download/{version}/ruts-mcp-{version}.mcpb"
    )
    assert bundle["transport"] == {"type": "stdio"}


def test_bundle():
    """Бандл MCPB запускает выпущенный сервер, как плагин, и описан как пакет"""
    bundle = ROOT / "mcpb"
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    project = tomllib.loads((bundle / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    (plugin_server,) = json.loads(
        (ROOT / "plugins" / "ruts" / ".mcp.json").read_text(encoding="utf-8")
    )["mcpServers"].values()
    assert manifest["description"] == PROJECT["description"]
    assert manifest["license"] == PROJECT["license"]
    assert manifest["homepage"] == PROJECT["urls"]["Documentation"]
    assert manifest["repository"]["url"] == PROJECT["urls"]["Repository"]
    assert manifest["version"] == project["version"]
    assert project["dependencies"] == [plugin_server["args"][0]]
    assert project["requires-python"] == PROJECT["requires-python"]
    entry_point = manifest["server"]["entry_point"]
    assert manifest["server"]["mcp_config"] == {
        "command": "uv",
        "args": ["run", "--directory", "${__dirname}", entry_point],
        "env": {"RUTS_MCP_MAX_TEXT_LENGTH": "${user_config.max_text_length}"},
    }
    assert manifest["user_config"]["max_text_length"]["default"] == Settings().max_text_length


@pytest.mark.anyio
async def test_bundle_tools():
    """Точка входа бандла запускает сервер по stdio, манифест перечисляет его инструменты"""
    manifest = json.loads((ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8"))
    entry_point = ROOT / "mcpb" / manifest["server"]["entry_point"]
    transport = PythonStdioTransport(entry_point, python_cmd=sys.executable, keep_alive=False)
    async with Client(transport) as client:
        names = [tool.name for tool in await client.list_tools()]
    assert [tool["name"] for tool in manifest["tools"]] == names


def test_glama():
    assert json.loads((ROOT / "glama.json").read_text(encoding="utf-8"))["maintainers"] == [
        "SergeyShk"
    ]
