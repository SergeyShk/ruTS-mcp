import importlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pytest
from fastmcp import Client

import ruts_mcp
from ruts_mcp.server import mcp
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
    assert image["transport"] == {"type": "streamable-http", "url": "http://localhost:8000/mcp"}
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
    assert manifest["server"]["entry_point"] == "server.py"
    assert (bundle / manifest["server"]["entry_point"]).is_file()
    assert manifest["version"] == project["version"]
    assert project["dependencies"] == [plugin_server["args"][0]]
    assert project["requires-python"] == PROJECT["requires-python"]
    env = manifest["server"]["mcp_config"]["env"]
    assert env == {"RUTS_MCP_MAX_TEXT_LENGTH": "${user_config.max_text_length}"}
    assert manifest["user_config"]["max_text_length"]["default"] == Settings().max_text_length


@pytest.mark.anyio
async def test_bundle_tools():
    """Манифест бандла перечисляет все инструменты сервера"""
    manifest = json.loads((ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8"))
    async with Client(mcp) as client:
        names = [tool.name for tool in await client.list_tools()]
    assert [tool["name"] for tool in manifest["tools"]] == names


def test_image():
    """Образ подписан именем сервера в реестре MCP и запускает сервер по HTTP на порту server.json"""
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert f'io.modelcontextprotocol.server.name="{server["name"]}"' in dockerfile
    assert (
        'CMD ["ruts-mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "8000"]'
        in dockerfile
    )


def test_glama():
    assert json.loads((ROOT / "glama.json").read_text(encoding="utf-8"))["maintainers"] == [
        "SergeyShk"
    ]
