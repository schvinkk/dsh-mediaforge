# Credits, Attributions and Third-Party Notices

DSH MediaForge is an independent project. We respect the work of open-source maintainers and will document inspirations, dependencies, adapters, datasets, and reused assets here.

**Important:** being listed as an inspiration does not mean its code or data has been copied or bundled. No third-party code is copied into the initial MVP unless a row below explicitly says so.

## Research references

| Project | Author / maintainer | What we study | License / reuse status |
|---|---|---|---|
| [TrendRadar](https://github.com/sansan0/TrendRadar) | sansan0 and contributors | Multi-source hot-list aggregation, RSS, trend history, AI filtering and source transparency | GPL-3.0. Studied as an architectural reference only; no code copied into this repository. Any future code reuse requires GPL compliance and explicit review. |
| [RSSHub](https://github.com/DIYgod/RSSHub) | DIYgod and contributors | RSS route ecosystem and feed normalization patterns | MIT. Reference only at this stage; no code copied. |
| [Doocs/md](https://github.com/doocs/md) | Doocs and contributors | Markdown-to-WeChat formatting and editor experience | Check upstream license and asset notices before any reuse; reference only at this stage. |
| [MediaCrawler](https://github.com/NanmiCoder/MediaCrawler) | NanmiCoder and contributors | Research into public social-content collection and platform-specific limitations | Review upstream license and each platform's terms before any reuse; reference only. |

## Runtime dependencies

No third-party runtime dependency is intentionally bundled in the initial standard-library MVP. As dependencies are added, this table will record package, version range, license, purpose, and upstream URL.

## Data sources

No external article text, platform content, or dataset is bundled by default. Source connectors must retain canonical URLs and timestamps, respect source terms, and store only what is permitted.

## Attribution policy

1. Keep upstream copyright and license notices when code is reused.
2. Record the exact upstream repository, version/commit, license, modifications, and local file paths.
3. Do not combine incompatible licenses or imply that third-party work is our original work.
4. Do not redistribute non-commercial datasets in a commercial product without permission.
5. Give users a way to inspect source URLs for research results.
6. Remove or disable a connector when its source disallows the intended use.

If you believe an attribution is incomplete, please open an issue with the relevant project and file path.
