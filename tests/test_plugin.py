"""Плагины ruts и ruts-server и маркетплейс: манифесты и закрепленная версия сервера"""

import json
import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
PLUGINS = ROOT / "plugins"
SKILL_PLUGIN = PLUGINS / "ruts"
SERVER_PLUGIN = PLUGINS / "ruts-server"
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:\.dev\d+)?")


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def manifest(plugin: Path) -> Any:
    return load(plugin / ".claude-plugin" / "plugin.json")


def test_marketplace():
    """Плагины берутся из ветки stable, которую publish.yml сдвигает на каждый релиз"""
    entries = load(ROOT / ".claude-plugin" / "marketplace.json")["plugins"]
    assert [entry["name"] for entry in entries] == ["ruts", "ruts-server"]
    for entry, plugin in zip(entries, (SKILL_PLUGIN, SERVER_PLUGIN), strict=True):
        source = entry["source"]
        assert source["source"] == "git-subdir"
        assert source["url"] == PROJECT["urls"]["Repository"] + ".git"
        assert (ROOT / source["path"]).resolve() == plugin
        assert source["ref"] == "stable"
        for field in ("name", "displayName", "description"):
            assert entry[field] == manifest(plugin)[field]


def test_manifests():
    for plugin in (SKILL_PLUGIN, SERVER_PLUGIN):
        data = manifest(plugin)
        assert data["repository"] == PROJECT["urls"]["Repository"]
        assert data["homepage"] == PROJECT["urls"]["Documentation"]
        assert data["license"] == PROJECT["license"]
    assert (SKILL_PLUGIN / manifest(SKILL_PLUGIN)["icon"]).is_file()


def test_skill_plugin_runs_nothing():
    """Каталог Claude принимает локальные MCP-серверы только от проверенных организаций"""
    assert not (SKILL_PLUGIN / ".mcp.json").exists()
    assert "mcpServers" not in manifest(SKILL_PLUGIN)


def test_pinned_server():
    """Плагины на выпущенном сервере: в релизе - версия pyproject.toml, между релизами - прошлая"""
    (server,) = load(SERVER_PLUGIN / ".mcp.json")["mcpServers"].values()
    package, pinned = server["args"][0].split("==")
    assert server["command"] == "uvx"
    assert package == PROJECT["name"]
    assert manifest(SERVER_PLUGIN)["version"] == manifest(SKILL_PLUGIN)["version"] == pinned
    assert VERSION.fullmatch(pinned) and ".dev" not in pinned
    if ".dev" in PROJECT["version"]:
        current = VERSION.fullmatch(PROJECT["version"])
        assert current
        assert tuple(map(int, pinned.split("."))) < tuple(map(int, current.groups()))
    else:
        assert pinned == PROJECT["version"]
