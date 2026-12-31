# Installation

## Requirements { #requirements }

The server works over stdio: the client runs it as the `ruts-mcp` command. The easiest way is to run it with `uvx` from [uv](https://docs.astral.sh/uv/getting-started/installation/): `uvx` downloads the package and a suitable Python itself. Without uv, the server is installed into an environment with Python 3.11 or newer:

```bash
pip install ruts-mcp
```

Then the client configuration names `ruts-mcp` instead of `uvx ruts-mcp`. A command of a virtual environment is given by its full path, which `which ruts-mcp` prints in the environment (`where ruts-mcp` on Windows).

## Connecting to a client { #clients }

=== "Claude Code"

    ```bash
    claude mcp add ruts -- uvx ruts-mcp
    ```

    This connects the server to the current project; add `--scope user` to make it available in all projects. The `/mcp` command in a Claude Code session shows whether it is connected. If the first start, which downloads the package, took longer than the 30 seconds Claude Code waits, reconnect the server there.

=== "Claude Desktop"

    The easiest way is the bundle: download the `ruts-mcp-<version>.mcpb` file from the [latest release](https://github.com/SergeyShk/ruTS-mcp/releases/latest) and open it - Claude Desktop offers to install the server. Claude Desktop installs Python and the dependencies itself, the first start takes up to a minute. The bundle does not download the [dictionaries](#data): they are downloaded by `uvx ruts-mcp download`, which needs [uv](https://docs.astral.sh/uv/getting-started/installation/), and the bundle finds them in the same data directory. The bundle sets the greatest text length in its settings in Claude Desktop.

    Or add the server to `claude_desktop_config.json` (Settings - Developer - Edit Config): on macOS it is in `~/Library/Application Support/Claude/`, on Windows in `%APPDATA%\Claude\`, on Linux in `~/.config/Claude/`.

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

    Restart Claude Desktop after the change. If the server fails to start with an error about the `uvx` command, give the full path to it, which `which uvx` prints (`where uvx` on Windows).

=== "Cursor"

    Add the same `mcpServers` entry as for Claude Desktop to `~/.cursor/mcp.json` to make the server available in all projects, or to `.cursor/mcp.json` of a project.

=== "Other clients"

    Any MCP client that runs servers over stdio connects ruTS-mcp with the `uvx ruts-mcp` command.

After an installation or an update the first call of some tools, `keyness` and `compare_texts` above all, can take up to a minute; the later calls take seconds.

## Dictionaries { #data }

Most groups and tools work right away. Two groups and two tools need dictionaries that the package does not contain:

| Data | Used by | Download | On disk |
| :--- | :------ | :------- | :------ |
| Frequency dictionary of Lyashevskaya and Sharoff | the `lexical` group, `keyness` against the dictionary | 0.5 MB | 2 MB |
| Stress dictionary of Koziev | the `verse` group, the `rhythm` chart of `visualize` | 11 MB | 73 MB |

One command downloads both:

```bash
uvx ruts-mcp download
```

A repeated run does not download again what is in place, but removes what earlier versions left behind, the spaCy model and the archives next to the data; `--force` downloads it again. The text datasets for [`find_texts`](tools/find_texts.md) are downloaded by the same command by name, several separated by spaces: `uvx ruts-mcp download poetry_corpus russian_literature`; their sizes are in the [table of datasets](tools/find_texts.md). What the [`lexical`](tools/analyze_text.md#lexical) group computes without the dictionary is described with the group. The [`ruts://data`](resources.md#resources) and `ruts://datasets` resources show what is downloaded.

The dictionaries are kept in the user data directory and survive server updates:

| System | Directory |
| :----- | :-------- |
| macOS | `~/Library/Application Support/ruts-mcp` |
| Linux | `~/.local/share/ruts-mcp` |
| Windows | `%LOCALAPPDATA%\ruts-mcp` |

The `RUTS_DATA_DIR` variable sets another directory by an absolute path, for example the one where the ruTS library has already downloaded its dictionaries. The command `download` needs the same variable: `RUTS_DATA_DIR=<directory> uvx ruts-mcp download`, in PowerShell `$env:RUTS_DATA_DIR="<directory>"; uvx ruts-mcp download`.

## Server over HTTP { #http }

By default the client starts the server itself and talks to it over stdio. To run the server separately - in a container, on another machine or for several clients - start it over Streamable HTTP:

```bash
uvx ruts-mcp --transport http --host 127.0.0.1 --port 8000
```

A client connects at `http://127.0.0.1:8000/mcp`, in Claude Code like this:

```bash
claude mcp add --transport http ruts http://127.0.0.1:8000/mcp
```

Calls over HTTP come from the network, so the server reads files by `path` only from the `RUTS_MCP_FILES_DIR` directory, and without it reads none: the text is passed in the `text` argument.

The server does not check who calls it: open it to other machines (`--host 0.0.0.0`) only in a network you trust or behind a proxy with authorization. A server on `127.0.0.1` rejects requests with foreign Host and Origin headers, so a page in a browser cannot reach it through DNS rebinding; the name under which a proxy passes requests to it is allowed by the variable `FASTMCP_HTTP_ALLOWED_HOSTS='["example.org"]'`.

## Docker image { #docker }

The image runs the server over HTTP on port 8000 with the dictionaries inside; `-p 127.0.0.1:8000:8000` opens it only on this machine:

```bash
docker run -p 127.0.0.1:8000:8000 ghcr.io/sergeyshk/ruts-mcp
```

A directory with texts is mounted into the container and named in `RUTS_MCP_FILES_DIR`:

```bash
docker run -p 127.0.0.1:8000:8000 -v ~/texts:/texts:ro -e RUTS_MCP_FILES_DIR=/texts ghcr.io/sergeyshk/ruts-mcp
```

The text datasets for `find_texts` are downloaded on the machine and mounted as a directory:

```bash
RUTS_DATA_DIR=~/ruts-data uvx ruts-mcp download poetry_corpus
docker run -p 127.0.0.1:8000:8000 -v ~/ruts-data/texts:/opt/ruts-mcp/data/texts:ro ghcr.io/sergeyshk/ruts-mcp
```

The image accepts requests only to `localhost` and `127.0.0.1`. To reach it by the name or address of the machine, publish the port with `-p 8000:8000`, only in a network you trust or behind a proxy with authorization, and list them in JSON: `-e FASTMCP_HTTP_ALLOWED_HOSTS='["192.168.1.10"]'`. With a read-only file system (`--read-only`) the charts of `visualize` need a temporary directory: `--tmpfs /tmp`.

The code of the server is under the MIT license. The image also contains data: the list of frequent lemmas of [ruTS](https://github.com/SergeyShk/ruTS) (CC BY 2.5), the dictionary and the models of [ruMorph](https://github.com/SergeyShk/ruMorph) and the model of [ruSyntax](https://github.com/SergeyShk/ruSyntax) (CC BY-SA 4.0), the stress dictionary of Koziev (CC0) and the frequency dictionary of Lyashevskaya and Sharoff, which has no stated license; its authors ask to cite the [original](http://dict.ruslang.ru/freq.php).

## Settings { #settings }

Settings are environment variables:

| Variable | Default | Description |
| :------- | :------ | :---------- |
| `RUTS_MCP_MAX_TEXT_LENGTH` | `500000` | Greatest number of characters of a text or a corpus that a tool accepts |
| `RUTS_DATA_DIR` | user data directory | Directory of the dictionaries and datasets, an absolute path |
| `RUTS_MCP_FILES_DIR` | - | Directory from which the tools read files by `path`, an absolute path; not set - any file over stdio and none over [HTTP](#http) |

In Claude Code a variable is passed with `-e`:

```bash
claude mcp add ruts -e RUTS_MCP_MAX_TEXT_LENGTH=1000000 -- uvx ruts-mcp
```

In Claude Desktop and Cursor - with the `env` field of the server entry:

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

`uvx ruts-mcp --version` prints the versions of the server and ruTS.

## Plugin and skill { #skill }

The `ruts` skill tells the agent which tool and groups to call for a task and how to read the result, and contains the same reviews as the server [prompts](resources.md#prompts). A prompt is invoked by the user, while the agent loads the skill on its own when a task concerns a Russian text.

In Claude Code the `ruts` plugin installs the skill and the server:

```
/plugin marketplace add SergeyShk/ruTS-mcp
/plugin install ruts@ruts-mcp
```

The plugin starts the server itself and needs only uv, so there is no need to connect the server with `claude mcp add`: otherwise the agent gets two copies of the tools. The server version in the plugin is pinned and is updated together with the plugin by `claude plugin update ruts@ruts-mcp` in a terminal. The server from the plugin runs in Claude Code and in Cowork on the user's computer; in claude.ai and Claude Desktop chat the plugin gives only the skill, and in Claude Desktop the server is connected [by the bundle or manually](#clients).

The skill without the server is in the [`plugins/ruts/skills/ruts`](https://github.com/SergeyShk/ruTS-mcp/tree/stable/plugins/ruts/skills/ruts) directory of the repository: it can be copied to the skills directory of another agent.
