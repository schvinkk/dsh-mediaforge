# MCP integration

MediaForge includes an optional local Model Context Protocol (MCP) server. It exposes the same local database and creator workflows to MCP-compatible AI hosts. It is an adapter around the standalone core, not a DSH-only plugin.

## Requirements and installation

- Python 3.11 or newer for the current official MCP Python SDK v2.
- Install the project with the optional extra from the repository root:

    python -m pip install ".[mcp]"

- Start the stdio server:

    mediaforge-mcp

The process waits silently for an MCP host to communicate over stdin/stdout. Silence is expected. Do not redirect ordinary application logs or print statements to stdout.

The base MediaForge app still supports Python 3.10 without installing MCP. The optional MCP extra is intentionally unavailable on Python 3.10 because the current official SDK requires Python 3.11+.

## Example host configuration

Use an absolute executable path where a host requires it. The snippets below are examples; host configuration formats and support can change.

### Claude Desktop

Add an entry to the host's MCP server configuration:

    {
      "mcpServers": {
        "dsh-mediaforge": {
          "command": "/absolute/path/to/mediaforge-mcp",
          "args": [],
          "env": {
            "MEDIAFORGE_DB": "/absolute/path/to/mediaforge.sqlite3"
          }
        }
      }
    }

### Cursor

Add a local stdio server entry to the project's MCP configuration:

    {
      "mcpServers": {
        "dsh-mediaforge": {
          "command": "/absolute/path/to/mediaforge-mcp",
          "args": [],
          "env": {
            "MEDIAFORGE_DB": "/absolute/path/to/mediaforge.sqlite3"
          }
        }
      }
    }

### VS Code

The host uses a servers object and declares type stdio:

    {
      "servers": {
        "dsh-mediaforge": {
          "type": "stdio",
          "command": "/absolute/path/to/mediaforge-mcp",
          "args": [],
          "env": {
            "MEDIAFORGE_DB": "/absolute/path/to/mediaforge.sqlite3"
          }
        }
      }
    }

Do not commit real AI provider keys in host configuration. Configure MEDIAFORGE_AI_BASE_URL, MEDIAFORGE_AI_MODEL and MEDIAFORGE_AI_API_KEY through a private environment mechanism supported by the host. See AI_PROVIDERS.md.

## Exposed tools

The server exposes local tools for:
- feed source listing, adding, OPML import/export and explicit synchronization;
- collected-item search, dashboard summary and the workbench overview (`get_overview`);
- turning a single collected item into a topic candidate (`create_topic_from_item`);
- creator profile read/update and opt-in AI profile suggestions;
- creator-owned article import;
- topic generation, listing, status updates and source-grounded research briefs;
- AI draft generation, reading, editing, revision history and platform variants;
- AI writing assistance titles / hook / outline / polish / shorten / expand via `compose_draft` (returns suggestions only, never overwrites the draft);
- Markdown and basic WeChat HTML export.

There is deliberately no social-platform publishing tool. AI generation and source synchronization write local data; profile analysis sends a bounded set of imported article excerpts to the configured AI provider only when explicitly invoked. Hosts should keep a human approval step for write operations.

## Compatibility and limitations

- This is a standard MCP stdio server built with the official MCP Python SDK. It is not a guarantee that every AI client supports local MCP subprocesses or every exposed tool.
- A cloud-hosted AI client cannot automatically reach a process running on a user's laptop. It needs an explicit trusted local bridge or a separately deployed authenticated transport.
- This initial adapter is stdio-only. No public remote MCP endpoint is exposed.
- The local MediaForge database has no multi-user isolation. Run it only in a trusted local environment.
- The Universal Skill remains usable without MCP in instruction-only mode.

References:
- https://modelcontextprotocol.io/specification/2026-07-28
- https://github.com/modelcontextprotocol/python-sdk
- https://py.sdk.modelcontextprotocol.io/run/
