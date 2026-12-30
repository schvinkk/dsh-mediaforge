// DSH host plugin for MediaForge (小K自媒体工坊).
//
// The plugin registers a small set of model-callable tools that proxy to the
// local MediaForge HTTP API.  When the local service is not running yet, the
// plugin can launch it from the Python source shipped inside this npm bundle
// (no pip install needed for the core feature set), so a fresh
// `dsh plugin add` works out of the box on machines with Python 3.10+.
//
// Every failure path returns an actionable message instead of crashing the
// DSH host process: a creator writing tool must never take DSH down.
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { delimiter, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const name = "dsh-mediaforge";
export const inject = ["tools"];

const PLUGIN_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DEFAULT_BASE_URL = "http://127.0.0.1:8765";
const IS_WINDOWS = process.platform === "win32";

export const PLATFORMS = [
  "wechat",
  "xiaohongshu",
  "douyin",
  "weibo",
  "baijiahao",
  "zhihu",
  "toutiao",
];
export const GOALS = ["tutorial", "opinion", "story", "checklist"];
export const MODES = ["local", "ai"];

const PLATFORM_LABELS = {
  wechat: "微信公众号",
  xiaohongshu: "小红书",
  douyin: "抖音",
  weibo: "微博",
  baijiahao: "百家号",
  zhihu: "知乎",
  toutiao: "今日头条",
};

function trimBaseUrl(value) {
  return String(value || DEFAULT_BASE_URL).replace(/\/+$/, "");
}

function isLoopbackHost(hostname) {
  return hostname === "127.0.0.1" || hostname === "localhost" || hostname === "::1" || hostname === "[::1]";
}

function tail(value, limit = 1200) {
  const text = String(value || "").trim();
  return text.length > limit ? "…" + text.slice(-limit) : text;
}

function errorMessage(error) {
  if (!error) return "未知错误";
  if (error.name === "AbortError" || error.name === "TimeoutError") return "请求超时";
  return String(error.message || error);
}

function textResult(_args, value) {
  return [{ type: "text", text: String(value ?? "") }];
}

function makeTool(options) {
  return {
    name: options.name,
    description: options.description,
    parameters: options.parameters,
    output: {
      schema: { type: "string" },
      render: textResult,
    },
    async execute(args, exec) {
      return options.execute(args ?? {}, exec);
    },
  };
}

function pythonCandidates(env) {
  const explicit = String(env.MEDIAFORGE_PYTHON || "").trim();
  if (explicit) return [{ command: explicit, prefix: [] }];
  if (IS_WINDOWS) {
    return [
      { command: "py", prefix: ["-3"] },
      { command: "python", prefix: [] },
      { command: "python3", prefix: [] },
    ];
  }
  return [
    { command: "python3", prefix: [] },
    { command: "python", prefix: [] },
  ];
}

function inspectPython(candidate, env) {
  try {
    const result = spawnSync(
      candidate.command,
      [
        ...candidate.prefix,
        "-c",
        "import sys; print('%d.%d' % (sys.version_info[0], sys.version_info[1]))",
      ],
      { env, encoding: "utf8", timeout: 5000, windowsHide: true },
    );
    if (result.status !== 0) return null;
    const match = String(result.stdout || "").match(/(\d+)\.(\d+)/);
    if (!match) return null;
    const major = Number(match[1]);
    const minor = Number(match[2]);
    if (major < 3 || (major === 3 && minor < 10)) return null;
    return { ...candidate, version: `${major}.${minor}` };
  } catch {
    return null;
  }
}

export class MediaForgeClient {
  constructor(options = {}) {
    const env = options.env ?? process.env;
    this.env = env;
    this.root = options.root ?? PLUGIN_ROOT;
    this.baseUrl = trimBaseUrl(options.baseUrl ?? env.MEDIAFORGE_API_URL ?? DEFAULT_BASE_URL);
    this.token = String(options.token ?? env.MEDIAFORGE_AUTH_TOKEN ?? "").trim();
    this.logger = options.logger ?? null;
    this.disableAutostart = String(options.disableAutostart ?? (env.MEDIAFORGE_DISABLE_AUTOSTART === "1" ? "1" : "")) === "1";
    this.child = null;
    this.childExit = null;
    this.startPromise = null;
    this.autoStarted = false;
    this.stderrTail = "";
    this.stdoutTail = "";
    this.configError = "";
    let parsed = null;
    try {
      parsed = new URL(this.baseUrl);
    } catch {
      this.configError = `MEDIAFORGE_API_URL 不是有效地址：${this.baseUrl}。请改成例如 http://127.0.0.1:8765 的形式。`;
      this.baseUrl = DEFAULT_BASE_URL;
      try {
        parsed = new URL(this.baseUrl);
      } catch {
        parsed = null;
      }
    }
    this.parsedBase = parsed;
    this.loopback = parsed ? isLoopbackHost(parsed.hostname) : true;
    const urlPort = parsed ? Number(parsed.port || (parsed.protocol === "https:" ? 443 : 80)) : 8765;
    this.port = Number(options.port ?? env.MEDIAFORGE_PORT ?? urlPort);
    this.dbPath =
      String(options.dbPath ?? env.MEDIAFORGE_DB ?? "").trim() ||
      join(homedir(), ".dsh-mediaforge", "mediaforge.sqlite3");
  }

  headers(extra = {}) {
    const headers = { Accept: "application/json", ...extra };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    return headers;
  }

  async fetchWithTimeout(url, init = {}, timeoutMs = 30000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...init, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  async rawHealth(timeoutMs = 1800) {
    try {
      const response = await this.fetchWithTimeout(
        `${this.baseUrl}/api/health`,
        { headers: this.headers(), method: "GET" },
        timeoutMs,
      );
      if (!response.ok) return null;
      const data = await response.json();
      if (data && data.ok === true && typeof data.version === "string") return data;
      return null;
    } catch {
      return null;
    }
  }

  async healthOrNull() {
    return this.rawHealth();
  }

  canAutoStart() {
    return this.loopback && !this.disableAutostart && existsSync(join(this.root, "mediaforge", "__main__.py"));
  }

  async ensureRunning() {
    if (this.disposed) throw new Error("MediaForge 插件已卸载");
    if (this.configError) throw new Error(this.configError);
    const health = await this.rawHealth();
    if (health) return health;
    if (this.startPromise) return this.startPromise;
    if (!this.canAutoStart()) {
      if (!this.loopback) {
        throw new Error(
          `无法连接 ${this.baseUrl} 上的 MediaForge 服务。请确认远程服务已启动，或在 DSH 环境中配置正确的 MEDIAFORGE_API_URL / MEDIAFORGE_AUTH_TOKEN。`,
        );
      }
      if (this.disableAutostart) {
        throw new Error(
          `MediaForge 本地服务未运行（${this.baseUrl}），且已设置 MEDIAFORGE_DISABLE_AUTOSTART=1。请先手动运行：python3 -m mediaforge`,
        );
      }
      throw new Error("MediaForge 本地服务源码缺失，无法自动启动；请重新安装 dsh-mediaforge 插件。");
    }
    this.startPromise = this.startLocalService().finally(() => {
      this.startPromise = null;
    });
    return this.startPromise;
  }

  spawnEnvironment() {
    const env = { ...this.env };
    const existingPythonPath = env.PYTHONPATH ? String(env.PYTHONPATH) : "";
    env.PYTHONPATH = existingPythonPath ? `${this.root}${delimiter}${existingPythonPath}` : this.root;
    env.MEDIAFORGE_HOST = "127.0.0.1";
    env.MEDIAFORGE_PORT = String(this.port);
    env.MEDIAFORGE_DB = this.dbPath;
    env.PYTHONUNBUFFERED = "1";
    if (this.token) env.MEDIAFORGE_AUTH_TOKEN = this.token;
    return env;
  }

  async startLocalService() {
    const env = this.spawnEnvironment();
    const candidates = pythonCandidates(this.env);
    let python = null;
    for (const candidate of candidates) {
      python = inspectPython(candidate, env);
      if (python) break;
    }
    if (!python) {
      const explicit = String(this.env.MEDIAFORGE_PYTHON || "").trim();
      throw new Error(
        explicit
          ? `无法使用 MEDIAFORGE_PYTHON=${explicit} 启动 MediaForge：需要 Python 3.10+ 且路径可执行。`
          : "MediaForge 本地服务未运行，且没有找到 Python 3.10+。可选方案：① 安装 Python 3.10+ 后重试（核心功能只用标准库，无需 pip 安装）；② 手动启动 `python3 -m mediaforge`；③ 把 MEDIAFORGE_API_URL 指向已部署的 MediaForge 服务。",
      );
    }
    if (this.disposed) throw new Error("MediaForge 插件已卸载");
    this.stderrTail = "";
    this.stdoutTail = "";
    this.logger?.info?.(
      `[dsh-mediaforge] 正在启动本地 MediaForge 服务（Python ${python.version}，端口 ${this.port}）`,
    );
    const args = [...python.prefix, "-m", "mediaforge"];
    const child = spawn(python.command, args, {
      cwd: this.root,
      env,
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });
    this.child = child;
    this.childExit = null;
    child.stdout?.on("data", (chunk) => {
      this.stdoutTail = tail(this.stdoutTail + chunk.toString(), 2000);
    });
    child.stderr?.on("data", (chunk) => {
      this.stderrTail = tail(this.stderrTail + chunk.toString(), 3000);
    });
    child.on("error", (error) => {
      this.stderrTail = tail(this.stderrTail + `\n[spawn] ${errorMessage(error)}`, 3000);
    });
    child.on("exit", (code, signal) => {
      this.childExit = { code, signal };
      if (this.child === child) this.child = null;
    });

    const deadline = Date.now() + 12000;
    while (Date.now() < deadline) {
      if (this.disposed) {
        try {
          child.kill();
        } catch {
          /* best effort */
        }
        throw new Error("MediaForge 插件已卸载");
      }
      if (this.childExit) break;
      await new Promise((resolveWait) => setTimeout(resolveWait, 200));
      const health = await this.rawHealth(900);
      if (health) {
        this.autoStarted = true;
        this.logger?.info?.(`[dsh-mediaforge] 本地服务就绪：${this.baseUrl}（v${health.version}）`);
        return health;
      }
    }

    const details = tail(this.stderrTail || this.stdoutTail);
    if (this.child && !this.childExit) {
      try {
        this.child.kill();
      } catch {
        /* best effort */
      }
    }
    this.child = null;
    const exitInfo = this.childExit
      ? `退出码 ${this.childExit.code ?? "null"}${this.childExit.signal ? ` / 信号 ${this.childExit.signal}` : ""}`
      : "启动超时";
    throw new Error(
      `MediaForge 本地服务启动失败（${exitInfo}，端口 ${this.port}）。${details ? `日志：${details}` : "请检查 Python 环境和端口是否被占用。"} 也可以在仓库目录运行 \`python3 -m mediaforge\` 查看完整日志。`,
    );
  }

  disconnect() {
    this.disposed = true;
    const child = this.child;
    this.child = null;
    if (child) {
      try {
        child.kill();
      } catch {
        /* best effort */
      }
    }
  }

  async requestJson(path, options = {}) {
    const { method = "GET", body, timeoutMs = 30000 } = options;
    await this.ensureRunning();
    let response;
    try {
      response = await this.fetchWithTimeout(
        `${this.baseUrl}${path}`,
        {
          method,
          headers: this.headers(body === undefined ? {} : { "Content-Type": "application/json" }),
          body: body === undefined ? undefined : JSON.stringify(body),
        },
        timeoutMs,
      );
    } catch (error) {
      throw new Error(`连接 MediaForge 服务失败（${this.baseUrl}）：${errorMessage(error)}`);
    }
    const raw = await response.text();
    let data = null;
    try {
      data = raw ? JSON.parse(raw) : null;
    } catch {
      data = null;
    }
    if (!response.ok) {
      const detail =
        (data && (data.error || data.detail || data.message)) || tail(raw, 300) || `HTTP ${response.status}`;
      const failure = new Error(String(detail));
      failure.status = response.status;
      throw failure;
    }
    return data;
  }

  async requestText(path, options = {}) {
    const { timeoutMs = 30000 } = options;
    await this.ensureRunning();
    let response;
    try {
      response = await this.fetchWithTimeout(`${this.baseUrl}${path}`, { headers: this.headers(), method: "GET" }, timeoutMs);
    } catch (error) {
      throw new Error(`连接 MediaForge 服务失败（${this.baseUrl}）：${errorMessage(error)}`);
    }
    const raw = await response.text();
    if (!response.ok) {
      let detail = tail(raw, 300) || `HTTP ${response.status}`;
      try {
        const parsed = JSON.parse(raw);
        detail = parsed.error || parsed.detail || detail;
      } catch {
        /* keep raw */
      }
      throw new Error(String(detail));
    }
    return raw;
  }
}

function formatQuickCreate(data, client) {
  const kit = data?.kit || {};
  const draft = data?.draft || {};
  const variant = data?.variant || {};
  const lines = [];
  lines.push(`# MediaForge 内容包已生成`);
  lines.push(`- 草稿 ID：${draft.id ?? "未知"}`);
  lines.push(`- 平台：${kit.platform_label || PLATFORM_LABELS[kit.platform] || kit.platform || "未知"}`);
  lines.push(`- 目标：${kit.goal_label || kit.goal || "通用"}`);
  lines.push(`- 生成方式：${kit.used_ai ? "AI 辅助" : "本地规则（未调用 AI、未上传素材）"}`);
  lines.push(`- 工作台：${client.baseUrl}`);
  if (Array.isArray(kit.titles) && kit.titles.length) {
    lines.push(`\n## 标题备选`);
    kit.titles.slice(0, 6).forEach((title, index) => lines.push(`${index + 1}. ${title}`));
  }
  if (kit.cover_title) lines.push(`\n封面标题：${kit.cover_title}`);
  if (Array.isArray(kit.hooks) && kit.hooks.length) {
    lines.push(`\n## 开头钩子`);
    kit.hooks.forEach((hook, index) => lines.push(`${index + 1}. ${hook}`));
  }
  if (Array.isArray(kit.outline) && kit.outline.length) {
    lines.push(`\n## 结构大纲`);
    kit.outline.forEach((section) => {
      lines.push(`- ${section.heading || "段落"}`);
      (section.points || []).forEach((point) => lines.push(`  - ${point}`));
    });
  }
  if (kit.draft_markdown) {
    lines.push(`\n## 正文初稿`);
    lines.push(kit.draft_markdown);
  }
  if (Array.isArray(kit.card_points) && kit.card_points.length) {
    lines.push(`\n## 图卡要点`);
    kit.card_points.forEach((point, index) => lines.push(`${index + 1}. ${point}`));
  }
  if (Array.isArray(kit.hashtags) && kit.hashtags.length) {
    lines.push(`\n话题标签：${kit.hashtags.join(" ")}`);
  }
  if (kit.first_comment) lines.push(`\n首条评论建议：${kit.first_comment}`);
  if (Array.isArray(kit.publish_tips) && kit.publish_tips.length) {
    lines.push(`\n## 发布提示`);
    kit.publish_tips.forEach((tip) => lines.push(`- ${tip}`));
  }
  if (draft.id && (variant.platform || kit.platform)) {
    const platform = encodeURIComponent(variant.platform || kit.platform);
    lines.push(
      `\n图片素材包（ZIP，含文案/检查清单/封面/图卡）：${client.baseUrl}/api/drafts/${draft.id}/asset-pack?platform=${platform}`,
    );
  }
  if (data?.notice) lines.push(`\n说明：${data.notice}`);
  lines.push(`\n提示：如需修改或发布检查，请打开工作台 ${client.baseUrl}；也可以继续调用 mediaforge_diagnose 做发布前内容体检。`);
  return lines.join("\n");
}

function formatDiagnose(data) {
  const lines = [];
  lines.push(`# 内容发布前体检 · ${data.platform_label || data.platform || "通用"}`);
  lines.push(
    `- 标题字数：${data.title_characters ?? "—"} · 正文字数：${data.body_characters ?? "—"} · 段落：${data.paragraph_count ?? "—"}`,
  );
  const summary = data.summary || {};
  lines.push(
    `- 结果：${summary.issue_count ?? 0} 项提示（需复核 ${summary.review_items ?? 0} · 建议 ${summary.warnings ?? 0} · 信息 ${summary.info ?? 0}）`,
  );
  const issues = Array.isArray(data.issues) ? data.issues : [];
  if (issues.length) {
    lines.push(`\n## 发现的问题`);
    issues.forEach((issue, index) => {
      lines.push(`${index + 1}. [${issue.severity || "info"}] ${issue.message || issue.code}`);
      if (issue.evidence) lines.push(`   - 证据：${issue.evidence}`);
      if (issue.recommendation) lines.push(`   - 建议：${issue.recommendation}`);
    });
  } else {
    lines.push("\n未发现明显的编辑质量提示。");
  }
  if (Array.isArray(data.limitations) && data.limitations.length) {
    lines.push(`\n## 检查边界`);
    data.limitations.forEach((item) => lines.push(`- ${item}`));
  }
  if (data.next_step) lines.push(`\n下一步：${data.next_step}`);
  return lines.join("\n");
}

function formatDrafts(data) {
  const drafts = Array.isArray(data?.drafts) ? data.drafts : [];
  if (!drafts.length) return "MediaForge 里还没有草稿。可以先用 mediaforge_quick_create 生成第一份内容包。";
  const lines = ["# 最近草稿", ""];
  drafts.forEach((draft) => {
    lines.push(`- #${draft.id} · ${draft.title || "未命名"} · ${draft.status || "draft"} · ${draft.model || "—"} · ${draft.created_at || ""}`);
  });
  lines.push("\n可用草稿 ID 在工作台里查看或继续编辑。");
  return lines.join("\n");
}

function formatPlatforms(data) {
  const platforms = Array.isArray(data?.platforms) ? data.platforms : [];
  if (!platforms.length) return "未获取到平台列表。";
  const lines = ["# MediaForge 支持的发布平台", ""];
  platforms.forEach((platform) => {
    lines.push(`- ${platform.id}（${platform.label}）：${platform.format || ""} ${platform.style || ""}`.trim());
  });
  lines.push("\n说明：当前只生成平台适配文案与人工发布清单，不会未经确认自动发布。");
  return lines.join("\n");
}

function formatStatus(client, health, aiStatus) {
  const lines = [];
  lines.push("# MediaForge 状态");
  lines.push(`- 服务：已连接（${client.autoStarted ? "由 DSH 插件自动启动" : "外部/手动启动"}）`);
  lines.push(`- 地址：${client.baseUrl}`);
  lines.push(`- 版本：${health.version || "未知"}`);
  lines.push(`- 数据文件：${client.dbPath}`);
  if (aiStatus) {
    lines.push(
      aiStatus.configured
        ? `- AI 模型：已配置（${aiStatus.model || aiStatus.provider || "OpenAI 兼容接口"}），可使用 mode=ai`
        : "- AI 模型：未配置（不影响使用；mode=local 完全离线可用，可在工作台「设置 → AI 模型」中配置）",
    );
  }
  lines.push("- 已注册工具：mediaforge_quick_create、mediaforge_diagnose、mediaforge_checklist、mediaforge_platforms、mediaforge_list_drafts、mediaforge_status");
  lines.push(`- 打开工作台：${client.baseUrl}`);
  return lines.join("\n");
}

export function createTools(client) {
  return [
    makeTool({
      name: "mediaforge_status",
      description:
        "查看 MediaForge（小K自媒体工坊）本地服务状态、版本、AI 配置与工作台地址。首次调用会自动启动随插件内置的本地服务，无需手动配置。",
      parameters: { type: "object", properties: {}, additionalProperties: false },
      async execute() {
        try {
          const health = await client.ensureRunning();
          let aiStatus = null;
          try {
            aiStatus = await client.requestJson("/api/ai/status");
          } catch {
            aiStatus = null;
          }
          return formatStatus(client, health, aiStatus);
        } catch (error) {
          return `MediaForge 暂时不可用：${errorMessage(error)}`;
        }
      },
    }),
    makeTool({
      name: "mediaforge_quick_create",
      description:
        "用 MediaForge 快速创作一份可直接发布的内容包：输入想法和素材要点，生成 5 个标题、封面标题、开头钩子、结构大纲、完整正文初稿、图卡要点、话题标签、首条评论与发布提示，并保存为草稿。默认 mode=local 使用本地规则（不调用 AI、不产生费用、不上传素材）；只有明确需要 AI 润色且已配置模型时才用 mode=ai。适合小红书、微信公众号、抖音、微博、百家号、知乎、今日头条。",
      parameters: {
        type: "object",
        properties: {
          idea: { type: "string", description: "核心想法/主题，例如「为什么孩子背单词总记不住？」" },
          notes: { type: "string", description: "素材要点，可多行；每行一个具体观点、案例或步骤，生成内容会更贴合你的素材" },
          platform: {
            type: "string",
            enum: PLATFORMS,
            description: "目标平台：wechat 微信公众号 / xiaohongshu 小红书 / douyin 抖音 / weibo 微博 / baijiahao 百家号 / zhihu 知乎 / toutiao 今日头条（默认 xiaohongshu）",
          },
          goal: {
            type: "string",
            enum: GOALS,
            description: "内容目标：tutorial 教程干货 / opinion 观点 / story 故事 / checklist 清单（默认 tutorial）",
          },
          tone: { type: "string", description: "语气风格，例如「温和但直接」「专业克制」「轻松口语」" },
          mode: {
            type: "string",
            enum: MODES,
            description: "local 本地规则（默认，离线可用）或 ai AI 辅助（需要已在工作台配置模型）",
          },
        },
        required: ["idea"],
        additionalProperties: false,
      },
      async execute(args) {
        const payload = {
          idea: String(args.idea || "").trim(),
          notes: args.notes ? String(args.notes) : undefined,
          platform: args.platform || "xiaohongshu",
          goal: args.goal || "tutorial",
          tone: args.tone ? String(args.tone) : undefined,
          mode: args.mode || "local",
        };
        if (!payload.idea) throw new Error("idea 不能为空：请填写你想创作的主题。");
        try {
          const data = await client.requestJson("/api/quick-create", { method: "POST", body: payload, timeoutMs: 120000 });
          return formatQuickCreate(data, client);
        } catch (error) {
          if (error.status === 503 && payload.mode === "ai") {
            throw new Error(
              "MediaForge 还没有配置 AI 模型，无法使用 mode=ai。请改用 mode=local 立即生成本地内容包，或先打开工作台在「设置 → AI 模型」中配置并测试连接。",
            );
          }
          throw new Error(`快速创作失败：${errorMessage(error)}`);
        }
      },
    }),
    makeTool({
      name: "mediaforge_diagnose",
      description:
        "用 MediaForge 对文章/笔记做发布前内容体检：检查标题信息量、夸张绝对化措辞、需核实的数字与时间、段落结构、来源标记等，并返回逐条证据与修改建议。属于编辑质量启发式检查，不代表平台官方审核结果。",
      parameters: {
        type: "object",
        properties: {
          title: { type: "string", description: "标题（可选，但建议提供）" },
          body: { type: "string", description: "正文内容（必填）" },
          platform: {
            type: "string",
            enum: PLATFORMS,
            description: "目标平台（可选，默认 xiaohongshu）",
          },
          source_urls: {
            type: "array",
            items: { type: "string" },
            description: "参考来源链接列表（可选）",
          },
        },
        required: ["body"],
        additionalProperties: false,
      },
      async execute(args) {
        const payload = {
          title: args.title ? String(args.title) : "",
          body: String(args.body || ""),
          platform: args.platform || "xiaohongshu",
          source_urls: Array.isArray(args.source_urls) ? args.source_urls.map(String) : [],
        };
        if (!payload.body.trim()) throw new Error("body 不能为空：请粘贴需要体检的正文。");
        try {
          const data = await client.requestJson("/api/content/diagnose", { method: "POST", body: payload });
          return formatDiagnose(data);
        } catch (error) {
          throw new Error(`内容体检失败：${errorMessage(error)}`);
        }
      },
    }),
    makeTool({
      name: "mediaforge_checklist",
      description:
        "获取指定平台的 MediaForge 人工发布前检查清单（Markdown），覆盖事实核对、来源、版权、隐私、排版预览与平台特定注意事项。不代表平台官方审核规则。",
      parameters: {
        type: "object",
        properties: {
          platform: { type: "string", enum: PLATFORMS, description: "目标平台" },
        },
        required: ["platform"],
        additionalProperties: false,
      },
      async execute(args) {
        const platform = String(args.platform || "");
        if (!PLATFORMS.includes(platform)) throw new Error(`不支持的平台：${platform}。可选：${PLATFORMS.join(" / ")}`);
        try {
          return await client.requestText(`/api/publishing/checklist?platform=${encodeURIComponent(platform)}&format=markdown`);
        } catch (error) {
          throw new Error(`获取发布检查清单失败：${errorMessage(error)}`);
        }
      },
    }),
    makeTool({
      name: "mediaforge_platforms",
      description:
        "列出 MediaForge 支持的 7 个中文发布平台及其内容格式、结构和风格要求，帮助选择合适的目标平台。",
      parameters: { type: "object", properties: {}, additionalProperties: false },
      async execute() {
        try {
          const data = await client.requestJson("/api/platforms");
          return formatPlatforms(data);
        } catch (error) {
          throw new Error(`获取平台列表失败：${errorMessage(error)}`);
        }
      },
    }),
    makeTool({
      name: "mediaforge_list_drafts",
      description: "列出 MediaForge 最近保存的草稿（ID、标题、模型、状态与时间），便于后续诊断、修改或导出素材包。",
      parameters: {
        type: "object",
        properties: {
          limit: { type: "integer", description: "返回条数，默认 10，最大 50" },
        },
        additionalProperties: false,
      },
      async execute(args) {
        const limit = Math.max(1, Math.min(50, Number.parseInt(args.limit ?? 10, 10) || 10));
        try {
          const data = await client.requestJson(`/api/drafts?limit=${limit}`);
          return formatDrafts(data);
        } catch (error) {
          throw new Error(`获取草稿列表失败：${errorMessage(error)}`);
        }
      },
    }),
  ];
}

export function apply(ctx) {
  const client = new MediaForgeClient({ logger: ctx.logger });
  const tools = createTools(client);
  for (const tool of tools) ctx.tools.register(tool);
  if (typeof ctx.effect === "function") {
    ctx.effect(() => () => client.disconnect());
  }
  ctx.logger?.info?.(`[dsh-mediaforge] 已加载：注册 ${tools.length} 个工具，本地服务地址 ${client.baseUrl}`);
  // Warm up the local service in the background so the Web panel and the
  // first tool call work immediately. Failures never block DSH startup.
  void client.ensureRunning().catch((error) => {
    ctx.logger?.warn?.(`[dsh-mediaforge] 本地服务未自动启动：${errorMessage(error)}`);
  });
}

export default { name, inject, apply };
