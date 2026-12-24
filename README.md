# DSH MediaForge

> **AI-powered multi-platform creator intelligence, research, writing and publishing workspace.**  
> **AI 全平台自媒体情报、选题、创作与排版工作台。**

[简体中文](#中文) · [English](#english) · [Roadmap](docs/ROADMAP.md) · [Architecture](docs/ARCHITECTURE.md) · [Credits](CREDITS.md)

**Status: early development / MVP foundation.** This repository is being built as a real, independently runnable product. Features are marked by their actual implementation status; planned integrations are not presented as working features.

## 中文

### 项目是什么

DSH MediaForge 面向自媒体作者、内容团队和独立创作者，目标是把「发现值得写的内容」到「完成多平台发布准备」串成一个可追溯、可复用的工作流：

1. **热点发现**：聚合公开热榜、RSS/Atom、新闻站点、官方公告和开源项目动态。
2. **账号画像**：从作者主动导入的历史文章中提取赛道、受众、主题、表达风格和内容边界。
3. **选题判断**：结合热点时效、跨来源出现情况、账号匹配度、竞争程度和证据质量，给出可解释的选题建议。
4. **深度研究**：保存原始链接、发布时间、抓取时间和关键证据；区分事实、推断与待核实信息。
5. **AI 创作**：生成选题大纲、标题候选、文章、摘要、封面文案和平台专属版本。
6. **多平台排版**：面向微信公众号、抖音图文、小红书、微博、百度百家号、知乎、今日头条等输出适配内容。
7. **发布准备与复盘**：优先使用平台官方接口；无官方或获准接口时提供复制、导出和人工发布流程，并记录作者提供的表现数据。

本项目不承诺“保证爆款”或“保证进入流量池”。它通过时效、相关性、可信来源、差异化表达和数据反馈，帮助作者提高内容决策质量。

### 产品形态

- **独立 Web App**：可本地运行，也可部署到自己的服务器。
- **Universal Skill**：平台无关的标准 Skill 核心，可被支持 Skill/指令文件的 AI 客户端使用；提供客户端适配说明，但不依赖任何单一模型或平台。
- **DSH 插件**：作为 DSH 生态的一个可选入口，调用同一核心能力；不是通用 Skill 的前提。
- **网站嵌入模块**：待独立产品稳定后，通过 API/嵌入前端接入站点。当前阶段不做网站集成。

### 当前开发原则

- 先做独立产品，后做网站接入。
- 先建立可测试的核心数据模型与工作流，再增加平台连接器。
- 公开数据源优先；遵守 robots、平台服务条款、速率限制、版权和隐私要求。
- 不绕过登录、验证码、付费墙或访问控制；不把未经授权的自动发布作为默认能力。
- 第三方项目只在许可证允许的范围内复用代码/数据；所有借鉴、依赖、数据集和适配器在 [CREDITS.md](CREDITS.md) 明确署名。
- AI 输出必须保留来源，标注不确定性，不编造热度、阅读量或事实。

### 快速开始

当前仓库处于 MVP 基础搭建阶段。运行最小本地服务：

```bash
git clone https://github.com/schvinkk/dsh-mediaforge.git
cd dsh-mediaforge
python -m mediaforge
```

默认访问 `http://127.0.0.1:8765`。目前提供基础工作台与健康检查；热点源、AI 模型和发布平台连接器会按路线图逐步实现。详见 [docs/ROADMAP.md](docs/ROADMAP.md)。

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
