# Установка

## Требования { #requirements }

Сервер работает по stdio: клиент запускает его как команду `ruts-mcp`. Удобнее всего запускать его через `uvx` из [uv](https://docs.astral.sh/uv/getting-started/installation/): `uvx` сам скачает пакет и подходящий Python. Без uv сервер ставится в окружение с Python 3.11 или новее:

```bash
pip install ruts-mcp
```

Тогда в конфигурации клиента вместо `uvx ruts-mcp` указывается `ruts-mcp`. Для команды из виртуального окружения нужен полный путь: его выводит `which ruts-mcp` в этом окружении (на Windows - `where ruts-mcp`).

## Подключение к клиенту { #clients }

=== "Claude Code"

    ```bash
    claude mcp add ruts -- uvx ruts-mcp
    ```

    Так сервер подключается к текущему проекту; чтобы он был доступен во всех проектах, добавьте `--scope user`. Проверить подключение можно командой `/mcp` в сессии Claude Code. Если первый запуск, который скачивает пакет, занял больше 30 секунд, которые ждет Claude Code, переподключите сервер там же.

=== "Claude Desktop"

    Проще всего поставить бандл: скачайте файл `ruts-mcp-<версия>.mcpb` из [последнего релиза](https://github.com/SergeyShk/ruTS-mcp/releases/latest) и откройте его - Claude Desktop предложит установить сервер. Python и зависимости Claude Desktop ставит сам, первый запуск занимает до минуты. [Словари](#data) бандл не скачивает: их скачивает команда `uvx ruts-mcp download`, для нее нужен [uv](https://docs.astral.sh/uv/getting-started/installation/), а бандл найдет словари в том же каталоге данных. Наибольшую длину текста бандл задает в своих настройках в Claude Desktop.

    Или добавьте сервер в файл `claude_desktop_config.json` (Settings - Developer - Edit Config): на macOS он лежит в `~/Library/Application Support/Claude/`, на Windows - в `%APPDATA%\Claude\`, на Linux - в `~/.config/Claude/`.

    ```json
    {
      "mcpServers": {
        "ruts": {
          "command": "uvx",
          "args": ["ruts-mcp"]
        }
      }
    }
    ```

    После правки перезапустите Claude Desktop. Если сервер не запускается с ошибкой о команде `uvx`, укажите полный путь к ней: его выводит `which uvx` (на Windows - `where uvx`).

=== "Cursor"

    Добавьте ту же запись `mcpServers`, что для Claude Desktop, в `~/.cursor/mcp.json`, чтобы сервер был доступен во всех проектах, или в `.cursor/mcp.json` проекта.

=== "Другие клиенты"

    Любой клиент MCP, который запускает серверы по stdio, подключает ruTS-mcp командой `uvx ruts-mcp`.

После установки или обновления первый вызов некоторых инструментов, прежде всего `keyness` и `compare_texts`, занимает до минуты, следующие - секунды.

## Словари { #data }

Большинство групп и инструментов работают сразу. Двум группам и двум инструментам нужны словари, которых нет в пакете:

| Данные | Для чего | Скачивается | На диске |
| :----- | :------- | :---------- | :------- |
| Частотный словарь Ляшевской и Шарова | группа `lexical`, инструмент `keyness` со словарем | 0,5 МБ | 2 МБ |
| Словарь ударений Козиева | группа `verse`, график `rhythm` инструмента `visualize` | 11 МБ | 73 МБ |

Оба скачиваются одной командой:

```bash
uvx ruts-mcp download
```

Повторный запуск не скачивает то, что уже на месте, но удаляет лишнее, что оставили прежние версии: модель spaCy и архивы рядом с данными; `--force` скачивает заново. Наборы текстов для [`find_texts`](tools/find_texts.md) скачиваются той же командой по имени, несколько - через пробел: `uvx ruts-mcp download poetry_corpus russian_literature`; размеры - в [таблице наборов](tools/find_texts.md). Что группа [`lexical`](tools/analyze_text.md#lexical) считает без словаря, сказано в ее описании. Что уже скачано, показывают ресурсы [`ruts://data`](resources.md#resources) и `ruts://datasets`.

Словари хранятся в каталоге данных пользователя и не пропадают при обновлении сервера:

| Система | Каталог |
| :------ | :------ |
| macOS | `~/Library/Application Support/ruts-mcp` |
| Linux | `~/.local/share/ruts-mcp` |
| Windows | `%LOCALAPPDATA%\ruts-mcp` |

Переменная `RUTS_DATA_DIR` задает другой каталог - абсолютным путем, например тот, куда словари уже скачала библиотека ruTS. Команде `download` нужна та же переменная: `RUTS_DATA_DIR=<каталог> uvx ruts-mcp download`, в PowerShell - `$env:RUTS_DATA_DIR="<каталог>"; uvx ruts-mcp download`.

## Сервер по HTTP { #http }

По умолчанию клиент запускает сервер сам и общается с ним по stdio. Чтобы сервер работал отдельно - в контейнере, на другой машине или для нескольких клиентов, - запустите его по Streamable HTTP:

```bash
uvx ruts-mcp --transport http --host 127.0.0.1 --port 8000
```

Клиент подключается по адресу `http://127.0.0.1:8000/mcp`, в Claude Code - так:

```bash
claude mcp add --transport http ruts http://127.0.0.1:8000/mcp
```

Вызовы по HTTP приходят по сети, поэтому файлы по `path` сервер читает только из каталога `RUTS_MCP_FILES_DIR`, а без него не читает вовсе: текст передается аргументом `text`.

Сервер не проверяет, кто к нему обращается: открывайте его другим машинам (`--host 0.0.0.0`) только в сети, которой доверяете, или за прокси с авторизацией. Сервер на `127.0.0.1` отклоняет запросы с чужими заголовками Host и Origin, поэтому страница в браузере не обратится к нему через подмену DNS; имя, под которым к нему обращается прокси, разрешает переменная `FASTMCP_HTTP_ALLOWED_HOSTS='["example.org"]'`.

## Образ Docker { #docker }

Образ запускает сервер по HTTP на порту 8000, словари уже внутри; `-p 127.0.0.1:8000:8000` открывает его только на этой машине:

```bash
docker run -p 127.0.0.1:8000:8000 ghcr.io/sergeyshk/ruts-mcp
```

Каталог с текстами подключается к контейнеру и называется в `RUTS_MCP_FILES_DIR`:

```bash
docker run -p 127.0.0.1:8000:8000 -v ~/texts:/texts:ro -e RUTS_MCP_FILES_DIR=/texts ghcr.io/sergeyshk/ruts-mcp
```

Наборы текстов для `find_texts` скачиваются на машине и подключаются каталогом:

```bash
RUTS_DATA_DIR=~/ruts-data uvx ruts-mcp download poetry_corpus
docker run -p 127.0.0.1:8000:8000 -v ~/ruts-data/texts:/opt/ruts-mcp/data/texts:ro ghcr.io/sergeyshk/ruts-mcp
```

Образ принимает запросы только к `localhost` и `127.0.0.1`. Чтобы обращаться к нему по имени или адресу машины, откройте порт ключом `-p 8000:8000` - только в сети, которой доверяете, или за прокси с авторизацией - и перечислите их в JSON: `-e FASTMCP_HTTP_ALLOWED_HOSTS='["192.168.1.10"]'`. С файловой системой только для чтения (`--read-only`) графикам `visualize` нужен временный каталог: `--tmpfs /tmp`.

Код сервера - под лицензией MIT. В образе есть и данные: список частых лемм [ruTS](https://github.com/SergeyShk/ruTS) (CC BY 2.5), словарь и модели [ruMorph](https://github.com/SergeyShk/ruMorph) и модель [ruSyntax](https://github.com/SergeyShk/ruSyntax) (CC BY-SA 4.0), словарь ударений Козиева (CC0) и частотный словарь Ляшевской и Шарова, лицензия которого не указана, а авторы просят ссылаться на [первоисточник](http://dict.ruslang.ru/freq.php).

## Настройки { #settings }

Настройки задаются переменными окружения:

| Переменная | По умолчанию | Описание |
| :--------- | :----------- | :------- |
| `RUTS_MCP_MAX_TEXT_LENGTH` | `500000` | Наибольшее число символов текста или корпуса, который принимает инструмент |
| `RUTS_DATA_DIR` | каталог данных пользователя | Каталог словарей и наборов данных, абсолютный путь |
| `RUTS_MCP_FILES_DIR` | - | Каталог, из которого инструменты читают файлы по `path`, абсолютный путь; не задан - любой файл по stdio и никакой по [HTTP](#http) |

В Claude Code переменная передается ключом `-e`:

```bash
claude mcp add ruts -e RUTS_MCP_MAX_TEXT_LENGTH=1000000 -- uvx ruts-mcp
```

В Claude Desktop и Cursor - полем `env` записи сервера:

```json
{
  "mcpServers": {
    "ruts": {
      "command": "uvx",
      "args": ["ruts-mcp"],
      "env": {"RUTS_MCP_MAX_TEXT_LENGTH": "1000000"}
    }
  }
}
```

Версии сервера и ruTS выводит `uvx ruts-mcp --version`.

## Плагин и скилл { #skill }

Скилл `ruts` подсказывает агенту, какой инструмент и какие группы вызвать под задачу и как читать ответ, и содержит те же разборы, что [промпты](resources.md#prompts) сервера. Промпт вызывает пользователь, а скилл агент подключает сам, когда задача касается русского текста.

В Claude Code скилл и сервер ставит плагин `ruts`:

```
/plugin marketplace add SergeyShk/ruTS-mcp
/plugin install ruts@ruts-mcp
```

Плагин запускает сервер сам, нужен только uv, поэтому подключать сервер командой `claude mcp add` не нужно: иначе у агента будет две копии инструментов. Версия сервера в плагине закреплена и обновляется вместе с плагином командой `claude plugin update ruts@ruts-mcp` в терминале. Сервер из плагина работает в Claude Code и в Cowork на компьютере пользователя; в чате claude.ai и Claude Desktop плагин дает только скилл, а сервер в Claude Desktop подключается [бандлом или вручную](#clients).

Скилл без сервера лежит в каталоге [`plugins/ruts/skills/ruts`](https://github.com/SergeyShk/ruTS-mcp/tree/stable/plugins/ruts/skills/ruts) репозитория: его можно скопировать в каталог скиллов другого агента.
