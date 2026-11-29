# ruTS

Плагин дает Claude скилл `ruts` для измерения русского текста статистиками MCP-сервера [ruTS-mcp](https://github.com/SergeyShk/ruTS-mcp), а не оценки на глаз: удобочитаемость с классом и возрастом читателя, канцелярит, SEO-метрики, метр и рифма стихотворения, лексическое разнообразие, морфология, синтаксис, ключевые слова, конкорданс, коллокации и сравнение текстов по стилю. Скилл подсказывает Claude, какой инструмент сервера вызвать под задачу и как читать ответ, и содержит готовые разборы: удобочитаемость, канцелярит, стихотворение, SEO-проверка, сравнение двух текстов.

## Что делает плагин

- Плагин содержит только скилл: он ничего не запускает, не скачивает и никуда не отправляет.
- Инструменты дает сервер ruTS-mcp, который подключают отдельно. В Claude Code - плагин `ruts-server` из маркетплейса `ruts-mcp`, в Claude Desktop и других клиентах - запись в их конфигурации; подробнее - в [документации](https://sergeyshk.github.io/ruTS-mcp/installation/). Сервер считает статистики локально и не отправляет тексты.
- Сервер работает на компьютере пользователя, поэтому инструменты есть в Claude Code, Cowork и Claude Desktop. В чате claude.ai в браузере сервер недоступен: там скилл только подскажет, как подключить сервер в другом клиенте.
- Если сервер не подключен, скилл предлагает пользователю команды для подключения (`claude mcp add ruts -- uvx ruts-mcp`) и для словарей (`uvx ruts-mcp download`); запускает их пользователь.

## Установка в Claude Code

```
/plugin marketplace add SergeyShk/ruTS-mcp
/plugin install ruts@ruts-mcp
/plugin install ruts-server@ruts-mcp
```

Документация: https://sergeyshk.github.io/ruTS-mcp/. Лицензия MIT.

## In English

The plugin gives Claude the `ruts` skill for measuring Russian texts with the statistics of the [ruTS-mcp](https://github.com/SergeyShk/ruTS-mcp) server: readability with school grade and reader age, officialese, SEO metrics, verse meter and rhyme, lexical diversity, morphology, syntax, keywords, concordance, collocations and comparison of texts by style. The skill tells Claude which server tool to call for a task and how to read the result.

The plugin contains only the skill: it runs, downloads and sends nothing. The tools come from the ruTS-mcp server, which is connected separately: in Claude Code with the `ruts-server` plugin of the `ruts-mcp` marketplace, in Claude Desktop and other clients in their configuration, as the [documentation](https://sergeyshk.github.io/ruTS-mcp/en/installation/) describes. The server computes everything locally and sends texts nowhere. It runs on the user's computer, so the tools are available in Claude Code, Cowork and Claude Desktop; in claude.ai chat in a browser the server is unavailable, and the skill only explains how to connect it in another client. When the server is not connected, the skill suggests the commands to connect it and to download dictionaries; the user runs them.
