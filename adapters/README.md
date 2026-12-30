# Client and Runtime Adapters

MediaForge has one portable Skill core and optional integrations.

## Universal Skill

The canonical instruction package is `skills/mediaforge/SKILL.md`. It is written to be portable across compatible AI assistants. It does not assume DSH, DeepSeek, a particular vendor, a specific tool schema, or a specific MCP server.

A client can use it in either mode:

- **Instruction-only mode:** the assistant follows the workflow using user-provided links, pasted text and files. It must disclose that live search, account access, image generation or publishing are unavailable when they are not exposed by the client.
- **Tool-enabled mode:** the assistant may use that client's available search, browser, file, image, model or publishing tools, but only within actual permissions and user approval.

## Client compatibility

| AI environment | Intended use | Notes |
|---|---|---|
| ChatGPT | Import/use the Skill instructions where supported; use connected tools when available | Do not assume every account has the same connectors or actions. |
| Claude | Use the Skill as project/custom instructions or a supported Skill package | Optional MCP tools are separate from the Skill. |
| Gemini | Adapt the instructions to Gems or supported workflow features | Tool and file capabilities vary by product surface. |
| DeepSeek | Paste or configure the Skill instructions in a compatible workflow | No DeepSeek-only dependency. |
| Qwen / Tongyi | Use as assistant instructions or compatible agent workflow | Model/tool access depends on the host. |
| Doubao | Use as assistant instructions or compatible agent workflow | Model/tool access depends on the host. |
| Kimi | Use as assistant instructions or compatible agent workflow | Model/tool access depends on the host. |
| GLM / Zhipu | Use as assistant instructions or compatible agent workflow | Model/tool access depends on the host. |
| Other compatible assistants | Import the Markdown instructions and map available tools | Follow the capability negotiation rules in the Skill. |

This is an intended compatibility matrix, not a claim that every client has been tested or supports a universal native Skill installer. Client-specific packaging and tests will be added and marked separately.

## DSH plugin

A real DeepSeek Harness bundle is now shipped in this repository as `@schvinkk/dsh-mediaforge` (v0.7.0): root `package.json` (`dsh.bundle.patch`, `dsh.client`), `cordis.patch.yml`, `dsh-plugin/index.js` (six `mediaforge_*` tools), `client.js` (DSH Web sidebar and plugin settings panel), `icon.svg` and `locale/*.json`.

Install inside DSH (no build approvals required, because the package declares no install-time scripts):

```bash
dsh plugin --profile web add github:schvinkk/dsh-mediaforge
```

At load time the host plugin starts the bundled Python core in the background when needed (Python 3.10+; core feature set uses the standard library only) and proxies tool calls to it; failures return actionable Chinese guidance instead of crashing DSH. The Skill remains client-agnostic and is not required by other assistants. See `docs/DSH_PLUGIN.md` for tools, configuration (`MEDIAFORGE_API_URL`, `MEDIAFORGE_AUTH_TOKEN`, `MEDIAFORGE_PORT`, `MEDIAFORGE_DB`, `MEDIAFORGE_PYTHON`, `MEDIAFORGE_DISABLE_AUTOSTART`), privacy boundaries and the real DSH 0.4.0-rc.2 verification record.

## Website integration

A website module will be built only after the standalone API and product are stable.


## MCP adapter

An optional stdio MCP server is provided by the official MCP Python SDK adapter in mediaforge/mcp_server.py. Install with the mcp extra (Python 3.11+) and run mediaforge-mcp. This exposes MediaForge tools to compatible local AI hosts without binding the core to DSH or a single model provider. See docs/MCP_INTEGRATION.md for host configuration and limitations.
