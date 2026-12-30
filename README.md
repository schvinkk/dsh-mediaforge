# DSH MediaForge

> **AI-powered multi-platform creator intelligence, research, writing and publishing workspace.**  
> **AI 全平台自媒体情报、选题、创作与排版工作台。**

[简体中文](#中文) · [English](#english) · [Roadmap](docs/ROADMAP.md) · [Architecture](docs/ARCHITECTURE.md) · [Credits](CREDITS.md) · [Publishing](docs/PUBLISHING.md) · [Open-source research](docs/OPEN_SOURCE_RESEARCH.md) · [Platform outputs](docs/PLATFORM_OUTPUTS.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [API reference](docs/API.md) · [Platform integration research](docs/PLATFORM_INTEGRATION_RESEARCH.md)

**Status: early development / creator workflow MVP.** This repository is being built as a real, independently runnable product. Features are marked by their actual implementation status; planned integrations are not presented as working features.

![DSH MediaForge 横幅](docs/assets/banner.png)

### 界面实拍

| 总览 · 热点 → 选题 → 创作 → 排版 → 复盘 | 热点雷达 · 22 个公开源模板 |
| --- | --- |
| ![总览](docs/assets/overview.png) | ![热点雷达](docs/assets/radar.png) |
| **AI 创作 · 草稿与写作助手** | **核心闭环** |
| ![AI 创作](docs/assets/editor.png) | 热点发现 → 账号画像 → 选题研究 → AI 创作 → 多平台排版 → 内容日历 → 内容诊断 → 发布复盘 |

<sub>真实运行界面截图（v0.4.2 本地服务，品牌名「小K自媒体工坊 · 创作者情报工作台」）。</sub>

## 中文

### 项目是什么

DSH MediaForge 面向自媒体作者、内容团队和独立创作者，目标是把「发现值得写的内容」到「完成多平台发布准备」串成一个可追溯、可复用的工作流：

1. **热点发现**：聚合公开热榜、RSS/Atom、新闻站点、官方公告和开源项目动态。
2. **账号画像**：从作者主动导入的历史文章中提取赛道、受众、主题、表达风格和内容边界。
3. **选题判断**：结合热点时效、跨来源出现情况、账号匹配度、竞争程度和证据质量，给出可解释的选题建议。
4. **深度研究**：保存原始链接、发布时间、抓取时间和关键证据；可主动调用 AI 整理主张、支持/反向摘录与待确认问题，并对引用进行本地逐字校验；分析结果保存在本地历史记录中，可追溯模型和时间，并导出 Markdown 报告；这不是事实核验，仍需打开原文人工核对。
5. **AI 创作**：生成文章草稿和平台专属版本；可选引用已保存的证据分析，强调来源冲突、待核实项和原文链接，不把 AI 摘录判断当作事实核验。
6. **多平台排版**：面向微信公众号、抖音图文、小红书、微博、百度百家号、知乎、今日头条等输出适配内容。
7. **发布准备与复盘**：优先使用平台官方接口；无官方或获准接口时提供复制、导出和人工发布流程，并记录作者提供的表现数据。

本项目不承诺“保证爆款”或“保证进入流量池”。它通过时效、相关性、可信来源、差异化表达和数据反馈，帮助作者提高内容决策质量。

### 产品形态

- **独立 Web App**：可本地运行，也可部署到自己的服务器。
- **Universal Skill**：平台无关的标准 Skill 核心，可被支持 Skill/指令文件的 AI 客户端使用；提供客户端适配说明，但不依赖任何单一模型或平台。
- **DSH 插件**：作为 DSH 生态的一个可选入口，调用同一核心能力；不是通用 Skill 的前提。
- **网站板块入口**：已集成到「小K的小匣子」主站 `/mediaforge/`，由 Cloudflare Worker 提供同域入口与静态资源代理，Supabase Edge Function `mediaforge-api` 处理 API，Supabase Postgres 保存账号隔离的数据；使用主站账号凭据，不再设置第二套工作台密码。托管版已部署微信公众号直连 API 和抖音 OAuth/图文投稿路由；真实平台调用仍需配置抖音开放平台应用，并使用获准的公众号/抖音测试账号验收。

### 当前开发原则

- 先做独立产品，后做网站接入。
- 先建立可测试的核心数据模型与工作流，再增加平台连接器。
- 公开数据源优先；遵守 robots、平台服务条款、速率限制、版权和隐私要求。
- 不绕过登录、验证码、付费墙或访问控制；不把未经授权的自动发布作为默认能力。
- 第三方项目只在许可证允许的范围内复用代码/数据；所有借鉴、依赖、数据集和适配器在 [CREDITS.md](CREDITS.md) 明确署名。
- AI 输出必须保留来源，标注不确定性，不编造热度、阅读量或事实。

### 当前已实现（以代码和测试为准）

- RSS 2.0 / Atom feed 解析与标准化；支持 OPML 来源批量导入/导出，便于与阅读器和其他聚合工具交换订阅源。
- URL canonicalization：移除常见追踪参数并按规范 URL 合并重复内容，同时保留每个 RSS 来源各自的标题、摘要、作者和时间信息，供后续证据链使用。
- SQLite 本地持久化：来源元数据、采集内容、账号画像、作者历史文章、选题候选及其多来源证据关联。
- HTTP API：来源管理（启用/停用、OPML 导入导出）、单源/批量同步、内容搜索、账号画像、文章导入/导出、选题生命周期、研究简报、AI 草稿、平台版本和本地内容日历（时区感知排期、平台/状态筛选、选题关联、人工状态记录和 .ics 日历导出）。
- Web 工作台：动态仪表盘、采集内容搜索；添加 RSS/Atom 来源、手动同步、查看采集结果、编辑账号画像、导入 TXT/Markdown/HTML 历史文章，并支持 JSON 备份导入/导出往返、查看文章/段落/句长分布、段落结构、第一/二人称与互动线索、平台构成等可复算写作风格指标，并可主动调用 AI 结合指标生成画像建议（需人工应用）、生成标题相似度聚类选题、导出来源可追溯的 Markdown 研究简报。
- Python wheel：包含核心服务和打包后的 Web 静态资源，可通过 `pip install .` 安装。
- 可选 MCP stdio 服务：安装 `pip install ".[mcp]"`（Python 3.11+）后，Claude、Cursor、VS Code 等支持本地 MCP 的宿主可调用 MediaForge 工具；不依赖 DSH。
- AI 写作：首个 OpenAI-compatible Chat Completions 客户端，基于研究简报、可编辑账号画像和聚合写作风格指标生成可追溯草稿；可选纳入同一选题已保存的 AI 证据分析，保留冲突与待核实项，并在草稿中记录所使用的分析版本；
- 内容诊断：可在 Web 工作台粘贴标题、正文和来源链接，获得可解释的编辑质量提示。
- 平台接入能力目录：展示七个平台的授权、作品读取、数据分析和发布接口调研状态。托管版已实现微信公众号 AppID/AppSecret 直连、令牌刷新、封面/正文图片上传、草稿创建、明确确认后的发布提交、发布状态查询和 Data Cube 统计；已实现抖音官方 OAuth、基础资料读取、图片上传和明确确认后的图文投稿。抖音连接需要配置 Client Key/Secret、回调 URI 与 `user_info,video.create` scope；视频发布和抖音数据分析尚未实现。小红书、微博、知乎、今日头条、百家号仍未接入自动授权/发布。
- 账号安全底座：已实现 AES-256-GCM 令牌与 AppSecret 加密存储；加密密钥由数据库内 Supabase Vault 生成并保管，Edge Function 通过仅授予 `service_role` 的 RPC 获取，不要求把加密密钥写入源码或浏览器。OAuth state 为短时、单次使用并以哈希保存；账号元数据列表和本地令牌清除已接入。
- 本地独立服务与网站托管版状态分开管理。网站版只使用主站账号登录，不收集微信或抖音平台登录密码；微信公众号使用 AppID/AppSecret 官方 API 方式，抖音使用官方 OAuth 用户授权。
- 其他平台 OAuth 授权、数据读取和发布连接器仍按平台逐个开发。
- 支持手动编辑、保存、修订历史和 Markdown 下载；AI 密钥只从环境变量读取，草稿不会自动发布。
- 平台版本：为微信公众号、小红书、抖音、微博、百家号、知乎和今日头条定义输出契约，并可调用 AI 生成各平台独立版本；当前可下载 Markdown 版本，并提供基础微信公众号 HTML 导出。公众号草稿/发布接口需要账号主体、认证状态和微信接口权限；抖音图文投稿需要应用权限及用户 `video.create` 授权，投稿审核期间仅自己可见。
- 基础安全措施：RSS 抓取仅允许 HTTP(S) 默认端口；检查全部 DNS 应答并将实际 socket 固定到已验证的公网 IP，防止 DNS 重绑定；禁用环境代理；重定向重新校验；限制响应大小、超时和每主机速率。HTTP API 增加本地 Host/Origin 校验；非 loopback 绑定必须配置 Bearer Token。
- GitHub Actions：Python 3.10–3.13 编译和单元测试矩阵；已验证的 CI 运行记录以仓库 Actions 页面为准。

**0.4.3 全链路真实可用性修复（以代码和测试为准）**：

- 中文界面错误统一转成中文提示（保留原始错误细节）；修复 AI 未配置等校验误伤其他错误文案。
- 草稿保存按钮改走统一 API 客户端，保存后刷新草稿库并弹出 toast；平台版本生成失败在当前面板 + toast 明确提示。
- 开头/钩子生成 prompt 改为直接输出 Markdown，并兼容旧版 JSON 数组响应归一化为「开头方案 N」；本地与 Edge 同步。
- 草稿 Markdown 导出若正文首行不是标题则自动补 `# 标题`，本地下载带 `Content-Disposition`；本地与 Edge 同步。

**0.4.1 托管形态对齐（历史版本）**：

- **托管 Edge 与本地能力对齐**：网站托管版 `mediaforge-api` 补齐总览、22 个源模板、选题详情、条目录转化为选题、AI 草稿助手（标题/钩子/大纲/润色/精简/扩写）、近期排期、发布前检查清单（Markdown）、全库 JSON 备份、草稿与平台版本导出（Markdown / 微信公众号 HTML）等接口，并修复非法参数 500 与微信 HTML 转义问题。
- **托管前端可用性**：修复 iframe 嵌入时账号密钥未注入 API 请求的问题；备份、研究简报、检查清单、微信 HTML 等下载链接统一走带鉴权的 Blob 下载；健康状态区分云端/本地。
- **测试**：新增托管 Edge 契约 harness（48 项断言）与 Python 契约/一致性测试，全量 172 项通过。

**0.4.0 深度优化重做（工作台 2.0，以代码和测试为准）**：

- **10 视图 SPA 工作台**：总览 / 热点雷达 / 账号画像 / 选题研究 / AI 创作 / 多平台排版 / 内容日历 / 内容诊断 / 发布与复盘 / 设置；侧栏 + 顶栏导航、hash 深链、响应式三档断点、浅色/深色自适应，兼容宿主嵌入与移动端。
- **总览仪表盘**：KPI、近 14 天采集趋势图、内容流水线、近期排期、热线选题、最新采集与活跃来源。
- **热点雷达 2.0**：22 个公开 RSS/Atom 源模板分 4 类一键订阅；条目支持来源筛选、分页加载，可一键「转为选题」。
- **选题研究 2.0**：排序、证据数标签、详情抽屉（评分拆解、证据来源、生成草稿、下载简报、复制标题）。
- **AI 写作助手**：标题建议一键应用；写开头钩子 / 列大纲 / 润色 / 精简 / 扩写，支持插入或替换并自动保存修订（未配置 AI 时给出中文配置指引）。
- **多平台排版工坊**：草稿 × 7 平台生成版本、字数统计、Markdown / 微信 HTML 导出、复制、发布检查清单联动。
- **内容日历月视图**：42 格月历、平台色点、点击日期回填表单。
- **新增接口与 MCP 工具**：`/api/overview`、`/api/sources/templates`、`/api/calendar/upcoming`、`/api/topics/{id}`、`/api/items/{id}/topic`、`/api/drafts/{id}/compose`、`/api/backup`，以及 `get_overview` / `create_topic_from_item` / `compose_draft`。

**尚未实现/待验收**：小红书、微博、知乎、百家号、今日头条的官方账号连接与自动发布；抖音视频发布、抖音数据分析与投稿状态回查；公众号远端历史草稿读取；平台账号权限、真实上传和真实发布的端到端测试（当前没有已连接社交账号，需配置抖音应用并使用获准测试账号）；更深入的语义画像与风格建模、跨来源事实核验、非 OpenAI-compatible 的专有模型适配器、更完整的 WeChat HTML 主题和图卡/图片文件导出、Skill 与 Web App 的双向工具调用、PyPI 正式上传尚待一次性配置 PyPI Trusted Publisher（GitHub Release `v0.4.0` / `v0.4.1` / `v0.4.3` 已发布，PyPI 尚未发布）；预构建 Docker 镜像。当前选题引擎使用标题相似度规则聚类、关键词匹配和发布时间排序；它不是 AI 语义分析，类似报道也不等于事实已交叉验证，更不代表流量预测。独立本地 Python 服务仍是单用户模式；网站托管版使用主站账号凭据和服务端 account_id 隔离。

### 快速开始

当前仓库包含可运行的创作者工作流 MVP。运行本地服务：

```bash
git clone https://github.com/schvinkk/dsh-mediaforge.git
cd dsh-mediaforge
python -m mediaforge
```

也可以在仓库目录中安装本地 Python 包：

```bash
python -m pip install .
mediaforge
```

当前源码版本为 0.4.3（全链路真实可用性修复）。CI 会构建 wheel 并检查安装后的资源路径；推送匹配版本的 vMAJOR.MINOR.PATCH 标签后，发布工作流会运行完整测试、构建 wheel/sdist/Universal Skill ZIP、尝试用 PyPI Trusted Publishing 发布 Python 包并创建 GitHub Release。PyPI 首次发布前，需按 [发布指南](docs/PUBLISHING.md) 完成一次 PyPI Trusted Publisher 配置；GitHub Release 不依赖 PyPI 配置，可独立完成。

默认访问 `http://127.0.0.1:8765`。数据默认保存在用户目录 `~/.dsh-mediaforge/mediaforge.sqlite3`，可通过 `MEDIAFORGE_DATA_DIR` 或 `MEDIAFORGE_DB` 指定其他路径。

添加公开 RSS/Atom 地址后，可在工作台点击「同步」或「同步全部来源」。也可调用：

- `GET /api/health` / `GET /api/dashboard/summary`
- `GET /api/sources` / `POST /api/sources/import-opml` / `GET /api/sources/export-opml`
- `POST /api/sources`，JSON: `{"name":"Example","url":"https://example.org/feed.xml"}`
- `POST /api/sources/{id}/sync`
- `POST /api/sources/sync`
- `GET /api/items?limit=50&offset=0&q=keyword`
- `GET /api/profile` / `PUT /api/profile`
- `POST /api/articles/import` / `GET /api/articles` / `GET /api/articles/export?format=json|markdown`
- `GET /api/profile/analysis` / `POST /api/profile/analyze`
- `POST /api/topics/generate` / `GET /api/topics?status=saved` / `PUT /api/topics/{id}`
- `GET /api/platforms` / `GET /api/ai/status` / `GET /api/accounts`
- `POST /api/accounts/douyin/oauth/start` / `GET /oauth/douyin/callback`
- `POST /api/accounts/wechat/connect`（AppID/AppSecret 直连；AppSecret 加密保存）
- `POST /api/accounts/{id}/wechat/covers` / `POST /api/accounts/{id}/wechat/images`
- `POST /api/accounts/{id}/wechat/drafts` / `GET /api/accounts/{id}/wechat/drafts`
- `POST /api/accounts/{id}/wechat/publish` / `POST /api/accounts/{id}/wechat/publish-status`
- `GET /api/accounts/{id}/wechat/analytics`（新版官方统计接口；认证企业账号权限受限，支持阅读、分享、账号概况与单篇详情）
- `POST /api/analytics/import` / `GET /api/analytics` / `GET /api/analytics/performance`（跨平台统一指标归档与同口径表现分析；支持创作者中心导出的 JSON 数据，不跨平台混算，也不把账号级指标错误归因到作品）
- `POST /api/accounts/{id}/douyin/images` / `POST /api/accounts/{id}/douyin/publish-image-text`
- `GET /api/accounts/{id}/publications` / `POST /api/accounts/{id}/publications/{submission_id}/resolve`（仅在人工确认平台中不存在该投稿后解锁重试）
- `POST /api/accounts/{id}/refresh` / `DELETE /api/accounts/{id}`（手动刷新或清除本地令牌；不代表远端平台撤销授权）
- `POST /api/drafts/generate` / `PUT /api/drafts/{id}`
- `POST /api/drafts/{id}/variants` / `GET /api/drafts/{id}/variants` / `GET /api/drafts/{id}/revisions`
- `GET /api/drafts/{id}/export` / `GET /api/draft-variants/{id}/export?format=html`
- `GET /api/topics/{id}/brief?format=markdown`

Docker Compose 本地部署：

```bash
docker compose up --build
```

默认仅绑定本机 `127.0.0.1:8765`，数据持久化在 Docker volume。需要 AI 写作时，复制 `.env.example` 为 `.env` 并配置兼容接口的模型地址、模型名和 API Key；Key 只通过环境变量传入。默认只绑定本机。若确需绑定非 loopback 地址，必须设置强随机 `MEDIAFORGE_AUTH_TOKEN`，API 请求携带 `Authorization: Bearer <token>`；例如先设置 `MEDIAFORGE_HOST=0.0.0.0` 与 `MEDIAFORGE_AUTH_TOKEN`。这只增加 API bearer 校验，不代表具备多租户能力；当前 Web 工作台还没有令牌输入/会话管理界面，因此远程模式目前适合由带 Bearer Token 的 API 客户端调用，不应把它当作已完成远程登录的交互式 Web App。远程部署仍必须使用 HTTPS、反向代理访问控制和网络隔离。

MCP 安装见 [MCP 集成文档](docs/MCP_INTEGRATION.md)。详见 [AI 模型配置](docs/AI_PROVIDERS.md)、[docs/ROADMAP.md](docs/ROADMAP.md) 和 [开源项目调研记录](docs/OPEN_SOURCE_RESEARCH.md)。

### 目录结构

```
dsh-mediaforge/
├── mediaforge/             # Python 核心服务与领域逻辑
├── web/                    # 独立 Web 工作台
├── skills/mediaforge/      # 通用、平台无关 Skill
├── adapters/               # AI 客户端与 DSH 适配
├── config/                 # 数据源与平台能力声明
├── docs/                   # 架构、路线图、开发文档
├── tests/                  # 自动化测试
├── CREDITS.md              # 第三方项目、数据和许可署名
├── LICENSE
└── pyproject.toml
```

## English

DSH MediaForge is an open-source creator workflow workspace for trend discovery, audience-aware topic selection, source-grounded research, AI-assisted writing, and multi-platform formatting.

It is designed around a reusable core with four optional delivery surfaces: a standalone web app, a platform-agnostic Universal Skill, a DSH plugin adapter, and a future website module. The Universal Skill is **not tied to DSH, DeepSeek, or any single model vendor**. Client-specific adapters are optional.

The project is in early development. Consult the roadmap and verify feature status before relying on any integration. It does not guarantee virality or platform distribution.

## License

The original project code is licensed under MIT. Third-party code, datasets, trademarks, and platform APIs remain subject to their own licenses and terms. See [CREDITS.md](CREDITS.md) before redistributing bundled third-party material.
