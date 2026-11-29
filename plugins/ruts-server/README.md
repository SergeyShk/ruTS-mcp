# ruTS server

Плагин подключает к Claude Code MCP-сервер [ruTS-mcp](https://github.com/SergeyShk/ruTS-mcp): статистики русского текста как инструменты. Как ими пользоваться, подсказывает скилл из плагина `ruts` того же маркетплейса.

- Сервер запускается командой `uvx ruts-mcp` с версией, закрепленной в `.mcp.json`. Нужен [uv](https://docs.astral.sh/uv/getting-started/installation/): при первом запуске он скачивает пакет `ruts-mcp` и его зависимости с PyPI.
- Сервер работает в Claude Code и в Cowork на компьютере пользователя, считает статистики локально и не отправляет тексты.
- Группам `lexical`, `verse` и `syntax` нужны словари и модель spaCy: их скачивает команда `uvx ruts-mcp download`, когда ее запускает пользователь.

```
/plugin marketplace add SergeyShk/ruTS-mcp
/plugin install ruts-server@ruts-mcp
```

Документация: https://sergeyshk.github.io/ruTS-mcp/. Лицензия MIT.
