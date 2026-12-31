<p align="center">
  <img src="https://raw.githubusercontent.com/SergeyShk/ruTS-mcp/master/docs/img/ruts-mcp.png" alt="ruTS-mcp" width="480">
</p>

<h1 align="center">ruTS-mcp</h1>

<p align="center">
  <b>MCP-сервер для <a href="https://github.com/SergeyShk/ruTS">ruTS</a></b> - статистики русского текста как инструменты для LLM-агентов
</p>

<p align="center">
  <a href="https://sergeyshk.github.io/ruTS-mcp/">Документация</a> ·
  <a href="https://pypi.org/project/ruts-mcp/">PyPI</a> ·
  <a href="https://github.com/SergeyShk/ruTS-mcp/blob/master/README.en.md">English</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/ruts-mcp/"><img src="https://img.shields.io/pypi/v/ruts-mcp?logo=pypi&logoColor=FFE873" alt="Версия"></a>
  <a href="https://pypi.org/project/ruts-mcp/"><img src="https://img.shields.io/pypi/pyversions/ruts-mcp.svg?logo=python&logoColor=FFE873" alt="Поддерживаемые версии Python"></a>
  <a href="https://github.com/SergeyShk/ruTS-mcp/actions/workflows/ci.yml"><img src="https://github.com/SergeyShk/ruTS-mcp/actions/workflows/ci.yml/badge.svg" alt="Сборка"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://github.com/SergeyShk/ruTS-mcp/blob/master/LICENSE.txt"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="Лицензия"></a>
  <a href="https://glama.ai/mcp/servers/SergeyShk/ruTS-mcp"><img src="https://glama.ai/mcp/servers/SergeyShk/ruTS-mcp/badges/score.svg" alt="Оценка Glama"></a>
</p>

---

**ruTS-mcp** дает LLM-агенту инструменты библиотеки [ruTS](https://github.com/SergeyShk/ruTS), чтобы измерить русский текст, а не оценивать его на глаз. Каждое значение приходит вместе с описанием, прочтением по шкале, если она есть, и предупреждениями, когда значение неустойчиво или не имеет смысла для текста.

* **[`analyze_text`](https://sergeyshk.github.io/ruTS-mcp/tools/analyze_text/)** - статистики текста по группам: базовые, удобочитаемость с классом и возрастом читателя, лексическое разнообразие, морфология, фоностатистики, связность, стиль и канцелярит, лексическая сложность, стих, синтаксис, формулы удобочитаемости других языков
* **[`kwic`](https://sergeyshk.github.io/ruTS-mcp/tools/kwic/)** - вхождения слова или словосочетания с контекстом
* **[`collocations`](https://sergeyshk.github.io/ruTS-mcp/tools/collocations/)** - устойчивые сочетания и сочетаемость слова
* **[`dispersion`](https://sergeyshk.github.io/ruTS-mcp/tools/dispersion/)** - насколько равномерно слова распределены по тексту
* **[`keyness`](https://sergeyshk.github.io/ruTS-mcp/tools/keyness/)** - ключевые слова относительно русского языка или другого текста
* **[`compare_texts`](https://sergeyshk.github.io/ruTS-mcp/tools/compare_texts/)** - чем различаются два корпуса текстов по признакам стиля
* **[`visualize`](https://sergeyshk.github.io/ruTS-mcp/tools/visualize/)** - график текста картинкой: закон Ципфа, длины предложений, места слов, ритм стиха
* **[`find_texts`](https://sergeyshk.github.io/ruTS-mcp/tools/find_texts/)** - эталонные тексты из наборов ruTS: стихи поэтов, проза классиков, тексты для класса школы
* **[Ресурсы и промпты](https://sergeyshk.github.io/ruTS-mcp/resources/)** - шкалы удобочитаемости и нормы стиля, готовые разборы: удобочитаемость, канцелярит, стихотворение, SEO-проверка, сравнение двух текстов

## Установка

Сервер запускается через `uvx` из [uv](https://docs.astral.sh/uv/getting-started/installation/), который сам скачает пакет и Python. Подключение к Claude Code:

```bash
claude mcp add ruts -- uvx ruts-mcp
```

Для групп `lexical` и `verse` нужны словари, их скачивает одна команда:

```bash
uvx ruts-mcp download
```

Наборы текстов ruTS для `find_texts` - стихи, проза классиков, тексты для классов школы - скачиваются той же командой по имени, например `uvx ruts-mcp download poetry_corpus` (от 1 до 67 МБ на диске).

Вместо `claude mcp add` сервер вместе со [скиллом](https://sergeyshk.github.io/ruTS-mcp/installation/#skill), который подсказывает агенту, как им пользоваться, ставит плагин Claude Code:

```
/plugin marketplace add SergeyShk/ruTS-mcp
/plugin install ruts@ruts-mcp
```

Подключение к Claude Desktop, Cursor и другим клиентам, сервер по HTTP и образ Docker, настройки - в [документации](https://sergeyshk.github.io/ruTS-mcp/installation/).

## Лицензия

[MIT](https://github.com/SergeyShk/ruTS-mcp/blob/master/LICENSE.txt). Из того, что ставится вместе с сервером, список частых лемм [ruTS](https://github.com/SergeyShk/ruTS) - под CC BY 2.5, словарь и модели [ruMorph](https://github.com/SergeyShk/ruMorph) и модель [ruSyntax](https://github.com/SergeyShk/ruSyntax) - под CC BY-SA 4.0. Словари, которые скачивает `ruts-mcp download`, распространяются на условиях их авторов: [частотный словарь](http://dict.ruslang.ru/freq.php) Ляшевской и Шарова (лицензия не указана, авторы просят на него ссылаться), [словарь ударений](https://github.com/Koziev/NLP_Datasets) Козиева (CC0). То же для наборов текстов: [Plain Russian Language](https://github.com/infoculture/plainrussian) (CC0), [PoetryCorpus](https://github.com/IlyaGusev/PoetryCorpus) Гусева (Apache-2.0), [RusLit](https://github.com/d0rj/RusLit) (PDDL), хрестоматия «Родная речь» и собрание сочинений Сталина на [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/JMPSDM).

<!-- mcp-name: io.github.SergeyShk/ruts-mcp -->
