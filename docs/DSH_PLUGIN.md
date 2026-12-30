# 在 DeepSeek Harness（DSH）里使用 MediaForge

`@schvinkk/dsh-mediaforge` 是 **真正的 DSH 组合包（bundle）**，不是占位说明：它同时提供

1. **6 个模型可调用工具**（`mediaforge_*`）——在 DSH 对话里直接让 AI 用 MediaForge 写内容、做体检、查清单；
2. **DSH Web 侧栏工作台面板**——显示本地服务状态/版本，一键打开 MediaForge 工作台；
3. **插件详情页（Settings / Overview）**——在 DSH「插件」页可见图标、版本、运行状态与说明；
4. **本地服务自动启动**——插件首次加载时在后台用随包附带的 Python 核心启动本地服务（默认 `http://127.0.0.1:8765`），首次调用无需任何手动准备。

> 已在真实 `@deepseek-ai/dsh@0.4.0-rc.2`（Node 24.24.0、Linux Chromium 1440×900）中验证：`dsh plugin --profile web add` 安装、插件详情页显示 `Running` / `v0.7.0`、Web 侧栏面板显示「已连接」、6 个工具注册成功、无 console/page 错误。详细验证记录见下方「验证记录」。

## 1. 一键安装

```bash
dsh plugin --profile web add github:schvinkk/dsh-mediaforge
```

- `web` 可以换成你常用的 profile（例如 `tui`、`headless`）。
- 仓库已提交构建好的 DSH 入口（纯 ESM），`package.json` **没有任何安装期脚本**，从 GitHub 直装不需要 `pnpm allowBuilds` 授权，也不会触发 `ERR_PNPM_GIT_DEP_PREPARE_NOT_ALLOWED`。
- 如果网络访问 GitHub 不稳定，可从 [GitHub Release](https://github.com/schvinkk/dsh-mediaforge/releases/latest) 下载 `schvinkk-dsh-mediaforge-0.7.0.tgz` 后离线安装：

  ```bash
  dsh plugin --profile web add ./schvinkk-dsh-mediaforge-0.7.0.tgz
  ```

安装后重启 `dsh web`（或对应 profile），左侧栏会出现 **「小K自媒体工坊」**；「Plugins」页会出现 **DSH MediaForge · Creator Studio**。

## 2. 环境要求

| 项目 | 要求 | 说明 |
| --- | --- | --- |
| DSH | `>=0.2.0 <0.5.0` | 已在 `0.4.0-rc.2` 实测安装、启动、面板与工具注册 |
| Node.js | `>=20` | 跟随 DSH 运行时；DSH 0.4.x 自身要求 Node 24.22.3+ |
| Python | `3.10+`（可选但推荐） | 插件自带纯标准库 MediaForge 核心；有 Python 时自动启动本地服务。没有 Python 时插件仍可安装/加载不报错，调用工具会返回清晰的中文安装指引 |
| AI 模型 | 不需要 | 默认 `mode=local` 本地规则模式完整可用，不调用 AI、不上传素材、不产生费用 |

## 3. 在对话里怎么用

直接对 DSH 里的助手说，例如：

> 用 MediaForge 写一篇小红书笔记：主题「为什么孩子背单词总记不住」，素材是「每天背 20 个 / 第二天只剩 3 个 / 问题不在记忆力，而是没有复习节奏」，语气温和但直接。

模型会调用 `mediaforge_quick_create`，返回整套内容包（5 个标题、封面标题、开头钩子、结构大纲、正文初稿、图卡要点、话题标签、首评、发布提示、ZIP 素材包链接）。其他可用工具：

| 工具 | 作用 | 主要参数 |
| --- | --- | --- |
| `mediaforge_status` | 查看本地服务版本、AI 配置状态、工作台地址；首次调用会按需启动服务 | 无 |
| `mediaforge_quick_create` | 快速创作：一个想法 + 素材 → 整套内容包（默认本地规则） | `idea`（必填）、`notes`、`platform`、`goal`、`tone`、`mode=local\|ai` |
| `mediaforge_diagnose` | 发布前内容体检：标题字数、需核实数字/绝对化措辞、段落结构、来源标记等 | `body`（必填）、`title`、`platform`、`source_urls` |
| `mediaforge_checklist` | 获取指定平台的发布前人工检查清单（Markdown） | `platform` |
| `mediaforge_platforms` | 列出 7 个支持平台及内容格式/结构/风格要求 | 无 |
| `mediaforge_list_drafts` | 列出最近草稿（ID、标题、模型、状态、时间） | `limit` |

平台枚举：`wechat`（微信公众号）、`xiaohongshu`（小红书）、`douyin`（抖音）、`weibo`（微博）、`baijiahao`（百家号）、`zhihu`（知乎）、`toutiao`（今日头条）。
内容目标：`tutorial`（教程干货）、`opinion`（观点）、`story`（故事）、`checklist`（清单）。

边界：体检是编辑质量启发式检查，不代表平台官方审核结果；工具只生成内容包/检查清单/素材包下载链接，**不会未经确认自动发布到任何平台**。

## 4. 配置项（全部可选）

在启动 DSH 的 shell 里设置环境变量，或在 profile 目录 `.env` 中配置：

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MEDIAFORGE_API_URL` | `http://127.0.0.1:8765` | 已部署/手动启动的 MediaForge 服务地址；回环地址不可达时插件会自动启动本地服务，远程地址则直接连接 |
| `MEDIAFORGE_PORT` | URL 中的端口，默认 `8765` | 自动启动本地服务使用的端口 |
| `MEDIAFORGE_DB` | `~/.dsh-mediaforge/mediaforge.sqlite3` | 本地 SQLite 数据文件位置 |
| `MEDIAFORGE_PYTHON` | 自动探测 `python3` / `python` / `py -3` | 指定 Python 3.10+ 可执行文件 |
| `MEDIAFORGE_AUTH_TOKEN` | 空 | 若本地/远程服务开启 Bearer Token，填写以通过工具调用鉴权 |
| `MEDIAFORGE_DISABLE_AUTOSTART` | 空 | 设为 `1` 禁用自动启动（只连接外部服务） |

说明：

- 自动启动只适用于回环地址（`127.0.0.1` / `localhost` / `::1`），不会在用户不知情时启动远程或公网服务。
- 本地服务由插件进程托管，DSH 退出/插件卸载时会一并结束子进程；如果端口 8765 已被其他 MediaForge 实例占用且健康检查通过，会直接复用，不重复启动。
- 如果端口被其他程序占用、Python 缺失或内核启动失败，插件会记录警告并把可操作的中文原因返回给模型/用户，**不会让 DSH 启动失败**。
- 数据与素材默认都在本机；`mode=local` 不调用 AI、不上传素材。AI 模式需要在工作台「设置 → AI 模型」里配置任意 OpenAI 兼容接口或中转站。

## 5. DSH Web 面板

- **侧栏「小K自媒体工坊」**：显示本地服务状态（已连接/尚未启动）、版本、工作台地址；「打开 MediaForge 工作台」直接打开 `http://127.0.0.1:8765`；每 10 秒自动刷新一次状态；「刷新」可手动刷新。
- **插件详情页 Settings**：同样的状态面板，便于装好后第一眼确认「已连接 · v0.7.0」。
- 面板通过 `/api/health` 只读健康检查显示状态；本地服务为该回环 GET 请求提供 CORS 白名单，**其他跨站写请求仍被原有 Host/Origin 校验拦截**（安全测试保留）。

## 6. 开发与验证

```bash
# 1) 校验组合包清单、入口、locale 与 npm pack 文件列表（禁止安装期脚本）
npm run verify:bundle

# 2) 插件单元 + 真实本地服务端到端测试（自动探测 Python、自动启动、6 工具调用、失败降级）
node --test tests/dsh-plugin.test.mjs

# 3) 全量 Python 测试与托管 Edge 契约测试
python3 -m pytest -q
node tests/hosted_edge_harness.mjs

# 4) 真实 DSH 验证（需要 Node 24+ 运行 DSH 0.4.x）
dsh plugin --profile web add /path/to/dsh-mediaforge
dsh --profile web --dump-config | grep -A2 dsh-mediaforge
dsh --profile web --no-open --port 18443
```

验证记录（2026-12-30）：

- DSH `0.4.0-rc.2` / Node `24.24.0` / pnpm `11.7.0` / Linux x64；
- 全新 `DSH_HOME` 中 `dsh plugin --profile web add` 安装成功，`--dump-config` 出现 `@schvinkk/dsh-mediaforge` 层；
- `dsh web` 启动无错误，Playwright（Chromium 1440×900）打开 UI：侧栏显示「小K自媒体工坊」，插件详情页显示 `v0.7.0` / 组件 `Running`，面板显示「已连接 · 0.7.0」，页面错误 0、失败请求 0（修复回环健康检查 CORS 后）；
- 插件加载后后台自动启动本地服务，`curl http://127.0.0.1:8765/api/health` 返回 `{"ok": true, "name": "DSH MediaForge", "version": "0.7.0", ...}`；
- 工具级端到端测试通过真实 Python 子进程验证快速创作、草稿列表、内容体检、发布清单、平台列表与 3 类失败降级。

## 7. 常见问题

**Q：安装时报 `ERR_PNPM_GIT_DEP_PREPARE_NOT_ALLOWED`？**
A：请确认安装的是已合并本 v0.7.0 的 `main` 分支。本仓库所有安装期脚本均为空；如果仍遇到，可改用 Release 里的 `.tgz` 安装。

**Q：面板显示「尚未启动」？**
A：本地服务尚未就绪（首次启动可能需要 1–2 秒），点「刷新」；若一直离线，直接对助手说「用 MediaForge 写一篇小红书笔记」触发工具调用，工具会返回具体启动失败原因（例如没有 Python 3.10+）。

**Q：Windows 上没有 `python3` 命令？**
A：插件会依次探测 `py -3`、`python`、`python3`，Windows 官方 Python 安装通常自带 `py` 启动器；也可以设置 `MEDIAFORGE_PYTHON=C:\Python312\python.exe`。

**Q：能不能不上传素材、不配 AI？**
A：可以。默认 `mode=local` 只在本机用规则生成内容包，不调用外部模型、不发送素材；只有显式 `mode=ai` 或在工作台里使用 AI 功能时才调用你配置的接口。

**Q：面板里的 version 和 pip 安装的 MediaForge 版本不一样？**
A：DSH 插件自带独立运行时核心（当前 0.7.0），数据文件默认在 `~/.dsh-mediaforge/mediaforge.sqlite3`，与你在仓库里手动启动的本地服务（默认同端口 8765）共用时会直接复用已有健康服务，不会覆盖数据。
