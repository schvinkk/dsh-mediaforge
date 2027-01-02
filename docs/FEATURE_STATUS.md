# 能力清单（Feature Status）

> 本文件与 `mediaforge/capabilities.json`、`GET /api/capabilities` 由同一登记处
> `mediaforge/feature_status.py` 生成。状态含义：

> - **已自动化验证**（`automated_verified`）
> - **已实现**（`implemented`）
> - **需真实凭据**（`needs_real_credentials`）
> - **仅计划**（`planned`）

- 清单生成基准日期：2027-01-02
- 能力条目总数：59

## 能力分级原则

- **内容适配 / 人工发布 / 官方账号连接 / 自动发布与数据读取** 是四种不同能力，分别登记，不互相替代。
- 连接器代码已存在但未用真实平台账号验收的，状态为 **需真实凭据**，不得宣传为“已打通 / 可自动发布”。
- 仅计划表示仓库内没有可用实现；Mock 或契约测试不能代替真实环境验收。
- 热点雷达为 RSS/Atom 与公开源聚合，不是各平台实时热榜；选题规则打分不是流量预测。

## 核心工作流（12）

| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| core:rss-ingestion | RSS/Atom 采集与去重 | mediaforge/feeds.py, mediaforge/ingestion.py, mediaforge/sources.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 只覆盖愿意提供 Feed 的公开站点；不抓取登录墙、付费墙、验证码或反爬后面的内容。 | tests/test_ingestion.py, tests/test_opml.py |
| core:topic-scoring | 规则选题打分 | mediaforge/topics.py | web, python_package, mcp | 已自动化验证 (`automated_verified`) | — | 确定性规则打分，不是流量预测，不承诺进入平台流量池；标题相似度不等同语义事件聚类。 | tests/test_topics.py |
| core:drafts | 草稿、修订历史与导出 | mediaforge/storage.py, mediaforge/renderers.py | web, python_package, mcp | 已自动化验证 (`automated_verified`) | — | — | tests/test_v040.py, tests/test_renderers.py |
| core:calendar | 内容日历与 ICS 导出 | mediaforge/calendar_export.py | web, python_package | 已自动化验证 (`automated_verified`) | — | — | tests/test_v040.py |
| core:content-diagnosis | 发布前内容体检 | mediaforge/content_review.py | web, python_package, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑质量启发式检查，不代表平台官方审核，也不做事实核验。 | tests/test_content_review.py |
| core:quick-create | 快速创作 ContentKit | mediaforge/creator_kit.py | web, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 本地模式只做结构整理；素材为空时生成的是通用框架，不能等同高质量原创文章。 | tests/test_v060.py |
| core:visual-assets | 本地 SVG 封面 / 图卡与 ZIP 素材包 | mediaforge/visual_assets.py | web | 已自动化验证 (`automated_verified`) | — | 仅本地 SVG 源文件，不内置在线设计器或 DOCX 导出；PNG 需用浏览器/矢量软件导出。 | tests/test_v060.py |
| core:ai-writing-assistant | AI 写作助手（标题/钩子/大纲/润色等） | mediaforge/ai.py | web, python_package, mcp | 需真实凭据 (`needs_real_credentials`) | OpenAI 兼容接口的 Base URL / 模型 / API Key（可选） | 未配置 AI 时相关入口返回 503 中文引导；AI 输出结构需另行校验。 | tests/test_ai.py |
| core:source-health | 来源健康度监控 | mediaforge/source_health.py, mediaforge/ingestion.py, mediaforge/storage.py | web, python_package | 已自动化验证 (`automated_verified`) | — | 健康判定基于本地已落库的抓取指标，不做主动网络探测；错误分类沿用 dns/tls/http/timeout/auth/rate_limit/parse_error/route_not_found。 | tests/test_sources_phase2.py |
| core:manual-import | 人工导入连接器 | mediaforge/manual_import.py, mediaforge/storage.py | web, python_package | 已自动化验证 (`automated_verified`) | — | 仅导入用户主动提交的条目，标记 provenance=manual_import；不抓取登录墙/付费墙内容；单次最多 200 条。 | tests/test_sources_phase2.py |
| core:rsshub-adapter | RSSHub 自建实例适配 | mediaforge/ingestion.py | web, python_package | 已自动化验证 (`automated_verified`) | 用户自行部署的 RSSHub 实例 base_url | 只做 URL 拼接与校验，不内置任何第三方 RSSHub 域名；路由 404 归类为 route_not_found。 | tests/test_sources_phase2.py |
| core:platform-rule-registry-v2 | 平台规则注册表（可信分级） | mediaforge/platform_rules.py | web, python_package | 已自动化验证 (`automated_verified`) | — | 未取得官方文档数值的规则保持 trusted=False 且只产出 warning；可信规则才允许产出 error；规则来源 URL 与验证日期缺失时按不可信处理。 | tests/test_platform_rules.py |

## 平台内容适配（7）

| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| adaptation:wechat | 微信公众号 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:xiaohongshu | 小红书 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:douyin | 抖音 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:weibo | 微博 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:baijiahao | 百度百家号 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:zhihu | 知乎 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |
| adaptation:toutiao | 今日头条 内容适配 | mediaforge/platforms.py | web, python_package, mcp, dsh_plugin | 已自动化验证 (`automated_verified`) | — | 编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。 | tests/test_platforms.py |

## 平台连接器（7）

| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| connector:wechat | 微信公众号连接器 | mediaforge/wechat.py | web, python_package | 需真实凭据 (`needs_real_credentials`) | 公众号 AppID/AppSecret, 符合接口要求的账号主体与认证资格, 服务器 IP 白名单 | 草稿、图片上传、提交发布、状态回查与统计接口代码已落地；未使用真实公众号账号验收。<br>统计数据仅限符合认证要求的企业主体账号；空数据不等于零阅读。<br>发布资格与接口权限需在集成时按账号实际状态单独核验。 | tests/test_wechat.py, tests/test_integrations.py |
| connector:douyin | 抖音连接器 | mediaforge/douyin.py | web, python_package | 需真实凭据 (`needs_real_credentials`) | 抖音开放平台应用, video.create.bind 等发布 scope, 用户 OAuth 逐次授权 | 已实现 OAuth、基础资料读取、图片上传与图文投稿；未用真实抖音账号验收。<br>视频发布与数据分析尚未实现。<br>图文投稿提交后进入平台审核，不能把“请求已受理”当作审核通过。 | tests/test_douyin.py, tests/test_integrations.py |
| connector:xiaohongshu | 小红书连接器 | mediaforge/integrations.py#xiaohongshu | web, python_package | 仅计划 (`planned`) | — | 连接器未实现；仅核实过授权与基础信息接口，笔记发布能力未确认。 | tests/test_integrations.py |
| connector:weibo | 微博连接器 | mediaforge/integrations.py#weibo | web, python_package | 仅计划 (`planned`) | — | 连接器未实现；发布与分析受开发者认证、服务套餐与接口配额限制。 | tests/test_integrations.py |
| connector:zhihu | 知乎连接器 | mediaforge/integrations.py#zhihu | web, python_package | 仅计划 (`planned`) | — | 连接器未实现；文章发布 API 未确认。 | tests/test_integrations.py |
| connector:toutiao | 今日头条连接器 | mediaforge/integrations.py#toutiao | web, python_package | 仅计划 (`planned`) | — | 连接器未实现；已核实方案仅支持短视频，不支持头条文章或微头条发布。 | tests/test_integrations.py |
| connector:baijiahao | 百度百家号连接器 | mediaforge/integrations.py#baijiahao | web, python_package | 仅计划 (`planned`) | — | 未核实到足够权威且最新的官方 API 文档；仅提供人工发布导出。 | tests/test_integrations.py |

## DSH 插件工具（6）

| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dsh:mediaforge_status | DSH 工具 mediaforge_status | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |
| dsh:mediaforge_quick_create | DSH 工具 mediaforge_quick_create | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |
| dsh:mediaforge_diagnose | DSH 工具 mediaforge_diagnose | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |
| dsh:mediaforge_checklist | DSH 工具 mediaforge_checklist | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |
| dsh:mediaforge_platforms | DSH 工具 mediaforge_platforms | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |
| dsh:mediaforge_list_drafts | DSH 工具 mediaforge_list_drafts | dsh-plugin/index.js | dsh_plugin | 已自动化验证 (`automated_verified`) | 本地 Python 3.10+ 运行时（可由插件自动启动） | DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。 | tests/dsh-plugin.test.mjs |

## MCP 工具（27）

| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mcp:get_dashboard_summary | MCP 工具 get_dashboard_summary | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 读取订阅源、采集条目、导入文章、选题与草稿计数 | tests/test_mcp.py |
| mcp:list_sources | MCP 工具 list_sources | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 列出已配置的 RSS/Atom 源及启用/同步状态 | tests/test_mcp.py |
| mcp:add_source | MCP 工具 add_source | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 在用户明确要求后添加公开 RSS/Atom 源 | tests/test_mcp.py |
| mcp:import_opml | MCP 工具 import_opml | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 从用户提供的 OPML XML 导入订阅源 | tests/test_mcp.py |
| mcp:export_opml | MCP 工具 export_opml | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 把订阅源导出为 OPML XML | tests/test_mcp.py |
| mcp:sync_source | MCP 工具 sync_source | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 同步单个启用的公开 RSS/Atom 源 | tests/test_mcp.py |
| mcp:sync_all_sources | MCP 工具 sync_all_sources | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 同步全部启用的公开 RSS/Atom 源 | tests/test_mcp.py |
| mcp:search_items | MCP 工具 search_items | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 在已采集条目标题与摘要中搜索 | tests/test_mcp.py |
| mcp:get_creator_profile | MCP 工具 get_creator_profile | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 读取创作者可控的赛道、受众、语气与话题边界 | tests/test_mcp.py |
| mcp:update_creator_profile | MCP 工具 update_creator_profile | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 在用户批准后更新创作者画像字段 | tests/test_mcp.py |
| mcp:import_creator_articles | MCP 工具 import_creator_articles | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 导入用户自有的 TXT/Markdown/HTML 文章对象 | tests/test_mcp.py |
| mcp:analyze_creator_profile | MCP 工具 analyze_creator_profile | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 把至多 10 篇导入文章摘录送配置的 AI 给出画像建议（不自动保存） | tests/test_mcp.py |
| mcp:generate_topics | MCP 工具 generate_topics | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 从采集条目与当前画像生成可解释的选题候选 | tests/test_mcp.py |
| mcp:list_topics | MCP 工具 list_topics | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 列出选题候选，可按状态过滤 | tests/test_mcp.py |
| mcp:update_topic_status | MCP 工具 update_topic_status | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 在用户要求后修改选题编辑状态 | tests/test_mcp.py |
| mcp:get_topic_research_brief | MCP 工具 get_topic_research_brief | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 返回来源链接、证据状态与发布前核对清单 | tests/test_mcp.py |
| mcp:get_ai_provider_status | MCP 工具 get_ai_provider_status | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 检查已配置模型名与凭据是否存在（绝不返回 API Key） | tests/test_mcp.py |
| mcp:list_platforms | MCP 工具 list_platforms | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 列出七个平台的内容输出契约 | tests/test_mcp.py |
| mcp:generate_draft | MCP 工具 generate_draft | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 基于研究简报生成并保存本地 AI 文章草稿（不发布） | tests/test_mcp.py |
| mcp:list_drafts | MCP 工具 list_drafts | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 列出已保存草稿元数据 | tests/test_mcp.py |
| mcp:get_draft | MCP 工具 get_draft | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 读取包含 Markdown 正文的草稿 | tests/test_mcp.py |
| mcp:update_draft | MCP 工具 update_draft | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 保存用户批准的草稿修改，保留历史版本 | tests/test_mcp.py |
| mcp:generate_platform_variant | MCP 工具 generate_platform_variant | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 生成单独存储的平台 Markdown 变体（不发布） | tests/test_mcp.py |
| mcp:export_draft | MCP 工具 export_draft | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 把草稿导出为 Markdown 或公众号内嵌样式 HTML | tests/test_mcp.py |
| mcp:get_overview | MCP 工具 get_overview | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 读取工作台总览：计数、14 天条目趋势、临近日历与近期选题/条目 | tests/test_mcp.py |
| mcp:create_topic_from_item | MCP 工具 create_topic_from_item | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 把单条采集条目转为选题候选（单源证据） | tests/test_mcp.py |
| mcp:compose_draft | MCP 工具 compose_draft | mediaforge/mcp_server.py | mcp | 已自动化验证 (`automated_verified`) | — | 让配置的 AI 建议标题或润色/精简/扩写/大纲/开头钩子（不覆盖草稿） | tests/test_mcp.py |

## 未覆盖 / 受限项

- 真实平台账号授权、实际发布结果、审核状态与线上数据读取，均未在本仓库内用真实凭据验收。
- 托管 Edge Function 与本地 Python 服务能力存在差异，详见 README 边界说明。
- 本清单随代码更新；新增平台、DSH 工具或 MCP 工具必须同步登记并通过一致性测试。
