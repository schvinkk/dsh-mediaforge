# Platform output contracts

MediaForge defines editorial output structures for seven channels with **two generation modes**:

- **本地规则适配（免 AI，`mode: "local"`）**: deterministic offline formatting from the saved draft (model `local-adapter-v1`), zero AI requests, keeps source links.
- **AI 适配（`mode: "ai"`, default）**: asks the configured provider to reshape the draft for the platform (model recorded as returned by provider).

These profiles describe the shape of a draft, not verified current character limits, image dimensions, algorithmic preferences or official API capabilities.

| Platform | Current output contract | Current status |
|---|---|---|
| WeChat Official Accounts | Title options, summary, lead, sectioned long-form article, conclusion and source list | AI Markdown variant + local rule variant; conservative inline-styled HTML export |
| Xiaohongshu | Cover-title options, hook, short paragraphs, 5–8 card/page script, interaction prompt and tags | AI Markdown variant + local rule variant |
| Douyin | Opening hook, storyboard/card sequence, visual directions, captions/voiceover, post copy and tags | AI Markdown variant + local rule variant (storyboard page numbers capped to fit the 5-row table) |
| Weibo | Main short copy, supporting information, optional topic tags and source links | AI Markdown variant + local rule variant |
| Baijiahao | Headline options, lead, structured article, context and source list | AI Markdown variant + local rule variant |
| Zhihu | Question-led introduction, concise answer, layered reasoning, examples/evidence, limitations and references | AI Markdown variant + local rule variant |
| Toutiao | Headline options, lead, structured article, context and source notes | AI Markdown variant + local rule variant |

## Generation behavior

- Each variant is generated from a saved source-grounded draft plus its research brief (AI mode) or the draft's title/body/meta/source links (local mode).
- Local mode is deterministic and never calls the AI provider. AI mode returns HTTP 503 `AI provider is not configured` when no provider is configured; the UI shows a Chinese guide to 设置 → AI 模型.
- Invalid `mode` values return HTTP 400. `offline` and `rule` are accepted as aliases for `local`.
- Variants are stored separately from the canonical draft; the original draft is not overwritten.
- The UI previews, copies and downloads each variant as Markdown. A conservative inline-styled HTML export is available for WeChat drafts/variants; theme selection and validation inside the official WeChat editor remain pending. Image assets, Xiaohongshu card files and platform upload packages are not yet produced.
- No platform is automatically published to. The user remains responsible for review and manual publishing. The 发布助手 panel provides platform creator-center links, a per-platform checklist (`GET /api/publishing/checklist?format=json`), copy/download actions and a manual "已发布" marker.

## Validation required before claiming native formatting

Before a platform renderer is marked production-ready, add:
1. Current official documentation and exact format constraints, with checked date and source URL.
2. Golden test fixtures for titles, headings, links, images, lists, hashtags and long text.
3. Preview snapshots or browser-level tests.
4. Export artifact tests and a manual review on the target platform.
5. A documented API/authorization decision if direct publishing is ever added.

Platform rules change. Do not hard-code a character limit or image dimension based only on an old blog post or another creator's template.