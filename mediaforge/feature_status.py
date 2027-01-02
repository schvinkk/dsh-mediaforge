"""机器可读的能力清单（单一事实来源）。

本模块是 MediaForge 能力状态的权威登记处，同时服务于三份产物：

- ``mediaforge/capabilities.json``：机读产物（由 ``scripts/export_capabilities.py`` 生成）；
- ``GET /api/capabilities``：返回与 ``build_capabilities()`` 相同的结构，供嵌入网站板块渲染；
- ``docs/FEATURE_STATUS.md``：人读文档，必须覆盖这里出现的每个 ``capability_id``。

状态分级（``status``，不得夸大）：

- ``automated_verified``：代码已落地，且有离线 / 契约自动化测试覆盖，无需真实外部凭据即可跑通。
- ``implemented``：代码已落地、本地可运行，但尚未被自动化测试完整覆盖。
- ``needs_real_credentials``：连接器代码已存在，但必须使用真实平台账号、官方授权与应用权限才能
  验收；当前仓库内只有 Mock / 契约测试，不能据此宣称“已打通 / 已可自动发布”。
- ``planned``：仅计划或调研阶段，仓库内没有可用实现。

运行形态（``shapes``）取值：``web``、``python_package``、``cli``、``mcp``、``dsh_plugin``、
``skill``、``hosted_edge``。

注意：本清单只登记代码中真实存在的入口；“适配内容”“人工发布”“官方账号连接”“自动发布与
数据读取”是四种不同能力，不得混为一谈。
"""
from __future__ import annotations

from typing import Any

SCHEMA_VERSION = "1.0"
VERIFICATION_DATE = "2027-01-02"

STATUS_AUTOMATED = "automated_verified"
STATUS_IMPLEMENTED = "implemented"
STATUS_NEEDS_CREDENTIALS = "needs_real_credentials"
STATUS_PLANNED = "planned"

KNOWN_STATUSES = {
    STATUS_AUTOMATED,
    STATUS_IMPLEMENTED,
    STATUS_NEEDS_CREDENTIALS,
    STATUS_PLANNED,
}

# ---- 平台内容适配（platforms.py 的输出契约，离线确定性规则） --------------------
# key: 平台 id；value: 展示名与限制说明。
PLATFORM_ADAPTATION = {
    "wechat": "微信公众号",
    "xiaohongshu": "小红书",
    "douyin": "抖音",
    "weibo": "微博",
    "baijiahao": "百度百家号",
    "zhihu": "知乎",
    "toutiao": "今日头条",
}

# ---- 平台连接器（integrations.py 的能力目录） ---------------------------------
# 状态依据 integrations.py 的 connector_status 如实标注：
#   wechat / douyin 连接器代码已实现，但未用真实账号验收 → needs_real_credentials；
#   其余平台连接器未实现 → planned（内容适配仍见 PLATFORM_ADAPTATION）。
PLATFORM_CONNECTORS = {
    "wechat": {
        "name": "微信公众号连接器",
        "status": STATUS_NEEDS_CREDENTIALS,
        "code_entry": "mediaforge/wechat.py",
        "requires": ["公众号 AppID/AppSecret", "符合接口要求的账号主体与认证资格", "服务器 IP 白名单"],
        "limitations": [
            "草稿、图片上传、提交发布、状态回查与统计接口代码已落地；未使用真实公众号账号验收。",
            "统计数据仅限符合认证要求的企业主体账号；空数据不等于零阅读。",
            "发布资格与接口权限需在集成时按账号实际状态单独核验。",
        ],
        "tests": ["tests/test_wechat.py", "tests/test_integrations.py"],
    },
    "douyin": {
        "name": "抖音连接器",
        "status": STATUS_NEEDS_CREDENTIALS,
        "code_entry": "mediaforge/douyin.py",
        "requires": ["抖音开放平台应用", "video.create.bind 等发布 scope", "用户 OAuth 逐次授权"],
        "limitations": [
            "已实现 OAuth、基础资料读取、图片上传与图文投稿；未用真实抖音账号验收。",
            "视频发布与数据分析尚未实现。",
            "图文投稿提交后进入平台审核，不能把“请求已受理”当作审核通过。",
        ],
        "tests": ["tests/test_douyin.py", "tests/test_integrations.py"],
    },
    "xiaohongshu": {
        "name": "小红书连接器",
        "status": STATUS_PLANNED,
        "code_entry": "mediaforge/integrations.py#xiaohongshu",
        "requires": [],
        "limitations": ["连接器未实现；仅核实过授权与基础信息接口，笔记发布能力未确认。"],
        "tests": ["tests/test_integrations.py"],
    },
    "weibo": {
        "name": "微博连接器",
        "status": STATUS_PLANNED,
        "code_entry": "mediaforge/integrations.py#weibo",
        "requires": [],
        "limitations": ["连接器未实现；发布与分析受开发者认证、服务套餐与接口配额限制。"],
        "tests": ["tests/test_integrations.py"],
    },
    "zhihu": {
        "name": "知乎连接器",
        "status": STATUS_PLANNED,
        "code_entry": "mediaforge/integrations.py#zhihu",
        "requires": [],
        "limitations": ["连接器未实现；文章发布 API 未确认。"],
        "tests": ["tests/test_integrations.py"],
    },
    "toutiao": {
        "name": "今日头条连接器",
        "status": STATUS_PLANNED,
        "code_entry": "mediaforge/integrations.py#toutiao",
        "requires": [],
        "limitations": ["连接器未实现；已核实方案仅支持短视频，不支持头条文章或微头条发布。"],
        "tests": ["tests/test_integrations.py"],
    },
    "baijiahao": {
        "name": "百度百家号连接器",
        "status": STATUS_PLANNED,
        "code_entry": "mediaforge/integrations.py#baijiahao",
        "requires": [],
        "limitations": ["未核实到足够权威且最新的官方 API 文档；仅提供人工发布导出。"],
        "tests": ["tests/test_integrations.py"],
    },
}

# ---- DSH 原生插件工具（dsh-plugin/index.js） ----------------------------------
DSH_TOOLS = {
    "mediaforge_status": "查看本地服务状态、版本、AI 配置与工作台地址",
    "mediaforge_quick_create": "快速创作内容包（本地规则或 AI 模式）并保存为草稿",
    "mediaforge_diagnose": "发布前内容体检（编辑质量启发式检查）",
    "mediaforge_checklist": "获取平台人工发布前检查清单",
    "mediaforge_platforms": "列出七个平台的内容格式与风格契约",
    "mediaforge_list_drafts": "列出最近保存的草稿",
}

# ---- MCP 工具（mediaforge/mcp_server.py） -------------------------------------
# 与 mcp_server.py 中 @server.tool() 注册的函数一一对应；新增工具必须同步登记。
MCP_TOOLS = {
    "get_dashboard_summary": "读取订阅源、采集条目、导入文章、选题与草稿计数",
    "list_sources": "列出已配置的 RSS/Atom 源及启用/同步状态",
    "add_source": "在用户明确要求后添加公开 RSS/Atom 源",
    "import_opml": "从用户提供的 OPML XML 导入订阅源",
    "export_opml": "把订阅源导出为 OPML XML",
    "sync_source": "同步单个启用的公开 RSS/Atom 源",
    "sync_all_sources": "同步全部启用的公开 RSS/Atom 源",
    "search_items": "在已采集条目标题与摘要中搜索",
    "get_creator_profile": "读取创作者可控的赛道、受众、语气与话题边界",
    "update_creator_profile": "在用户批准后更新创作者画像字段",
    "import_creator_articles": "导入用户自有的 TXT/Markdown/HTML 文章对象",
    "analyze_creator_profile": "把至多 10 篇导入文章摘录送配置的 AI 给出画像建议（不自动保存）",
    "generate_topics": "从采集条目与当前画像生成可解释的选题候选",
    "list_topics": "列出选题候选，可按状态过滤",
    "update_topic_status": "在用户要求后修改选题编辑状态",
    "get_topic_research_brief": "返回来源链接、证据状态与发布前核对清单",
    "get_ai_provider_status": "检查已配置模型名与凭据是否存在（绝不返回 API Key）",
    "list_platforms": "列出七个平台的内容输出契约",
    "generate_draft": "基于研究简报生成并保存本地 AI 文章草稿（不发布）",
    "list_drafts": "列出已保存草稿元数据",
    "get_draft": "读取包含 Markdown 正文的草稿",
    "update_draft": "保存用户批准的草稿修改，保留历史版本",
    "generate_platform_variant": "生成单独存储的平台 Markdown 变体（不发布）",
    "export_draft": "把草稿导出为 Markdown 或公众号内嵌样式 HTML",
    "get_overview": "读取工作台总览：计数、14 天条目趋势、临近日历与近期选题/条目",
    "create_topic_from_item": "把单条采集条目转为选题候选（单源证据）",
    "compose_draft": "让配置的 AI 建议标题或润色/精简/扩写/大纲/开头钩子（不覆盖草稿）",
}

# ---- 核心工作流能力 ------------------------------------------------------------
CORE_FEATURES = [
    {
        "capability_id": "core:rss-ingestion",
        "name": "RSS/Atom 采集与去重",
        "code_entry": "mediaforge/feeds.py, mediaforge/ingestion.py, mediaforge/sources.py",
        "shapes": ["web", "python_package", "mcp", "dsh_plugin"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["只覆盖愿意提供 Feed 的公开站点；不抓取登录墙、付费墙、验证码或反爬后面的内容。"],
        "tests": ["tests/test_ingestion.py", "tests/test_opml.py"],
    },
    {
        "capability_id": "core:topic-scoring",
        "name": "规则选题打分",
        "code_entry": "mediaforge/topics.py",
        "shapes": ["web", "python_package", "mcp"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["确定性规则打分，不是流量预测，不承诺进入平台流量池；标题相似度不等同语义事件聚类。"],
        "tests": ["tests/test_topics.py"],
    },
    {
        "capability_id": "core:drafts",
        "name": "草稿、修订历史与导出",
        "code_entry": "mediaforge/storage.py, mediaforge/renderers.py",
        "shapes": ["web", "python_package", "mcp"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": [],
        "tests": ["tests/test_v040.py", "tests/test_renderers.py"],
    },
    {
        "capability_id": "core:calendar",
        "name": "内容日历与 ICS 导出",
        "code_entry": "mediaforge/calendar_export.py",
        "shapes": ["web", "python_package"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": [],
        "tests": ["tests/test_v040.py"],
    },
    {
        "capability_id": "core:content-diagnosis",
        "name": "发布前内容体检",
        "code_entry": "mediaforge/content_review.py",
        "shapes": ["web", "python_package", "dsh_plugin"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["编辑质量启发式检查，不代表平台官方审核，也不做事实核验。"],
        "tests": ["tests/test_content_review.py"],
    },
    {
        "capability_id": "core:quick-create",
        "name": "快速创作 ContentKit",
        "code_entry": "mediaforge/creator_kit.py",
        "shapes": ["web", "dsh_plugin"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["本地模式只做结构整理；素材为空时生成的是通用框架，不能等同高质量原创文章。"],
        "tests": ["tests/test_v060.py"],
    },
    {
        "capability_id": "core:visual-assets",
        "name": "本地 SVG 封面 / 图卡与 ZIP 素材包",
        "code_entry": "mediaforge/visual_assets.py",
        "shapes": ["web"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["仅本地 SVG 源文件，不内置在线设计器或 DOCX 导出；PNG 需用浏览器/矢量软件导出。"],
        "tests": ["tests/test_v060.py"],
    },
    {
        "capability_id": "core:ai-writing-assistant",
        "name": "AI 写作助手（标题/钩子/大纲/润色等）",
        "code_entry": "mediaforge/ai.py",
        "shapes": ["web", "python_package", "mcp"],
        "status": STATUS_NEEDS_CREDENTIALS,
        "requires": ["OpenAI 兼容接口的 Base URL / 模型 / API Key（可选）"],
        "limitations": ["未配置 AI 时相关入口返回 503 中文引导；AI 输出结构需另行校验。"],
        "tests": ["tests/test_ai.py"],
    },
    {
        "capability_id": "core:source-health",
        "name": "来源健康度监控",
        "code_entry": "mediaforge/source_health.py, mediaforge/ingestion.py, mediaforge/storage.py",
        "shapes": ["web", "python_package"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["健康判定基于本地已落库的抓取指标，不做主动网络探测；错误分类沿用 dns/tls/http/timeout/auth/rate_limit/parse_error/route_not_found。"],
        "tests": ["tests/test_sources_phase2.py"],
    },
    {
        "capability_id": "core:manual-import",
        "name": "人工导入连接器",
        "code_entry": "mediaforge/manual_import.py, mediaforge/storage.py",
        "shapes": ["web", "python_package"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["仅导入用户主动提交的条目，标记 provenance=manual_import；不抓取登录墙/付费墙内容；单次最多 200 条。"],
        "tests": ["tests/test_sources_phase2.py"],
    },
    {
        "capability_id": "core:rsshub-adapter",
        "name": "RSSHub 自建实例适配",
        "code_entry": "mediaforge/ingestion.py",
        "shapes": ["web", "python_package"],
        "status": STATUS_AUTOMATED,
        "requires": ["用户自行部署的 RSSHub 实例 base_url"],
        "limitations": ["只做 URL 拼接与校验，不内置任何第三方 RSSHub 域名；路由 404 归类为 route_not_found。"],
        "tests": ["tests/test_sources_phase2.py"],
    },
    {
        "capability_id": "core:platform-rule-registry-v2",
        "name": "平台规则注册表（可信分级）",
        "code_entry": "mediaforge/platform_rules.py",
        "shapes": ["web", "python_package"],
        "status": STATUS_AUTOMATED,
        "requires": [],
        "limitations": ["未取得官方文档数值的规则保持 trusted=False 且只产出 warning；可信规则才允许产出 error；规则来源 URL 与验证日期缺失时按不可信处理。"],
        "tests": ["tests/test_platform_rules.py"],
    },
]


def _entry(capability_id: str, name: str, kind: str, code_entry: str,
           shapes: list[str], status: str, requires: list[str],
           limitations: list[str], tests: list[str]) -> dict[str, Any]:
    if status not in KNOWN_STATUSES:
        raise ValueError(f"未知能力状态：{status}")
    return {
        "capability_id": capability_id,
        "name": name,
        "kind": kind,
        "code_entry": code_entry,
        "shapes": list(shapes),
        "status": status,
        "requires": list(requires),
        "limitations": list(limitations),
        "tests": list(tests),
        "verification_date": VERIFICATION_DATE,
    }


def build_capabilities() -> dict[str, Any]:
    """返回完整能力清单字典（与 capabilities.json、/api/capabilities 同源）。"""
    entries: list[dict[str, Any]] = []

    for platform_id, label in PLATFORM_ADAPTATION.items():
        entries.append(_entry(
            f"adaptation:{platform_id}",
            f"{label} 内容适配",
            "platform_adaptation",
            "mediaforge/platforms.py",
            ["web", "python_package", "mcp", "dsh_plugin"],
            STATUS_AUTOMATED,
            [],
            ["编辑结构适配，不是对平台当前字符限制或原生标记的承诺；精确规范见 platform_rules.py。"],
            ["tests/test_platforms.py"],
        ))

    for platform_id, meta in PLATFORM_CONNECTORS.items():
        entries.append(_entry(
            f"connector:{platform_id}",
            meta["name"],
            "platform_connector",
            meta["code_entry"],
            ["web", "python_package"],
            meta["status"],
            meta["requires"],
            meta["limitations"],
            meta["tests"],
        ))

    for tool, desc in DSH_TOOLS.items():
        entries.append(_entry(
            f"dsh:{tool}",
            f"DSH 工具 {tool}",
            "dsh_tool",
            "dsh-plugin/index.js",
            ["dsh_plugin"],
            STATUS_AUTOMATED,
            ["本地 Python 3.10+ 运行时（可由插件自动启动）"],
            ["DSH 插件只覆盖少数工具；复杂编辑、研究、日历与账号授权仍需本地 Web/API。"],
            ["tests/dsh-plugin.test.mjs"],
        ))

    for tool, desc in MCP_TOOLS.items():
        entries.append(_entry(
            f"mcp:{tool}",
            f"MCP 工具 {tool}",
            "mcp_tool",
            "mediaforge/mcp_server.py",
            ["mcp"],
            STATUS_AUTOMATED,
            [],
            [desc],
            ["tests/test_mcp.py"],
        ))

    for feature in CORE_FEATURES:
        entries.append(_entry(
            feature["capability_id"],
            feature["name"],
            "core_feature",
            feature["code_entry"],
            feature["shapes"],
            feature["status"],
            feature["requires"],
            feature["limitations"],
            feature["tests"],
        ))

    return {
        "schema_version": SCHEMA_VERSION,
        "verification_date": VERIFICATION_DATE,
        "status_vocabulary": sorted(KNOWN_STATUSES),
        "shapes_vocabulary": ["web", "python_package", "cli", "mcp", "dsh_plugin", "skill", "hosted_edge"],
        "entries": entries,
    }


def get_capability(capability_id: str) -> dict[str, Any] | None:
    for entry in build_capabilities()["entries"]:
        if entry["capability_id"] == capability_id:
            return entry
    return None
