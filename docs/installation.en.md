# Installation

## Requirements { #requirements }

The server works over stdio: the client runs it as the `ruts-mcp` command. The easiest way is to run it with `uvx` from [uv](https://docs.astral.sh/uv/getting-started/installation/): `uvx` downloads the package and a suitable Python itself. Without uv, the server is installed into an environment with Python 3.11 or newer:

```bash
pip install ruts-mcp
```

Then the client configuration names `ruts-mcp` instead of `uvx ruts-mcp`.

## Connecting to a client { #clients }

=== "Claude Code"

    ```bash
    claude mcp add ruts -- uvx ruts-mcp
    ```

    This connects the server to the current project; add `--scope user` to make it available in all projects. The `/mcp` command in a Claude Code session shows whether it is connected.

=== "Claude Desktop"

    The easiest way is the bundle: download the `ruts-mcp-<version>.mcpb` file from the [latest release](https://github.com/SergeyShk/ruTS-mcp/releases/latest) and open it - Claude Desktop offers to install the server. Claude Desktop installs Python and the dependencies itself, the first start takes up to a minute. The bundle does not download the [dictionaries](#data): they are downloaded by `uvx ruts-mcp download`, which needs [uv](https://docs.astral.sh/uv/getting-started/installation/), and the bundle finds them in the same data directory. The bundle sets the greatest text length in its settings in Claude Desktop.

    Or add the server to `claude_desktop_config.json` (Settings - Developer - Edit Config): on macOS it is in `~/Library/Application Support/Claude/`, on Windows in `%APPDATA%\Claude\`.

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

A repeated run skips what is already downloaded, `--force` downloads it again. The text datasets for [`find_texts`](tools/find_texts.md) are downloaded by the same command by name, for example `uvx ruts-mcp download poetry_corpus`; a dataset takes from 1 MB to 67 MB (`russian_literature`) on disk, the sizes are in the [table of datasets](tools/find_texts.md). The command removes the spaCy model that server versions before 0.2.0 downloaded (syntax no longer needs it) and the archives that versions before 0.3.0 left next to the data. Without the data a group does not fail: the metrics that need it are not computed, and a warning in the result names this command. Without the dictionary the `lexical` group still computes the shares of frequency bands, lexical density and the shares of proper nouns and abbreviations. The [`ruts://data`](resources.md#resources) resource shows what is downloaded.

The dictionaries are kept in the user data directory and survive server updates:

| System | Directory |
| :----- | :-------- |
| macOS | `~/Library/Application Support/ruts-mcp` |
| Linux | `~/.local/share/ruts-mcp` |
| Windows | `%LOCALAPPDATA%\ruts-mcp` |

The `RUTS_DATA_DIR` variable sets another directory by an absolute path, for example the one where the ruTS library has already downloaded its dictionaries.

## Server over HTTP { #http }

By default the client starts the server itself and talks to it over stdio. To run the server separately - in a container, on another machine or for several clients - start it over Streamable HTTP:

```bash
uvx ruts-mcp --transport http --host 127.0.0.1 --port 8000
```

A client connects at `http://127.0.0.1:8000/mcp`, in Claude Code like this:

```bash
claude mcp add --transport http ruts http://127.0.0.1:8000/mcp
```

The image with the server and the downloaded dictionaries listens on port 8000; `-p 127.0.0.1:8000:8000` opens it only on this machine:

```bash
docker run -p 127.0.0.1:8000:8000 ghcr.io/sergeyshk/ruts-mcp
```

Calls over HTTP come from the network, so the server reads files by `path` only from the `RUTS_MCP_FILES_DIR` directory, and without it reads none: the text is passed in the `text` argument. A directory with texts is mounted into the container like this:

```bash
docker run -p 127.0.0.1:8000:8000 -v ~/texts:/texts:ro -e RUTS_MCP_FILES_DIR=/texts ghcr.io/sergeyshk/ruts-mcp
```

The image contains only the dictionaries. The text datasets for `find_texts` are downloaded on the machine and mounted into the container as a directory:

```bash
RUTS_DATA_DIR=~/ruts-data uvx ruts-mcp download poetry_corpus
docker run -p 127.0.0.1:8000:8000 -v ~/ruts-data/texts:/opt/ruts-mcp/data/texts:ro ghcr.io/sergeyshk/ruts-mcp
```

The server does not check who calls it: open it to other machines (`--host 0.0.0.0` or `-p 8000:8000` for the image) only in a network you trust or behind a proxy with authorization. A server on `127.0.0.1` and the image reject requests with foreign Host and Origin headers, so a page in a browser cannot reach them through DNS rebinding. The image accepts only the names `localhost` and `127.0.0.1`; to reach it by the name or address of the machine, list them: `-e FASTMCP_HTTP_ALLOWED_HOSTS='["192.168.1.10"]'`.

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
