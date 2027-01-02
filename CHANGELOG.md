# Changelog

## 0.7.1 — Phase 2：多源接入 + 来源健康度 + 可信平台规则

- **来源健康度**：`sources` 表增量迁移新增成功/失败时间、连续失败次数、HTTP 状态、延迟、抓取与失败计数、错误类型等指标；`GET /api/sources/health` 返回每个源的 `ok/degraded/failing/never_fetched` 判定与可执行建议；错误分类沿用 `dns/tls/http/timeout/auth/rate_limit/parse_error/route_not_found`。
- **人工导入连接器**：`POST /api/sources/import` 接受用户自行提交的条目，按规范化 URL 去重，标记 `provenance=manual_import`；单次最多 200 条，仅允许 http/https，拒绝项带原因，不静默丢弃。
- **RSSHub 适配**：源类型新增 `rsshub`（自建实例 `base_url` + 路由拼接），`manual` 类型不参与抓取；不内置任何第三方 RSSHub 域名；404 归类为 `route_not_found`。
- **平台规则注册表 v2**：规则带来源 URL、验证日期与可信分级；未取得官方文档数值的规则保持 `trusted=False` 且只产出 warning，可信规则超限才允许产出 error；回填微信公众号草稿接口（标题 ≤32、正文 <2 万字符）与抖音创建图文接口（单图 ≤20M、最多 30 张）的官方数值。
- **可信源目录报告**：`scripts/source_catalog_report.py` 统计模板数量、分类/语言/地区分布与近 30 天成功抓取的源，生成 `docs/SOURCE_CATALOG.md`，数字由脚本计算。
- **能力清单**：新增 `source_health`、`manual_import`、`rsshub_adapter`、`platform_rule_registry_v2` 四条目；版本 patch 到 `0.7.1`。新增离线测试覆盖健康判定、导入去重/拒绝、RSSHub 拼接与规则可信分级。

## 0.7.0 — 原生 DSH 组合包 + 本地服务自动启动

- **真正的 DSH 插件**：新增根 `package.json`（`@schvinkk/dsh-mediaforge`，`dsh.bundle.patch`、`dsh.client.platform=web`、`engines.dsh >=0.2.0 <0.5.0`）、`cordis.patch.yml`、`dsh-plugin/index.js`、`client.js`、`icon.svg`、`locale/zh.json`、`locale/en.json` 与 `scripts/verify-dsh-bundle.mjs`。
- **6 个模型工具**：`mediaforge_status`、`mediaforge_quick_create`、`mediaforge_diagnose`、`mediaforge_checklist`、`mediaforge_platforms`、`mediaforge_list_drafts`；默认本地规则 `mode=local`，未配置 AI 也能用；AI 模式未配置时返回明确中文指引。
- **装完即用**：插件加载时后台调用随包附带的 Python 3.10+ 核心启动本地服务（默认 `http://127.0.0.1:8765`，数据在 `~/.dsh-mediaforge/mediaforge.sqlite3`）；支持 `MEDIAFORGE_API_URL` / `MEDIAFORGE_AUTH_TOKEN` / `MEDIAFORGE_PORT` / `MEDIAFORGE_DB` / `MEDIAFORGE_PYTHON` / `MEDIAFORGE_DISABLE_AUTOSTART`。Python 缺失、端口占用、URL 非法均返回可操作中文提示，绝不让 DSH 崩溃。
- **DSH Web 面板**：侧栏「小K自媒体工坊」与插件详情页 Settings 展示服务状态、版本与工作台地址，每 10 秒自动刷新并支持一键打开工作台；`/api/health` 为回环来源的只读健康检查提供 CORS 白名单（其他跨站请求仍被 Host/Origin 校验拒绝，安全测试全部保留）。
- **零安装期脚本**：`package.json` 不含 `prepare` / `prepack` / `preinstall` / `install` / `postinstall`，`dsh plugin --profile web add github:schvinkk/dsh-mediaforge` 不需要 `allowBuilds`；npm pack 自动排除 `__pycache__`/`.pyc`。
- **测试与真机验证**：新增 `tests/dsh-plugin.test.mjs`（4 项：注册 6 工具与清理副作用、真实 Python 子进程自动启动 + 快速创作/草稿/体检/清单/平台端到端、离线降级、非法配置提示）；在 `@deepseek-ai/dsh@0.4.0-rc.2` + Node 24.24.0 + Chromium 1440×900 中验证安装、插件详情页 `Running`、面板「已连接 · 0.7.0」、自动启动与 0 页面错误。
- 新增 `docs/DSH_PLUGIN.md`、`docs/assets/dsh-plugin-panel.png`，更新 README / `adapters/README.md`；版本同步到 `0.7.0`。
- **验证**：Python 195 passed / 1 skipped / 37 subtests passed；DSH 插件测试 4 passed；hosted Edge harness 49 checks；`npm run verify:bundle` 通过。

## 0.6.1 — ContentKit 本地稿准确性与界面一致性打磨

- **标题数量不再虚标**：本地 ContentKit 的标题候选（如「N 个能马上用的小方法」）现在严格按用户在素材里实际提供的要点数量计算（3–6 条），不再出现「只写了 4 条素材却宣称 6 个方法」的不一致。
- **钩子标点去重**：内容想法本身以问号/感叹号结尾时，生成的「你是不是也遇到过：…？」不再出现「？？」重复标点。
- **界面版本统一**：快速创作页底部版本从 `v0.5` 更新为 `v0.6.1` 系列，与管理端/健康检查/文档保持一致；`web/` 与 `mediaforge/web/` 静态资源仍逐字节一致。
- 同步升级到 `0.6.1`：本地服务与托管 Edge 的 `/api/health` 版本号、Python wheel 元数据与测试契约一致。

## 0.6.0 — 快速创作 ContentKit + 视觉素材包 + 全平台本地版

把「有个想法但不知道怎么落笔」做成普通创作者能直接走通的一步：一句话 + 几行素材，生成一整套可编辑、可导出、可发布的内容包；不接 AI 也完整可用，配置模型后可切 AI 深度成稿。

### 快速创作 ContentKit

- 新增「快速创作」视图（侧栏第 2 项、总览首屏主按钮、移动端文字导航同步加入）：3 步表单——写一句想法（或从选题库选已有选题）→ 贴 3–5 行素材 → 选平台、内容目标（干货教程 / 观点评论 / 经验复盘 / 清单盘点）、语气与生成方式。
- 新增 `POST /api/quick-create`：本地模式不调用 AI、不上传素材，返回并保存结构化内容包：5 个标题候选、封面标题、3 个开头钩子、结构化提纲、完整可编辑初稿（`model=local-content-kit-v1`）、摘要、图卡要点、话题标签、结尾互动、首评和平台发布提醒；同时把主要平台版本存为草稿版本（`model=local-adapter-v1`）。
- AI 模式复用已配置的任意 OpenAI 兼容接口（含站点中转站）：同一内容包结构改为模型成稿 + 平台适配，未配置时 API 返回 503 中文引导，前端默认锁定本地模式并明确提示。
- 新增手动灵感选题：直接使用「快速创作」会创建一个内部「我的灵感（手动输入）」选题（复用既有选题/证据/草稿/日历链路，不出现在订阅源列表、不参与 RSS 抓取、不会污染热点雷达）；选择已有选题时自动带入标题和证据摘要。
- 本地内容包会清洗用户输入（一行一条、去列表符号、超长段落按句拆分、截断到 8 条），并按内容目标分配章节、把第一条素材作为导语且不重复；无素材时给出诚实的可填写写作骨架，不编造经历或数据。标题生成会去掉「为什么/如何…？」疑问外壳，避免「…？：6 个方法」这类别扭标题。
- 快速创作结果支持：在写稿台打开、复制标题/正文/封面标题/摘要/首评、加入内容日历（自动带入标题、草稿、选题、平台和明天 20:00 的建议时间）、跳到多平台排版（自动选中这份草稿和目标平台）和发布助手（自动带入草稿与平台）。

### 封面与图卡素材（本地 SVG）

- 新增 `mediaforge/visual_assets.py` 和 4 套暖色编辑部主题：森林纸感（米白/墨绿/番茄红/向日葵黄）、海盐清爽、落日暖橘、墨纸极简；不使用紫蓝 AI 渐变。
- 新增 `GET /api/drafts/{id}/visuals?platform=&theme=`：按草稿标题与正文要点本地生成 SVG 封面（小红书/抖音 1080×1440、微信 1080×460、其余 1080×1080）和 3–6 张 1080×1440 / 1080×1080 图卡，支持实时切换主题并在页面内预览。
- 新增 `GET /api/drafts/{id}/asset-pack?platform=&theme=`：打包 ZIP 发布素材包，内含 `README.txt`、可编辑的 `01-文案-{platform}.md` 与纯文本 `.txt`、`02-发布检查清单.md`、`03-视觉图卡/封面.svg` 与 `图卡-01.svg...`、`metadata.json`（标题、平台、主题、草稿 ID、来源链接、生成时间）。
- 快速创作结果页和「多平台排版」都提供素材包下载入口；多平台排版新增主题选择、当前平台素材包下载、以及「一键生成 7 平台本地版」（`POST /api/drafts/{id}/variants/bulk`，免 AI，生成后逐平台折叠查看、复制和下载 Markdown）。

### 界面与可访问性

- 快速创作使用暖纸编辑部延伸样式：三步骤卡片、平台/目标选项卡片、结果分栏（标题候选 / 封面与钩子、完整初稿、摘要与图卡要点、标签与首评、视觉预览），桌面四列图卡，≤980px 两列，≤480px 单列；与既有移动端文字导航兼容，390px / 768px 无横向溢出。
- 新增 `docs/CONTENT_KIT.md` 使用指南；`README.md`、`docs/API.md`、`docs/ROADMAP.md` 更新到 0.6.0。
- 测试新增 `tests/test_v060.py`（12 项）：ContentKit 结构/去重/无素材/单词条/疑问标题/AI 合并、视觉尺寸/ZIP 素材包、快速创作本地/已有选题/校验/AI 未配置 503/AI 成功链路、7 平台批量版本。Python 全量 195 passed / 1 skipped / 37 subtests passed；hosted Edge harness 49 checks。

## 0.5.1 — 本地出稿更干净 + 手机导航可用

针对 v0.5.0 真实浏览器全链路走查中发现的细节问题做补丁打磨：

### 本地免 AI 稿件质量

- 重写本地提纲正文：开头、正文素材、结尾三节可以直接改写或复制，不再是一整页 `[场景]/[问题]/______` 填空题；写作提示、核对清单、RSS 原文证据单独放在适配器会跳过的章节。
- 清洗 RSS 摘要：去掉 HTML 标签、实体、链接、推广尾句与截断残留；检查摘要与标题是否相关，关联弱时明确提示「以原文为准」，不把无关的站点动态当成文章事实。
- 重写 `local_writer.py` 的 Markdown 解析：本地平台适配只抽取正文要点，不再把 `> 本地写作提纲` 引用、核对清单、参考链接行、表格/分隔线当作正文。
- 小红书本地适配改为纯文本友好格式（封面标题 / 开头钩子 / 正文短段落 / 连续编号图卡脚本 / 结尾互动 / 话题标签 / 参考来源），去掉 `#`/`**`/`##` 标记与 `[待补充]`、`[待核实]`、`[数字/日期` 等脚手架占位；标题/正文裁切按标点与词边界截断，不把英文单词切成两半；图卡页码连续不跳号。
- 微信公众号本地适配遇到本地提纲草稿时输出干净文章（去掉提纲引用、清单与提示）；知乎、百家号/今日头条本地适配去掉 `[待补充]` 占位。
- 保留来源列表与证据链接；新增回归测试 `test_local_outline_then_local_variant_is_copy_ready` 与 `test_local_outline_cleans_rss_html_and_unrelated_summary`。

### 手机与平板独立模式

- 独立运行（非嵌入主站）在 ≤820px 宽度下隐藏 72px 图标侧栏，改为顶栏下方可横向滑动的文字标签导航（当前项高亮），主内容不再被挤窄，标题字号自适应。
- 嵌入主站（`html.mf-embed`）的既有样式不受影响。

### 文档与测试

- 对齐 `docs/API.md` 与 `docs/AI_PROVIDERS.md` 中的真实 AI 设置契约：`source` 为 `local_settings`（非 `local_file`）、GET/PUT/DELETE 返回 `{settings, notice}`、字段与 `clear_api_key` 行为、预设不持久化、测试连接 `max_tokens=16`。
- Python 全量 183 passed / 1 skipped / 37 subtests passed；hosted Edge harness 49 checks。

## 0.5.0 — 创作者编辑部（Editorial Studio）

面向普通自媒体博主的一次完整重做：更少按钮、更清楚的下一步、**不接 AI 也能走通全流程**，同时把 AI 接入（含中转站）做成普通人能操作的表单。

### 界面与体验

- 全新暖纸编辑部视觉：`#f7f0e1` 纸底 + 墨绿 `#1f5c46` + 番茄红 + 向日葵黄，替换旧版深色/科技蓝紫风格；10 个视图统一侧栏与顶栏，响应式三档断点，修复初始 hash 与页面内锚点同名导致的滚动错位、吸顶栏透字与锚点遮挡问题。
- 总览新手四步清单：选赛道 → 收热点 → 写本地提纲 → 适配并检查发布，直接显示完成进度并可点击跳转。
- 选题卡片大瘦身：每条选题从 13+ 个按钮改为「先写本地提纲（免 AI）」「AI 写稿」「查看详情」「更多操作 ▾」4 个主操作，其余操作收进折叠区。
- 设置页新增备份与导出说明（完整 JSON / OPML / ICS 三份文件各管什么），模板源地址单行省略，全站统一中文错误与 toast 反馈。

### 账号画像与热点雷达

- 账号画像新增 `track_key`、`primary_platform`、`platforms`、`goals` 字段并自动迁移旧数据库；新增 12 个赛道卡片（AI 工具与效率、科技与商业、产品与运营、开发与技术、财经与职场、教育学习、健康与心理、生活方式、亲子与家庭、影视与体育、设计·数码·摄影、汽车与出行），点击自动预填受众、语气、关键词、排除词、内容目标和主发平台。
- 公开 RSS/Atom 源模板从 22 个 / 4 类扩展到 51 个 / 9 类（唯一 URL 校验），支持分类浏览、搜索与一键批量订阅；同步到托管 Edge `SOURCE_TEMPLATES`，两端保持一致。

### 免 AI 与 AI 能力

- 新增 `POST /api/topics/{id}/outline`：本地生成结构化提纲并保存为草稿（`model=local-outline-v1`），带来源链接、`[待补充]` / `[待核实]` 占位与画像信息，不依赖 AI。
- `POST /api/drafts/{id}/variants` 新增 `mode: "local"`（兼容 `offline` / `rule`）：确定性 7 平台规则适配（`model=local-adapter-v1`），保留来源链接；AI 模式未配置时返回 503 与中文配置引导。
- 新增本机 AI 设置：`GET/PUT/DELETE /api/ai/settings`、`POST /api/ai/settings/test`；8 个预设（DeepSeek、通义千问、智谱、Kimi、硅基流动、OpenAI、OpenRouter、自定义/中转站）；Key 原子写入数据库同目录 `ai_settings.json`（0600）且接口不回显、不进入备份；支持未保存表单直接测试、真实请求校验、清除 Key；环境变量优先并返回 `env_locked`（409 提示）。
- `/api/ai/status` 增加 `source` / `env_locked` / `presets` / `credential_storage`，本机设置时返回 `local_file_0600`。

### 发布助手

- 新增 `GET /api/publishing/checklist?platform=&format=json`（保留 Markdown 输出），返回平台标签、标题、步骤列表与说明。
- 工作台新增发布助手：选择草稿与平台、预览平台版本、查看/复制/下载检查清单、7 个平台创作中心入口、复制正文并手动标记已发布。
- 修复抖音分镜表格结尾页码（超出 5 个分镜时使用 `min(len(points),5)+2`）。

### 测试与文档

- 新增 `tests/test_v050.py`（9 个测试方法）覆盖目录、画像迁移、AI 设置生命周期、环境变量优先、本地提纲、本地平台版本与 JSON 检查清单。
- Python 全量 181 passed / 1 skipped / 37 subtests；托管 Edge 契约 harness 49 项通过；更新版本号、模板数量与 `web/` 镜像断言。
- 重写 README 中英文简介，重做横幅与 9 张界面实拍截图（演示数据）；同步 `docs/API.md`、`docs/AI_PROVIDERS.md`、`docs/PUBLISHING.md`、`docs/ROADMAP.md`、`docs/PLATFORM_OUTPUTS.md`。

## 0.4.3 — 新手引导与 AI 配置可视化

### Web 工作台

- 总览新增「新手起步 · 5 步跑通自媒体工作流」清单：配置 AI 模型 → 添加热点来源 → 填写账号画像 → 生成选题 → 写出草稿，实时显示完成进度，每一步可点击直达对应页面；全部完成后自动隐藏，不再干扰日常使用。
- 「AI 创作」在未配置模型时显示说明横幅，明确告知不配置 AI 也能使用本地采集 / 选题 / 排版 / 日历功能，并提供「查看配置方法」入口。
- 设置页新增「测试 AI 连接」按钮与中文状态反馈，补充本地配置环境变量与常见 OpenAI 兼容服务的说明。
- 修复直接打开 `#overview` 时吸顶栏遮挡首页主标题的问题（移除与视图路由冲突的重复锚点，并为所有锚点跳转增加 `scroll-margin-top`）。
- 新增 AI 通道列表告警仅对不可用通道显示，避免向普通用户暴露探测噪音。

### 测试

- Python 全量测试与托管 Edge harness 通过；`web/` 与 `mediaforge/web/` 资源镜像保持一致。


## 0.4.3 — 全链路真实可用性修复

### 本地服务 / AI 写作

- 中文界面错误统一经 `mfFriendlyError` 转为中文提示并保留 `rawMessage`；收紧 `/AI provider is not configured/i` 匹配，避免误伤账号加密等其他错误提示。
- 「开头/钩子」生成 prompt 改为直接要求 Markdown 输出，并新增 `_normalize_hook_output` 兼容旧模型返回的 JSON 数组，统一转成 `### 开头方案 N`；托管 Edge 版 `normalizeHookOutput` 同步实现。
- 草稿 Markdown 导出 `/api/drafts/{id}/export`：正文首行非标题时自动前置 `# {title}`，本地响应附 `Content-Disposition`；托管 Edge 同步。

### Web 工作台

- 草稿保存按钮改用统一 `api()` 客户端（此前裸 fetch 丢失错误处理与刷新）：保存成功后同步当前草稿并 `toast`，同时刷新草稿库。
- 生成平台版本失败时写入当前可见面板并 `toast`，不再写入隐藏的 `#topic-message`。

### 测试

- 更新 Python API / v0.4.0 回归断言，覆盖 JSON 数组与直接 Markdown 两种 hook 输出。
- Python 172 项通过（skipped=1）；托管 Edge harness 48 项通过；`deno check` 与 `node --check web/app.js` 通过；`web/` 与 `mediaforge/web/` 资源一致性校验通过。
- Playwright 真实 UI 全链路审计通过（来源校验、模板库、条目转选题、研究方向分析/历史/下载、证据草稿、编辑保存、6 个 compose 动作、7 平台版本、微信 HTML/清单下载、日历/ICS、诊断、画像导入/AI 分析/保存/导出、分析导入/表现、集成卡片、备份、移动端），控制台错误与非预期 API 错误均为 0；MCP 测试在 `mcp>=2.4.1` 环境中通过。

All notable changes to DSH MediaForge are documented here. This project is in early development; entries describe repository functionality, not a stable production release.

## 0.4.1 — 托管形态（Cloudflare Worker + Supabase Edge）全面对齐

### 托管 Edge Function（`supabase/functions/mediaforge-api/index.ts`）

- 托管 API 补齐到与本地 0.4.0 服务同一套能力（capabilities 23 项）：`/api/overview`（KPI、14 天采集趋势、流水线、近期排期、热线选题、最新采集、活跃来源）、`/api/sources/templates`（22 个源模板 / 4 大类，与本地 catalog 逐条一致）、`/api/calendar/upcoming`、`/api/backup`（13 张业务表 JSON 备份 + attachment 下载头，不导出账号/凭据表）、`/api/topics/{id}` 详情与证据、`/api/items/{id}/topic`（转为选题，含账号画像排除词校验与幂等）、`/api/drafts/{id}/compose`（标题建议 / 钩子 / 大纲 / 润色 / 精简 / 扩写）、`/api/drafts/{id}/export?format=html`、`/api/draft-variants/{id}/export?format=html`（仅微信公众号允许 HTML）。
- `/api/items` 支持关键词 `q`、来源 `source_id`、分页 `limit`/`offset`，返回 `{items, count, limit, offset}`；非法 `source_id`、非法日期、非法 `days` 均返回 400，不再 500。
- 微信公众号 HTML 导出补齐安全转义（`<script>` 等标签转义、拒绝 `javascript:` 链接）与完整 Markdown 渲染（标题、列表、引用、代码块、链接、粗斜体、分割线）。
- 发布前检查清单 `GET /api/publishing/checklist?platform=` 返回与本地一致的 Markdown 文本（通用步骤 + 7 平台专属步骤）。
- `/api/health` 版本号 0.4.1，能力列表与本地完全对应（`supabase_persistence` / `free_ai_gateway`）。

### Web 工作台（托管模式）

- 修复 iframe 嵌入场景下宿主通过 `postMessage` 下发账号密钥、但 localStorage 尚无值时 API 请求不带 `Authorization` 的隐患。
- 下载拦截：同源 `/api/*`、`/mediaforge/api/*` 导出链接统一经带鉴权的 `fetch` 取 Blob 后触发本地下载，沿用 `Content-Disposition` 文件名，导出过程中显示「正在导出…」状态与失败提示；备份 JSON、研究简报 Markdown、检查清单、微信 HTML 导出在托管页均可正常下载。
- 健康状态文案区分「云端服务正常」（`stage: hosted`）与「本地服务正常」。

### 测试

- 新增 `tests/hosted_edge_harness.mjs`：Node 22.6+ 直接加载 Edge TypeScript，mock Supabase PostgREST / AI 网关 / 令牌加密 RPC，覆盖 48 项契约断言。
- 新增 `tests/test_hosted_edge.py`：源模板、发布检查清单、capabilities、前端与镜像一致性、Edge 必需路由静态检查，以及托管 Edge harness 调度。
- 全量单元测试 172 项通过（skipped=1，为 Node < 22.6 时的条件跳过）。

## 0.4.0 — 深度优化重做 · 创作者工作台 2.0

### 全新 Web 工作台（SPA）

- 由单页长滚动重做为 10 个独立视图：总览 / 热点雷达 / 账号画像 / 选题研究 / AI 创作 / 多平台排版 / 内容日历 / 内容诊断 / 发布与复盘 / 设置。侧栏导航 + 顶栏快手，支持 URL hash 深链（如 `#calendar`），移动端自动切换为横向胶囊导航。
- 保留并向新布局迁移全部旧 DOM 元素 id 与嵌入宿主钩子（`html.mf-embed`、`#embed-nav`、`seam-ready` / `mf-size` / `mf-auth` 等 postMessage 协议）。
- 全新视觉系统：浅色/深色自适应 CSS 变量、卡片化面板、响应式三档断点（960px / 640px）、嵌入模式青绿主题。
- 总览仪表盘：5 项 KPI（选题候选 / 平台版本 / 证据分析 / 即将到期 / 启用来源）、近 14 天采集趋势面积图、内容流水线 5 步跳转、近期排期、热线选题、最新采集、活跃来源条形图。
- 热点雷达：22 个精选源订阅模板分 4 大类一键订阅；条目按来源筛选、分页加载、总数显示；每条内容一键「转为选题」。
- 选题研究：按评分/最新排序、证据数标签、选题详情抽屉（推荐角度、评分拆解、证据来源列表、生成 AI 草稿、下载研究简报、复制标题、查看原始来源）。
- AI 创作：右侧草稿库 + AI 写作助手（生成 5 条标题建议并一键应用；写开头钩子 / 列大纲 / 润色 / 精简 / 扩写，可插入或替换正文并自动保存修订）；调用前自动保存编辑器内容。
- 多平台排版工坊：草稿 × 7 平台一键生成版本，展示字数统计、导出 Markdown / 微信 HTML、复制全文、查看已生成版本与发布前检查清单；附平台规则速览。
- 内容日历：新增月度网格视图（周一首日、42 格），平台色点与标题预览，点击日期回填排期表单，支持上/下月与回到本月。
- 设置页：服务与模型状态、能力清单、完整 JSON / OPML / ICS 备份导出入口、推荐工作流。
- 修复：空占位框、嵌入模式按钮样式、AI 未配置时的英文报错改为中文友好提示等体验问题。

### 后端 / MCP

- 新增 `mediaforge/catalog.py`：22 个公开 RSS/Atom 源订阅模板（科技与商业 / 产品与创作 / 开发与技术 / 国际视野）。
- 新增接口：`GET /api/overview`、`GET /api/sources/templates`、`GET /api/calendar/upcoming?days=N`、`GET /api/topics/{id}`（选题详情 + 证据）、`POST /api/items/{id}/topic`（条目转选题）、`POST /api/drafts/{id}/compose`（titles / hook / outline / polish / shorten / expand，未配置 AI 返回 503）、`GET /api/backup`（全库 JSON 备份）。
- `GET /api/items` 支持 `source_id` 来源筛选并返回 `count` / `limit` / `offset`。
- `Storage` 新增 `list_items(source_id)`、`get_item`、`count_items`、`items_trend`、`overview`、`export_backup`；`TopicEngine.candidate_from_item` 支持单条内容转化并应用排除词。
- `ai.py` 新增 `suggest_draft_titles` 与 `compose_draft_text`。
- MCP 新增工具：`get_overview`、`create_topic_from_item`、`compose_draft`。
- 新增 `tests/test_v040.py`，全量测试 165 项通过。

## 0.3.0 — Release candidate (not yet published)

- Bumped package metadata and runtime version to 0.3.0.
- Added tag-driven release automation for Python wheel, source distribution, Universal Skill ZIP, PyPI Trusted Publishing and GitHub Release assets.
- Added full test, package metadata and web-asset validation to the release workflow.
- Added publishing and first-time PyPI Trusted Publisher setup documentation.

## Unreleased

### Research, writing and creator intelligence

- Added AI-assisted research evidence analysis for a selected topic. It extracts atomic claims, supporting and contradicting excerpts, unresolved questions and follow-up checks from stored source titles and RSS summaries.
- Added local exact-quote validation: evidence keys must belong to the selected brief and quoted text must occur verbatim in the stored title or excerpt. The result is explicitly an evidence organizer, not independent fact verification.
- Added versioned local research-analysis history with model, timestamp, source-observation count and claim count; added JSON retrieval and Markdown report export.
- Added evidence-assisted draft generation using the latest saved research analysis for the same topic. Draft records preserve the originating `research_analysis_id`; platform variants inherit the same evidence context.
- Added creator-aware drafting: the editable creator profile and aggregate writing-style signature are included in draft and platform-variant prompts without sending full imported article bodies through this context.
- Expanded local writing-style analysis with article, paragraph and sentence length distributions, paragraph/list structure, first-/second-person and question/CTA signals, and imported platform distribution.
- AI creator-profile suggestions now receive measured style signals, restrict evidence examples to exact imported article titles and calibrate confidence for small samples. Suggestions remain opt-in and are never auto-applied.
- Added per-topic controls for AI evidence analysis, saved-analysis history and evidence-assisted draft generation.

### Planning, publishing and analytics

- Added a local editorial calendar with timezone-aware timestamps, platform/status/date filters, topic and draft associations, manual status tracking and RFC 5545 iCalendar export.
- Added topic-to-calendar and draft-to-calendar handoff actions.
- Added platform-aware manual publishing checklists for WeChat, Xiaohongshu, Douyin, Weibo, Baijiahao, Zhihu and Toutiao, with Markdown export.
- Added normalized creator analytics import and like-for-like performance summaries. Comparisons keep platform, account, metric and unit separate and do not sum snapshots across dates.
- Added WeChat published-content analytics for eligible accounts and documented account-specific permission limitations.
- Added Douyin official OAuth, basic account profile access, image upload and explicitly confirmed image-text submission with local idempotency and uncertain-outcome safeguards.
- Added WeChat Official Account AppID/AppSecret connection, encrypted credential storage, media upload, sanitized draft creation, explicitly confirmed publishing submission, status lookup and account-eligible analytics.
- Added AES-256-GCM token storage, OAuth state/PKCE primitives, account inventory and local credential clearing. Provider-side revocation remains separate where not implemented.

### Runtime, security and packaging

- Added RSS DNS-rebinding defenses, strict HTTP(S) feed validation, redirect revalidation, response limits, timeouts and per-host request spacing.
- Added local Host/Origin validation and Bearer Token enforcement for non-loopback API binding.
- Added Python wheel packaging with bundled Web assets, Dockerfile, Docker Compose and GitHub Actions checks for Python 3.10–3.13, package contents, Docker safety and MCP integration.
- Kept source and packaged Web assets synchronized and covered by CI.

## Known limitations

- AI research analysis checks quotations against locally stored titles and RSS excerpts only; it does not fetch original pages, prove source independence or establish factual truth. Human verification is required.
- Creator-style metrics are descriptive heuristics; deeper semantic account modeling and calibrated audience understanding remain unfinished.
- Native image generation, editable card composition and downloadable PNG/JPEG asset packs are not implemented.
- Cross-platform live analytics synchronization is not implemented. The normalized analytics archive currently depends on creator-provided imports, except for the maintained WeChat analytics endpoints when the connected account is eligible.
- Only Douyin and WeChat Official Account have implemented publishing workflows, each with app/account permission restrictions. Other platform authorization and publishing remain unavailable or manual.
- Douyin video publishing and provider-side moderation polling remain separate work. WeChat remote draft-box listing/editing and remote credential revocation are not complete.
- The app remains a single-user, local-first service. It does not provide user accounts, multi-tenant isolation or a complete remote-browser authentication/session flow.
- Public deployment requires operator-managed HTTPS, reverse-proxy access control, network isolation, secret management and backups; the local Bearer Token is not a multi-user security model.
- No PyPI release or formal tagged GitHub release has been published yet.
