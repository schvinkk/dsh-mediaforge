# Credits, Attributions and Third-Party Notices

DSH MediaForge is an independent project. We respect open-source maintainers and document inspirations, dependencies, adapters, datasets, and reused assets here.

**A research reference is not a code dependency.** No third-party source code or datasets are copied into the MVP unless a row explicitly says so.

## Research references

| Project | Maintainer | What we study | License and decision |
|---|---|---|---|
| [TrendRadar](https://github.com/sansan0/TrendRadar) | sansan0 and contributors | Multi-platform hot lists, RSS, web search, trend history, AI analysis and source configuration | GPL-3.0. Architecture reference only; no code copied. Any future reuse requires a GPL compatibility review and full compliance. |
| [RSSHub](https://github.com/DIYgod/RSSHub) | DIYgod and contributors | RSS route ecosystem and feed discovery | AGPL-3.0. Reference only; no code copied. Any future reuse requires an AGPL network-copyleft review. |
| [Doocs/md](https://github.com/doocs/md) | Doocs and contributors | Markdown-to-WeChat rendering, editor workflow and themes | Reference only; no code copied. Verify upstream license and asset notices before any reuse. |
| [md2](https://github.com/brycewang-stanford/md2) | brycewang-stanford and contributors | Cross-platform Markdown rendering, Xiaohongshu cards, WeChat formatting and AI-agent tooling | Reference only; no code copied. Verify exact upstream license and dependency notices before any reuse. |
| [MediaCrawler](https://github.com/NanmiCoder/MediaCrawler) | NanmiCoder | Historical study of platform-specific collection approaches | **Excluded from implementation.** The upstream repository now states that it is discontinued and its code has been deleted. Its historical license was a non-commercial learning license; we will not reuse code or third-party mirrors. |

## Runtime dependencies

The base application remains standard-library-only. The optional MCP extra depends on the official Model Context Protocol Python SDK (mcp >=2.4.1,<3; Python 3.11+), maintained by the Model Context Protocol project, under MIT License. It is used as an external runtime dependency for the stdio MCP adapter; no SDK code is copied into this repository. Upstream: https://github.com/modelcontextprotocol/python-sdk.

## Data sources

No external article text, platform content, or dataset is bundled by default. Source connectors must retain canonical URLs and timestamps, respect source terms, and store only what is permitted.

## Attribution policy

1. Keep upstream copyright and license notices when code is reused.
2. Record exact upstream repository, version/commit, license, modifications, and local file paths.
3. Do not combine incompatible licenses or imply third-party work is our original work.
4. Do not redistribute non-commercial datasets in a commercial product without permission.
5. Give users a way to inspect source URLs for research results.
6. Remove or disable a connector when its source disallows the intended use.

If you believe an attribution is incomplete, please open an issue with the relevant project and file path.
