(async function startMediaForgeWorkspace() {
  const MF_BASE = location.pathname.startsWith("/mediaforge/") ? "/mediaforge" : "";
  const mfPath = (path) => MF_BASE && typeof path === "string" && path.startsWith("/api/")
    ? MF_BASE + path
    : path;
  const siteAccountKey = () => {
    try {
      const account = JSON.parse(localStorage.getItem("xz_acct") || "null");
      return account && typeof account.key === "string" ? account.key : "";
    } catch (_) { return ""; }
  };
  let hostAccountKey = "";
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    let target = typeof input === "string" ? input
      : (input instanceof URL ? input.href : (input instanceof Request ? input.url : ""));
    if (target.startsWith("/api/")) {
      const rewritten = mfPath(target);
      input = input instanceof Request ? new Request(rewritten, input) : rewritten;
      target = rewritten;
    }
    const headers = new Headers(input instanceof Request ? input.headers : undefined);
    new Headers(init.headers || {}).forEach((value, key) => headers.set(key, value));
    if (target.startsWith("/mediaforge/api/") || target.startsWith("/api/")) {
      const key = siteAccountKey() || hostAccountKey;
      if (key) headers.set("Authorization", "Bearer " + key);
    }
    return nativeFetch(input, { ...init, headers, credentials: "same-origin" });
  };
  // Exports (backup / OPML / Markdown / ICS / HTML / checklists / briefs) are plain
  // <a href="/api/..." download> links. A raw navigation cannot send the hosted
  // account key header, so intercept same-origin MediaForge API downloads in the
  // capture phase, fetch them through the authenticated wrapper and save the blob.
  document.addEventListener("click", (event) => {
    const anchor = event.target && event.target.closest ? event.target.closest("a[href]") : null;
    if (!anchor) return;
    const rawHref = anchor.getAttribute("href") || "";
    if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("javascript:")) return;
    if (anchor.target && anchor.target !== "_self") return;
    let linkUrl;
    try { linkUrl = new URL(rawHref, location.href); } catch (_) { return; }
    if (linkUrl.origin !== location.origin) return;
    const isApiPath = linkUrl.pathname.startsWith("/api/") || linkUrl.pathname.startsWith("/mediaforge/api/");
    if (!isApiPath) return;
    event.preventDefault();
    event.stopPropagation();
    const apiPath = linkUrl.pathname.startsWith("/mediaforge/api/")
      ? linkUrl.pathname.slice("/mediaforge".length)
      : linkUrl.pathname;
    const requested = apiPath + linkUrl.search;
    const requestedName = anchor.getAttribute("download") || "";
    const previousText = anchor.textContent;
    anchor.setAttribute("aria-busy", "true");
    if (previousText) anchor.textContent = "正在导出…";
    const restore = () => { anchor.removeAttribute("aria-busy"); if (previousText) anchor.textContent = previousText; };
    window.fetch(requested, { headers: { Accept: "*/*" }, credentials: "same-origin" }).then(async (response) => {
      if (!response.ok) {
        let message = `导出失败（HTTP ${response.status}）`;
        try {
          const raw = await response.text();
          try { const data = JSON.parse(raw); if (data && data.error) message = String(data.error); } catch (_) { if (raw) message = raw.slice(0, 200); }
        } catch (_) {}
        throw new Error(message);
      }
      const blob = await response.blob();
      let filename = requestedName;
      const disposition = response.headers.get("content-disposition") || "";
      const match = disposition.match(/filename\*?=(?:UTF-8''|")?([^";]+)/i);
      if (match && match[1]) {
        const fromHeader = match[1].replace(/"/g, "").trim();
        try { filename = decodeURIComponent(fromHeader); } catch (_) { filename = fromHeader; }
      }
      if (!filename) {
        const tail = apiPath.replace(/\/+$/, "").split("/").filter(Boolean).pop() || "export";
        filename = `mediaforge-${tail}`;
      }
      const objectUrl = URL.createObjectURL(blob);
      const saver = document.createElement("a");
      saver.href = objectUrl; saver.download = filename; saver.style.display = "none";
      document.body.appendChild(saver);
      saver.click();
      saver.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 4000);
      mfToast(`已开始下载：${filename}`);
    }).catch((error) => {
      mfToast(`导出失败：${error && error.message ? error.message : "请稍后重试"}`, true);
    }).finally(restore);
  }, true);

  const authGate = document.querySelector("#auth-gate");
  const sidebar = document.querySelector(".sidebar");
  const workspaceMain = document.querySelector("main");
  const EMBEDDED = window.parent !== window;
  if (EMBEDDED) document.documentElement.classList.add("mf-embed");
  const postToHost = (payload) => {
    if (!EMBEDDED) return;
    try { window.parent.postMessage(payload, location.origin); } catch (_) {}
  };
  const reportHostHeight = () => {
    if (!EMBEDDED || !document.body) return;
    const height = Math.max(
      document.documentElement ? document.documentElement.scrollHeight : 0,
      document.body ? document.body.scrollHeight : 0
    );
    if (height > 0) postToHost({ type: "mf-size", height });
  };
  let hostHeightFrame = 0;
  const scheduleHostHeight = () => {
    if (!EMBEDDED || hostHeightFrame) return;
    hostHeightFrame = requestAnimationFrame(() => { hostHeightFrame = 0; reportHostHeight(); });
  };
  window.addEventListener("message", (event) => {
    if (event.origin !== location.origin) return;
    const data = event.data || {};
    if (data.type === "xkb-account-key") hostAccountKey = typeof data.key === "string" ? data.key : "";
  });
  const currentAccountKey = () => siteAccountKey() || hostAccountKey;
  const lockButton = document.querySelector("#lock-workspace");
  if (lockButton) lockButton.hidden = true;
  const applyHostAuthMode = (visible) => {
    document.title = "小K自媒体工坊 · 创作者工作台";
    if (sidebar) sidebar.hidden = !visible;
    if (workspaceMain) workspaceMain.hidden = !visible;
    if (authGate) authGate.hidden = true;
    if (visible && EMBEDDED) {
      reportHostHeight();
      if ("ResizeObserver" in window && document.body) new ResizeObserver(scheduleHostHeight).observe(document.body);
      if ("MutationObserver" in window && document.body) {
        new MutationObserver(scheduleHostHeight).observe(document.body, { childList: true, subtree: true, characterData: true });
      }
    }
  };
  if (EMBEDDED) {
    window.addEventListener("load", scheduleHostHeight);
    window.addEventListener("resize", scheduleHostHeight);
    document.addEventListener("click", scheduleHostHeight, true);
    applyHostAuthMode(false);
    postToHost({ type: "seam-ready" });
  }
  let hostAuthenticated = !EMBEDDED;
  const keyFromHost = () => {
    if (!EMBEDDED) return Promise.resolve(false);
    if (hostAccountKey) return Promise.resolve(true);
    return new Promise((resolve) => {
      const timer = setTimeout(() => { window.removeEventListener("message", onKey); resolve(!!hostAccountKey); }, 2500);
      function onKey(event) {
        if (event.origin !== location.origin) return;
        const data = event.data || {};
        if (data.type !== "xkb-account-key") return;
        clearTimeout(timer);
        window.removeEventListener("message", onKey);
        hostAccountKey = typeof data.key === "string" ? data.key : "";
        resolve(!!hostAccountKey);
      }
      window.addEventListener("message", onKey);
      postToHost({ type: "seam-ready" });
    });
  };
  postToHost({ type: "seam-ready" });
  const checkHostAuth = async () => {
    const accountKey = currentAccountKey();
    const response = await nativeFetch(mfPath("/api/auth/status"), {
      credentials: "same-origin",
      cache: "no-store",
      headers: accountKey ? { Authorization: "Bearer " + accountKey } : {}
    }).catch(() => null);
    const status = response && response.ok ? await response.json().catch(() => ({})) : { required: true, authenticated: false };
    return status.required ? !!status.authenticated : true;
  };
  if (EMBEDDED) {
    let ok = await keyFromHost();
    if (!ok) ok = await checkHostAuth();
    hostAuthenticated = ok;
    if (!ok) {
      postToHost({ type: "mf-auth", authenticated: false });
      applyHostAuthMode(false);
      return;
    }
    window.__mfHostAuth = true;
    const key = currentAccountKey();
    if (key) {
      try { localStorage.setItem("xz_acct", JSON.stringify({ key })); } catch (_) {}
    }
    applyHostAuthMode(true);
    postToHost({ type: "mf-auth", authenticated: true });
    reportHostHeight();
  } else {
    const ok = await checkHostAuth();
    if (!ok) {
      if (sidebar) sidebar.hidden = true;
      if (workspaceMain) workspaceMain.hidden = true;
      if (authGate) authGate.hidden = false;
      const feedback = document.querySelector("#auth-message");
      const accountKey = currentAccountKey();
      if (feedback) feedback.textContent = accountKey
        ? "主站登录凭据暂不可用，请返回主站重新登录后再打开工作台。"
        : "请先登录「小K的小匣子」主站账号，再重新打开 小K自媒体工坊。";
      const form = document.querySelector("#auth-form");
      if (form) {
        const notice = document.createElement("p");
        notice.className = "auth-message";
        notice.textContent = "小K自媒体工坊 使用主站账号身份，不设第二套工作台密码。";
        form.replaceChildren(
          Object.assign(document.createElement("span"), { className: "eyebrow", textContent: "MAIN SITE ACCOUNT" }),
          Object.assign(document.createElement("h1"), { textContent: "请先登录主站" }),
          notice,
          Object.assign(document.createElement("a"), { href: "/", textContent: "返回小K的小匣子" })
        );
      }
      return;
    }
  }
  const rewriteApiLinks = (root) => {
    if (!MF_BASE || !root) return;
    if (root.nodeType === 1 && root.matches && root.matches('a[href^="/api/"]')) {
      root.setAttribute("href", mfPath(root.getAttribute("href")));
    }
    if (root.querySelectorAll) {
      root.querySelectorAll('a[href^="/api/"]').forEach((link) => {
        link.setAttribute("href", mfPath(link.getAttribute("href")));
      });
    }
  };
  rewriteApiLinks(document);
  if (MF_BASE && document.documentElement) {
    new MutationObserver((records) => {
      records.forEach((record) => record.addedNodes.forEach(rewriteApiLinks));
    }).observe(document.documentElement, { childList: true, subtree: true });
  }

const $ = (selector) => document.querySelector(selector);
let platformProfiles = [];
let itemQuery = "";
let douyinUploadedImages = new Map();
let douyinImagePreviews = new Map();
let douyinPendingIdempotencyKey = null;
let douyinPublishOutcomeUnknown = false;
let wechatPublishOutcomeUnknown = false;
let wechatPendingIdempotencyKey = null;
let wechatCoverMediaId = "";
const message = (text, isError = false) => {
  const el = $("#source-message");
  if (el) { el.textContent = text; el.className = isError ? "message error" : "message"; }
};
async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { const raw = String(data.error || `HTTP ${response.status}`); const error = new Error(mfFriendlyError(raw)); error.rawMessage = raw; error.status = response.status; error.data = data; throw error; }
  return data;
}
function safeText(value) { return String(value ?? ""); }
const analyticsMetricLabels = {
  impressions: "曝光", views: "播放", reads: "阅读量", readers: "阅读人数", likes: "点赞",
  comments: "评论", shares: "分享次数", sharers: "分享人数", saves: "收藏",
  followers: "粉丝", profile_visits: "主页访问", clicks: "点击"
};
function renderCreatorAnalytics(records) {
  const root = $("#analytics-archive-results");
  if (!root) return;
  root.replaceChildren();
  if (!records.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "没有符合筛选条件的已归档记录。";
    root.append(empty);
    return;
  }
  const table = document.createElement("table");
  table.className = "analytics-table";
  const headers = ["日期", "平台", "账号", "作品", "指标", "数值", "单位", "数据来源"];
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const value of headers) {
    const th = document.createElement("th");
    th.textContent = value;
    headerRow.append(th);
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  for (const record of records) {
    const row = document.createElement("tr");
    const values = [
      record.published_date, record.platform, record.account_label || "未注明",
      record.post_title || record.post_id || "账号级指标",
      analyticsMetricLabels[record.metric_name] || record.metric_name,
      String(record.metric_value), record.metric_unit, record.source
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = safeText(value);
      row.append(cell);
    }
    body.append(row);
  }
  table.append(head, body);
  root.append(table);
}
async function loadCreatorAnalytics() {
  const query = new URLSearchParams();
  const platform = $("#analytics-filter-platform")?.value;
  const start = $("#analytics-filter-start")?.value;
  const end = $("#analytics-filter-end")?.value;
  if (platform) query.set("platform", platform);
  if (start) query.set("start_date", start);
  if (end) query.set("end_date", end);
  try {
    const data = await api("/api/analytics" + (query.toString() ? "?" + query.toString() : ""));
    renderCreatorAnalytics(data.records || []);
  } catch (error) {
    $("#analytics-archive-results").textContent = error.message;
  }
}
function appendAnalyticsTable(root, headers, rows) {
  if (!rows.length) return;
  const table = document.createElement("table");
  table.className = "analytics-table";
  const head = document.createElement("thead");
  const headerRow = document.createElement("tr");
  for (const label of headers) {
    const cell = document.createElement("th");
    cell.textContent = label;
    headerRow.append(cell);
  }
  head.append(headerRow);
  const body = document.createElement("tbody");
  for (const values of rows) {
    const row = document.createElement("tr");
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = safeText(value);
      row.append(cell);
    }
    body.append(row);
  }
  table.append(head, body);
  root.append(table);
}
async function loadAnalyticsPerformance() {
  const summary = $("#analytics-performance-summary");
  const posts = $("#analytics-post-performance");
  const button = $("#analytics-performance-run");
  if (!summary || !posts) return;
  const query = new URLSearchParams();
  const platform = $("#analytics-filter-platform")?.value;
  const start = $("#analytics-filter-start")?.value;
  const end = $("#analytics-filter-end")?.value;
  if (platform) query.set("platform", platform);
  if (start) query.set("start_date", start);
  if (end) query.set("end_date", end);
  if (button) button.disabled = true;
  summary.textContent = "正在分析已归档指标…";
  posts.replaceChildren();
  try {
    const report = await api("/api/analytics/performance" + (query.toString() ? "?" + query.toString() : ""));
    summary.replaceChildren();
    const count = document.createElement("p");
    count.textContent = "纳入 " + report.observation_count + " 条观测记录；" + report.metric_groups.length + " 个同口径指标组。";
    summary.append(count);
    appendAnalyticsTable(summary,
      ["平台", "账号", "指标", "单位", "观测数", "均值", "最新值", "最新日期"],
      report.metric_groups.map(item => [
        item.platform, item.account_label || "未注明", analyticsMetricLabels[item.metric_name] || item.metric_name,
        item.metric_unit, item.observations, item.average_value, item.latest_value, item.latest_date
      ]));
    const title = document.createElement("h5");
    title.textContent = "作品表现（按指标分别排序）";
    posts.append(title);
    appendAnalyticsTable(posts,
      ["平台", "作品", "指标", "单位", "观测数", "均值", "最新值", "最新日期"],
      report.post_performance.map(item => [
        item.platform, item.post_title || item.post_id || "未命名作品",
        analyticsMetricLabels[item.metric_name] || item.metric_name, item.metric_unit,
        item.observations, item.average_value, item.latest_value, item.latest_date
      ]));
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = report.notice + " " + report.methodology.limitations;
    posts.append(note);
    if (!report.observation_count) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "当前筛选条件下没有数据，先导入创作者中心导出的指标。";
      summary.append(empty);
    }
  } catch (error) {
    summary.textContent = error.message;
  } finally {
    if (button) button.disabled = false;
  }
}
async function importCreatorAnalytics() {
  const status = $("#analytics-import-status");
  const button = $("#analytics-import-submit");
  try {
    const payload = JSON.parse($("#analytics-import-json").value);
    const records = Array.isArray(payload) ? payload : payload.records;
    if (!Array.isArray(records)) throw new Error("JSON 顶层必须是 records 数组，或直接提供数组。");
    button.disabled = true;
    status.textContent = "正在校验并保存 " + records.length + " 条指标记录…";
    const result = await api("/api/analytics/import", {
      method: "POST", body: JSON.stringify({ records })
    });
    status.textContent = "收到 " + result.import.received + " 条，新增 "
      + result.import.inserted + " 条，重复跳过 " + result.import.duplicates
      + " 条。来源类型：人工/用户导入。";
    await loadCreatorAnalytics();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    if (button) button.disabled = false;
  }
}
const calendarStatusLabels = {
  planned: "计划中", ready: "准备完成", published: "已发布（人工记录）", cancelled: "已取消"
};
const calendarPlatformLabels = {
  wechat: "微信公众号", xiaohongshu: "小红书", douyin: "抖音",
  weibo: "微博", baijiahao: "百家号", zhihu: "知乎", toutiao: "今日头条"
};
function toLocalDateTimeInput(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}
async function loadCalendar() {
  const root = $("#calendar-list");
  if (!root) return;
  const query = new URLSearchParams();
  const start = $("#calendar-start")?.value;
  const end = $("#calendar-end")?.value;
  const status = $("#calendar-status")?.value;
  const platform = $("#calendar-filter-platform")?.value;
  if (start) query.set("start_date", start);
  if (end) query.set("end_date", end);
  if (status) query.set("status", status);
  if (platform) query.set("platform", platform);
  root.textContent = "正在读取内容计划…";
  try {
    const result = await api("/api/calendar" + (query.toString() ? "?" + query.toString() : ""));
    root.replaceChildren();
    if (!result.entries.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "当前筛选条件下没有计划。可以从选题卡片加入，或在上方新建计划。";
      root.append(empty);
      return;
    }
    for (const entry of result.entries) {
      const card = document.createElement("article");
      card.className = "calendar-entry";
      const heading = document.createElement("div");
      heading.className = "calendar-entry-heading";
      const title = document.createElement("b");
      title.textContent = entry.title;
      const dateLabel = document.createElement("small");
      dateLabel.textContent = new Date(entry.scheduled_at).toLocaleString();
      heading.append(title, dateLabel);
      const meta = document.createElement("small");
      meta.className = "muted";
      meta.textContent = (calendarPlatformLabels[entry.platform] || "未指定平台")
        + " · " + (calendarStatusLabels[entry.status] || entry.status)
        + (entry.topic_id ? " · 选题 #" + entry.topic_id : "")
        + (entry.draft_id ? " · 草稿 #" + entry.draft_id : "");
      const notes = document.createElement("p");
      notes.textContent = entry.notes || "暂无备注";
      notes.className = "calendar-entry-notes";
      const controls = document.createElement("div");
      controls.className = "calendar-entry-controls";
      const schedule = document.createElement("input");
      schedule.type = "datetime-local";
      schedule.value = toLocalDateTimeInput(entry.scheduled_at);
      schedule.setAttribute("aria-label", "调整预计发布时间");
      const state = document.createElement("select");
      state.setAttribute("aria-label", "计划状态");
      for (const value of ["planned", "ready", "published", "cancelled"]) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = calendarStatusLabels[value];
        state.append(option);
      }
      state.value = entry.status;
      const save = document.createElement("button");
      save.type = "button";
      save.textContent = "保存调整";
      save.addEventListener("click", async () => {
        if (!schedule.value) return;
        save.disabled = true;
        try {
          await api("/api/calendar/" + entry.id, {
            method: "PUT",
            body: JSON.stringify({
              scheduled_at: new Date(schedule.value).toISOString(),
              status: state.value
            })
          });
          await loadCalendar();
        } catch (error) {
          message("日历更新失败：" + error.message, true);
        } finally { save.disabled = false; }
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "button-secondary";
      remove.textContent = "删除";
      remove.addEventListener("click", async () => {
        if (!window.confirm("删除这条内容计划？此操作不会删除关联选题或草稿。")) return;
        remove.disabled = true;
        try {
          await api("/api/calendar/" + entry.id, { method: "DELETE" });
          await loadCalendar();
        } catch (error) {
          message("日历删除失败：" + error.message, true);
        } finally { remove.disabled = false; }
      });
      controls.append(schedule, state, save, remove);
      card.append(heading, meta, notes, controls);
      root.append(card);
    }
  } catch (error) {
    root.textContent = error.message;
  }
}
async function loadDashboard() {
  const data = await api("/api/dashboard/summary");
  for (const [selector, value] of [["#source-count", data.sources_enabled], ["#item-total", data.items_total], ["#article-total", data.articles_imported], ["#draft-total", data.drafts_saved]]) {
    const el = $(selector);
    if (el) el.textContent = value;
  }
}
async function loadSources() {
  const data = await api("/api/sources");
  const list = $("#source-list");
  if (!data.sources.length) { list.innerHTML = '<span class="muted">还没有来源。添加一个公开 RSS / Atom 地址开始采集。</span>'; }
  else {
    list.replaceChildren(...data.sources.map(source => {
      const row = document.createElement("div"); row.className = "source-row";
      const info = document.createElement("div");
      const name = document.createElement("b"); name.textContent = safeText(source.name);
      const url = document.createElement("small"); url.textContent = safeText(source.url);
      const status = document.createElement("small"); status.className = source.last_error ? "error-text" : "muted";
      status.textContent = source.last_error ? "上次同步失败：" + source.last_error : source.last_fetched_at ? "上次同步：" + source.last_fetched_at : "尚未同步";
      info.append(name, url, status);
      const toggle = document.createElement("button"); toggle.type = "button"; toggle.textContent = source.enabled ? "停用" : "启用";
      toggle.addEventListener("click", async () => {
        toggle.disabled = true;
        try {
          await api(`/api/sources/${source.id}`, { method: "PUT", body: JSON.stringify({ enabled: !source.enabled }) });
          await loadSources();
        } catch (error) { message(error.message, true); }
        finally { toggle.disabled = false; }
      });
      const button = document.createElement("button"); button.type = "button"; button.textContent = "同步"; button.disabled = !source.enabled;
      button.addEventListener("click", async () => {
        button.disabled = true;
        try { const result = await api(`/api/sources/${source.id}/sync`, { method: "POST" }); message(result.status === "not_modified" ? "来源没有更新。" : `同步完成，新增 ${result.inserted} 条内容。`); await refresh(); }
        catch (error) { message(error.message, true); }
        finally { button.disabled = false; }
      });
      row.append(info, toggle, button); return row;
    }));
  }
  const count = $("#source-count"); if (count) count.textContent = data.sources.length;
}
async function loadItems() {
  const data = await api("/api/items?limit=30");
  const list = $("#item-list"); $("#item-count").textContent = `${data.items.length} 条`;
  if (!data.items.length) { list.innerHTML = '<span class="muted">同步来源后，采集到的文章会显示在这里。</span>'; return; }
  list.replaceChildren(...data.items.map(item => {
    const row = document.createElement("article"); row.className = "item-row";
    const title = document.createElement("a"); title.textContent = safeText(item.title); title.href = safeText(item.url); title.target = "_blank"; title.rel = "noopener noreferrer";
    const summary = document.createElement("p"); summary.textContent = safeText(item.summary);
    const meta = document.createElement("small"); meta.textContent = `${safeText(item.source_name)} · ${safeText(item.published_at || item.fetched_at)}`;
    row.append(title, summary, meta); return row;
  }));
}
async function loadPlatforms() {
  const data = await api("/api/platforms"); platformProfiles = data.platforms || [];
}
function renderDraft(draft, noticeText) {
  const viewer = $("#draft-output"); viewer.replaceChildren();
  const title = document.createElement("input"); title.value = draft.title; title.maxLength = 300; title.className = "draft-title-input";
  const body = document.createElement("textarea"); body.value = draft.body_markdown; body.rows = 18; body.className = "draft-body-editor";
  const note = document.createElement("small"); note.textContent = noticeText;
  const controls = document.createElement("div"); controls.className = "variant-controls";
  const save = document.createElement("button"); save.type = "button"; save.textContent = "保存草稿";
  const download = document.createElement("a"); download.href = `/api/drafts/${draft.id}/export`; download.download = `mediaforge-draft-${draft.id}.md`; download.textContent = "下载 Markdown";
  const select = document.createElement("select");
  for (const profile of platformProfiles) {
    const option = document.createElement("option"); option.value = profile.id; option.textContent = profile.label; select.append(option);
  }
  const variantButton = document.createElement("button"); variantButton.type = "button"; variantButton.textContent = "生成平台版本（AI）";
  const localVariantButton = document.createElement("button"); localVariantButton.type = "button"; localVariantButton.className = "ghost-btn"; localVariantButton.textContent = "本地适配（免 AI）"; localVariantButton.title = "按平台结构规则自动重组你的草稿，不需要配置模型";
  const output = document.createElement("div"); output.className = "variant-output";
  save.addEventListener("click", async () => {
    save.disabled = true;
    try {
      const result = await api(`/api/drafts/${draft.id}`, {
        method: "PUT",
        body: JSON.stringify({ title: title.value, body_markdown: body.value })
      });
      draft.title = result.draft.title; draft.body_markdown = result.draft.body_markdown;
      if (typeof mfCurrentDraft !== "undefined" && mfCurrentDraft && mfCurrentDraft.id === draft.id) mfCurrentDraft = draft;
      note.textContent = result.notice || "草稿已保存。";
      mfToast("草稿已保存，修订已记录");
      loadDraftLibrary().catch(() => {});
    } catch (error) { note.textContent = error.message; mfToast(error.message, true); }
    finally { save.disabled = false; }
  });
  const runVariant = async (mode, trigger) => {
    trigger.disabled = true;
    try {
      const payload = { platform: select.value };
      if (mode === "local") payload.mode = "local";
      const result = await api(`/api/drafts/${draft.id}/variants`, {
        method: "POST", body: JSON.stringify(payload)
      });
      const platformLabel = select.options[select.selectedIndex]?.text || select.value;
      const label = document.createElement("b"); label.textContent = `${mode === "local" ? "本地适配版本" : "平台版本"} · ${platformLabel}`;
      const variant = document.createElement("pre"); variant.textContent = result.variant.body_markdown;
      const variantNote = document.createElement("small"); variantNote.textContent = result.notice;
      const exportVariant = document.createElement("a"); exportVariant.href = `/api/draft-variants/${result.variant.id}/export`; exportVariant.download = `mediaforge-${select.value}-${draft.id}.md`; exportVariant.textContent = "下载平台版本 Markdown";
      const checklist = document.createElement("a");
      checklist.href = `/api/publishing/checklist?platform=${encodeURIComponent(select.value)}`;
      checklist.download = `mediaforge-${select.value}-publishing-checklist.md`;
      checklist.textContent = "下载人工发布检查清单";
      output.replaceChildren(label, variant, variantNote, exportVariant, checklist);
      mfToast(result.notice || "平台版本已生成");
    } catch (error) { note.textContent = mfFriendlyError(error.message); mfToast(mfFriendlyError(error.message), true); }
    finally { trigger.disabled = false; }
  };
  variantButton.addEventListener("click", () => runVariant("ai", variantButton));
  localVariantButton.addEventListener("click", () => runVariant("local", localVariantButton));
  const scheduleDraft = document.createElement("button");
  scheduleDraft.type = "button";
  scheduleDraft.textContent = "安排草稿发布";
  scheduleDraft.addEventListener("click", () => {
    $("#calendar-title").value = title.value.trim() || draft.title;
    $("#calendar-topic-id").value = draft.topic_id || "";
    $("#calendar-draft-id").value = draft.id;
    $("#calendar-platform").value = select.value || "";
    $("#calendar").scrollIntoView({ behavior: "smooth", block: "start" });
    $("#calendar-scheduled-at").focus();
  });
  controls.append(save, download, select, variantButton, localVariantButton, scheduleDraft);
  if (draft.research_analysis_id) {
    const researchProvenance = document.createElement("a");
    researchProvenance.href = `/api/research-analyses/${draft.research_analysis_id}/export.md`;
    researchProvenance.download = `mediaforge-draft-${draft.id}-research-evidence.md`;
    researchProvenance.textContent = "下载此草稿使用的研究证据报告";
    viewer.append(title, controls, body, note, researchProvenance, output);
  } else {
    viewer.append(title, controls, body, note, output);
  }
}
async function loadAIStatus() {
  let data = { configured: false };
  try { data = await api("/api/ai/status"); } catch (_) {}
  const el = $("#ai-status");
  if (el) {
    if (data.configured) {
      const sourceLabel = data.source === "local_settings" ? "本机配置" : data.source === "environment" ? "环境变量" : "";
      el.textContent = "已连接 · " + safeText(data.model) + (sourceLabel ? `（${sourceLabel}）` : "");
    } else {
      el.textContent = "未连接模型 · 可用本地写作";
    }
    if (data.error) el.title = data.error;
  }
  const banner = $("#ai-setup-banner");
  if (banner) banner.hidden = Boolean(data.configured);
  return data;
}
async function loadProfile() {
  const data = await api("/api/profile"); const p = data.profile;
  $("#profile-niche").value = p.niche || "";
  $("#profile-audience").value = p.audience || "";
  $("#profile-tone").value = p.tone || "";
  $("#profile-keywords").value = (p.keywords || []).join(", ");
  $("#profile-excluded").value = (p.excluded_keywords || []).join(", ");
}
async function loadTopics() {
  const statusFilter = $("#topic-filter")?.value || "";
  const data = await api("/api/topics" + (statusFilter ? "?status=" + encodeURIComponent(statusFilter) : "")); const list = $("#topic-list");
  if (!data.topics.length) { list.innerHTML = '<span class="muted">暂无选题。先去「热点雷达」同步内容、在「我的赛道」填好画像，再点「生成选题候选」。</span>'; return; }
  list.replaceChildren(...data.topics.map(topic => {
    const row = document.createElement("article"); row.className = "topic-row";
    const statusLabels = { suggested: "待处理", saved: "已收藏", in_progress: "创作中", done: "已完成", dismissed: "已忽略" };
    const status = document.createElement("small"); status.className = "topic-status"; status.textContent = statusLabels[topic.status] || topic.status;
    const top = document.createElement("div"); top.className = "topic-top";
    const title = document.createElement("b"); title.textContent = safeText(topic.title);
    const isManual = Boolean(topic.score_breakdown && topic.score_breakdown.manual) || String(topic.source_url || "").startsWith("manual://");
    const score = document.createElement("span"); score.className = "topic-score"; score.textContent = isManual ? "手动灵感" : `规则分 ${topic.score}/100`;
    top.append(title, status, score);
    const angle = document.createElement("p"); angle.textContent = safeText(topic.suggested_angle);
    const why = document.createElement("small"); why.textContent = safeText(topic.rationale);
    const source = isManual ? document.createElement("span") : document.createElement("a");
    if (isManual) { source.className = "tag"; source.textContent = "来自快速创作"; }
    else { source.href = safeText(topic.source_url); source.target = "_blank"; source.rel = "noopener noreferrer"; source.textContent = "查看来源"; }
    const brief = document.createElement("a"); brief.href = `/api/topics/${topic.id}/brief?format=markdown`; brief.download = `mediaforge-topic-${topic.id}-brief.md`; brief.textContent = "导出研究简报";
    const outlineButton = document.createElement("button");
    outlineButton.type = "button";
    outlineButton.className = "primary-btn";
    outlineButton.textContent = "先写本地提纲（免 AI）";
    outlineButton.title = "不用配置模型，按选题来源和你的账号画像生成一份可编辑的写作提纲";
    outlineButton.addEventListener("click", async () => {
      outlineButton.disabled = true;
      try {
        const result = await api(`/api/topics/${topic.id}/outline`, { method: "POST", body: JSON.stringify({}) });
        await loadPlatforms();
        renderDraft(result.draft, result.notice || "已生成本地提纲，并保存为可编辑草稿。");
        $("#editor").scrollIntoView({ behavior: "smooth", block: "start" });
        mfToast("本地提纲已保存为草稿，可以开始补充内容");
      } catch (error) { $("#topic-message").textContent = mfFriendlyError(error.message); }
      finally { outlineButton.disabled = false; }
    });
    const draftButton = document.createElement("button"); draftButton.type = "button"; draftButton.className = "ghost-btn"; draftButton.textContent = "AI 写稿";
    draftButton.title = "连接 AI 模型后，一键生成完整草稿初稿";
    draftButton.addEventListener("click", async () => {
      draftButton.disabled = true;
      try {
        const result = await api("/api/drafts/generate", { method: "POST", body: JSON.stringify({ topic_id: topic.id }) });
        await loadPlatforms();
        renderDraft(result.draft, result.notice);
        $("#editor").scrollIntoView({ behavior: "smooth", block: "start" });
      } catch (error) { $("#topic-message").textContent = mfFriendlyError(error.message); }
      finally { draftButton.disabled = false; }
    });
    const evidenceDraftButton = document.createElement("button");
    evidenceDraftButton.type = "button";
    evidenceDraftButton.textContent = "根据证据分析生成草稿";
    evidenceDraftButton.addEventListener("click", async () => {
      evidenceDraftButton.disabled = true;
      try {
        const result = await api("/api/drafts/generate", {
          method: "POST",
          body: JSON.stringify({
            topic_id: topic.id,
            use_latest_research_analysis: true,
            instruction: "优先处理证据冲突、未知项和限制条件。保留原始来源链接；没有足够证据的事实标记为待核实，不要写成确定结论。"
          })
        });
        await loadPlatforms();
        renderDraft(result.draft, result.notice);
        $("#editor").scrollIntoView({ behavior: "smooth", block: "start" });
      } catch (error) {
        $("#topic-message").textContent = error.message;
      } finally { evidenceDraftButton.disabled = false; }
    });
    const actions = document.createElement("div"); actions.className = "topic-actions";
    for (const [value, label] of [["saved", "收藏"], ["in_progress", "开始创作"], ["done", "完成"], ["dismissed", "忽略"]]) {
      const action = document.createElement("button"); action.type = "button"; action.textContent = label;
      action.addEventListener("click", async () => {
        action.disabled = true;
        try {
          await api(`/api/topics/${topic.id}`, { method: "PUT", body: JSON.stringify({ status: value }) });
          await loadTopics();
        } catch (error) { $("#topic-message").textContent = error.message; }
        finally { action.disabled = false; }
      });
      actions.append(action);
    }
    const researchButton = document.createElement("button");
    researchButton.type = "button";
    researchButton.textContent = "AI 证据分析";
    const researchOutput = document.createElement("div");
    researchOutput.className = "research-analysis-output";
    researchButton.addEventListener("click", async () => {
      researchButton.disabled = true;
      researchOutput.textContent = "正在整理已采集来源中的主张与原文摘录…";
      try {
        const result = await api(`/api/topics/${topic.id}/brief/analyze`, {
          method: "POST", body: "{}"
        });
        const analysis = result.analysis;
        researchOutput.replaceChildren();
        const notice = document.createElement("p");
        notice.className = "hint";
        notice.textContent = result.notice;
        researchOutput.append(notice);
        const summary = document.createElement("p");
        summary.textContent = `整理了 ${analysis.claims.length} 条主张，使用 ${analysis.source_observation_count} 条来源观测。`;
        researchOutput.append(summary);
        if (result.record?.id) {
          const saved = document.createElement("small");
          saved.textContent = `已保存到本地分析历史 · #${result.record.id} · ${result.record.created_at}`;
          const savedLink = document.createElement("a");
          savedLink.href = `/api/research-analyses/${result.record.id}`;
          savedLink.target = "_blank";
          savedLink.rel = "noopener noreferrer";
          savedLink.textContent = "查看已保存的完整分析 JSON";
          const markdownLink = document.createElement("a");
          markdownLink.href = `/api/research-analyses/${result.record.id}/export.md`;
          markdownLink.download = `mediaforge-research-analysis-${result.record.id}.md`;
          markdownLink.textContent = "下载研究分析 Markdown 报告";
          researchOutput.append(saved, savedLink, markdownLink);
        }
        const labels = {
          excerpt_supports_multiple_sources: "多个来源摘要有摘录支持（仍需核验）",
          excerpt_supports_single_source: "单一来源摘要有摘录支持",
          excerpt_conflict: "来源摘要存在冲突",
          excerpt_contradicts_claim: "来源摘要与主张相反",
          insufficient_excerpt: "摘要证据不足",
          opinion_or_uncertain: "观点、预测或不确定内容"
        };
        for (const claim of analysis.claims || []) {
          const card = document.createElement("section");
          card.className = "research-claim";
          const title = document.createElement("b");
          title.textContent = claim.claim;
          const status = document.createElement("small");
          status.textContent = labels[claim.assessment] || claim.assessment;
          card.append(title, status);
          for (const evidence of [
            ...(claim.supporting_evidence || []).map(item => ({ ...item, kind: "摘录支持" })),
            ...(claim.contradicting_evidence || []).map(item => ({ ...item, kind: "反向摘录" }))
          ]) {
            const line = document.createElement("p");
            line.textContent = `${evidence.kind} · ${evidence.source_name}：${evidence.quote}`;
            const link = document.createElement("a");
            link.href = evidence.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = "打开来源";
            line.append(" ", link);
            card.append(line);
          }
          if (claim.caveat) {
            const caveat = document.createElement("small");
            caveat.textContent = "限制条件：" + claim.caveat;
            card.append(caveat);
          }
          researchOutput.append(card);
        }
        for (const [headingText, values] of [
          ["待确认问题", analysis.unresolved_questions],
          ["后续核查", analysis.follow_up_checks]
        ]) {
          if (!values?.length) continue;
          const section = document.createElement("p");
          section.textContent = headingText + "：" + values.join("；");
          researchOutput.append(section);
        }
        const limitation = document.createElement("small");
        limitation.textContent = analysis.notice;
        researchOutput.append(limitation);
      } catch (error) {
        researchOutput.textContent = error.message;
      } finally { researchButton.disabled = false; }
    });
    const researchHistoryButton = document.createElement("button");
    researchHistoryButton.type = "button";
    researchHistoryButton.textContent = "查看分析历史";
    const researchHistory = document.createElement("div");
    researchHistory.className = "research-analysis-history";
    researchHistoryButton.addEventListener("click", async () => {
      researchHistoryButton.disabled = true;
      researchHistory.textContent = "正在读取本地分析历史…";
      try {
        const history = await api(`/api/topics/${topic.id}/brief/analyses`);
        researchHistory.replaceChildren();
        if (!history.analyses.length) {
          researchHistory.textContent = "该选题还没有保存过 AI 证据分析。";
          return;
        }
        const heading = document.createElement("b");
        heading.textContent = `已保存 ${history.count} 次分析`;
        researchHistory.append(heading);
        for (const record of history.analyses) {
          const item = document.createElement("div");
          item.className = "research-history-item";
          const details = document.createElement("small");
          details.textContent = `#${record.id} · ${record.created_at} · ${record.model} · ${record.source_observation_count} 条来源 · ${record.claim_count} 条主张`;
          const open = document.createElement("a");
          open.href = `/api/research-analyses/${record.id}`;
          open.target = "_blank";
          open.rel = "noopener noreferrer";
          open.textContent = "打开完整分析记录";
          item.append(details, open);
          researchHistory.append(item);
        }
      } catch (error) {
        researchHistory.textContent = error.message;
      } finally { researchHistoryButton.disabled = false; }
    });
    const scheduleButton = document.createElement("button");
    scheduleButton.type = "button";
    scheduleButton.textContent = "加入内容日历";
    scheduleButton.addEventListener("click", () => {
      $("#calendar-title").value = topic.title;
      $("#calendar-topic-id").value = topic.id;
      $("#calendar").scrollIntoView({ behavior: "smooth", block: "start" });
      $("#calendar-scheduled-at").focus();
    });
    const moreToggle = document.createElement("button");
    moreToggle.type = "button";
    moreToggle.className = "link-btn topic-more-toggle";
    moreToggle.textContent = "更多操作 ▾";
    moreToggle.setAttribute("aria-expanded", "false");
    const primary = document.createElement("div"); primary.className = "topic-primary";
    primary.append(outlineButton, draftButton, moreToggle);
    const more = document.createElement("div"); more.className = "topic-more"; more.hidden = true;
    more.append(source, brief, evidenceDraftButton, researchButton, researchHistoryButton, scheduleButton, actions);
    moreToggle.addEventListener("click", () => {
      more.hidden = !more.hidden;
      moreToggle.textContent = more.hidden ? "更多操作 ▾" : "收起操作 ▴";
      moreToggle.setAttribute("aria-expanded", String(!more.hidden));
    });
    row.append(top, angle, why, primary, more, researchOutput, researchHistory); return row;
  }));
}
async function loadArticleAnalysis() {
  const data = await api("/api/profile/analysis"); const a = data.analysis;
  const el = $("#article-analysis");
  if (!a.sample_count) { el.textContent = "尚未导入历史文章。"; return; }
  const terms = (a.frequent_terms || []).slice(0, 8).map(x => x.term).join("、");
  const signature = a.style_signature || {};
  const articleLengths = signature.article_characters || {};
  const paragraphLengths = signature.paragraph_characters || {};
  const sentenceLengths = signature.sentence_characters || {};
  const structure = signature.structure || {};
  const voice = signature.voice || {};
  const engagement = signature.engagement || {};
  const platforms = Object.entries(signature.platform_distribution || {})
    .map(([platform, count]) => platform + " " + count + " 篇").join("、");
  el.style.whiteSpace = "pre-line";
  el.textContent = [
    `样本：${a.sample_count} 篇 · ${a.total_characters} 字 · 文章长度中位数 ${articleLengths.median ?? "—"} 字`,
    `结构：平均每篇 ${structure.average_paragraphs_per_article ?? "—"} 段 · 段落中位数 ${paragraphLengths.median ?? "—"} 字 · 句子中位数 ${sentenceLengths.median ?? "—"} 字`,
    `段落分布：长段落 ${structure.long_paragraph_share_percent ?? "—"}% · 短段落 ${structure.short_paragraph_share_percent ?? "—"}% · 列表段落 ${structure.list_like_paragraphs ?? 0}`,
    `表达线索：第一人称 ${voice.first_person_mentions_per_1000_chars ?? "—"}/千字 · 第二人称 ${voice.second_person_mentions_per_1000_chars ?? "—"}/千字`,
    `互动线索：问句开头 ${engagement.question_opening_articles ?? 0} 篇 · CTA 结尾 ${engagement.cta_ending_articles ?? 0} 篇（${engagement.cta_ending_share_percent ?? 0}%）`,
    `导入平台：${platforms || "未注明"}`,
    `高频词：${terms || "暂无"}`,
    signature.notice || a.notice || ""
  ].join("\\n");
}
async function loadIntegrations() {
  const data = await api("/api/integrations");
  const root = $("#integration-list");
  const labels = {
    not_verified: "尚未核实",
    account_and_image_text_publish_implemented: "OAuth、基础资料读取与图文投稿已接通",
    direct_api_publish_and_analytics_implemented: "公众号 API、草稿发布与统计接口已接通",
    configuration_required: "等待平台应用配置", 
    not_confirmed: "尚未确认",
    documented: "官方文档已记录",
    official_api_review_required: "需要核对官方权限",
    documented_with_account_permissions: "有官方接口，需账号权限",
    documented_account_eligibility_required: "有发布接口，需账号资格",
    documented_permission_scoped: "有权限范围接口",
    documented_application_permission_and_user_consent: "需应用审核与用户授权",
    documented_basic_profile: "已记录基础资料接口",
    documented_service_entitlement_required: "需开通平台服务",
    documented_service_entitlement_and_quota: "需服务资格与额度",
    creator_analytics_documented: "有创作者数据接口",
    documented_scope_dependent: "依授权范围而定",
    documented_for_authorized_video_account: "授权视频账号可读取",
    documented_video_playback_and_interaction: "可读取视频播放/互动数据",
    video_only_documented: "仅有视频发布接口",
    not_supported_in_reviewed_solution: "当前方案不支持",
    video_upload_documented: "有视频上传接口"
  };
  const cards = (data.integrations || []).map(provider => {
    const card = document.createElement("section"); card.className = "integration-card";
    const heading = document.createElement("div"); heading.className = "integration-card-head";
    const name = document.createElement("b"); name.textContent = provider.label;
    const status = document.createElement("span"); status.className = "tag"; status.textContent = ["account_and_image_text_publish_implemented","direct_api_publish_and_analytics_implemented"].includes(provider.connector_status) ? "平台连接器已实现" : provider.connector_status === "configuration_required" ? "等待配置" : "尚未连接";
    heading.append(name, status); card.append(heading);
    const auth = document.createElement("p"); auth.textContent = "授权方式：" + provider.authorization; card.append(auth);
    const list = document.createElement("ul");
    for (const [key, label] of [["account_read","账号资料"],["content_read","作品读取"],["analytics_read","数据分析"],["draft_create","创建草稿"],["media_upload","素材上传"],["publish","发布内容"]]) {
      const item = document.createElement("li"); item.textContent = label + "：" + (labels[provider[key]] || provider[key]); list.append(item);
    }
    const note = document.createElement("small"); note.textContent = provider.notes; card.append(list, note);
    if (provider.docs?.length) {
      const links = document.createElement("div"); links.className = "integration-doc-links";
      for (const [index, url] of provider.docs.entries()) {
        const link = document.createElement("a"); link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; link.textContent = "官方/参考文档 " + (index + 1); links.append(link);
      }
      card.append(links);
    }
    const footer = document.createElement("small"); footer.textContent = provider.connector_status === "account_and_image_text_publish_implemented" ? "小K自媒体工坊：抖音 OAuth、基础资料读取与图文投稿已实现；视频发布和数据分析尚未接通。" : provider.connector_status === "direct_api_publish_and_analytics_implemented" ? "小K自媒体工坊：微信公众号直连、草稿、发布提交与统计接口已实现；实际权限取决于公众号主体、认证及平台接口资格。" : provider.connector_status === "configuration_required" ? "连接器代码已部署，但缺少平台应用配置或加密服务。" : "小K自媒体工坊 适配器：尚未实现"; card.append(footer);
    return card;
  });
  root.replaceChildren(...cards);
}
async function loadDouyinPublicationHistory(accountId) {
  const root = $("#douyin-publication-history");
  if (!root || !accountId) return;
  try {
    const data = await api("/api/accounts/" + accountId + "/publications");
    const rows = data.submissions || [];
    douyinPublishOutcomeUnknown = rows.some(item => item.status === "unknown" || item.status === "submitting");
    const controls = ["#douyin-publish-account", "#douyin-publish-text", "#douyin-image-files", "#douyin-upload-images", "#douyin-private-status", "#douyin-publish-submit"];
    for (const selector of controls) {
      const element = $(selector);
      if (element) element.disabled = douyinPublishOutcomeUnknown || (selector === "#douyin-publish-submit" && douyinUploadedImages.size < 1);
    }
    if (douyinPublishOutcomeUnknown) {
      $("#douyin-publication-message").textContent = "存在结果未确定的投稿请求。请先到抖音创作中心核对，不要重复提交或创建新的发布请求。";
    }
    if (!rows.length) {
      root.innerHTML = '<span class="muted">暂无投稿记录。</span>';
      return;
    }
    const labels = { submitting: "提交处理中", submitted_for_review: "已提交，待平台审核", unknown: "结果待核对", failed: "提交失败" };
    root.replaceChildren(...rows.map(item => {
      const row = document.createElement("div"); row.className = "publication-history-row";
      const title = document.createElement("b");
      const statusLabel = item.status === "failed" && item.error_code === -1 ? "已人工确认未投稿" : (labels[item.status] || item.status);
      title.textContent = "投稿 #" + item.id + " · " + statusLabel;
      const meta = document.createElement("small");
      meta.textContent = [item.provider_item_id ? "item_id: " + item.provider_item_id : "", item.provider_video_id ? "video_id: " + item.provider_video_id : "", item.created_at].filter(Boolean).join(" · ");
      row.append(title, meta);
      if (item.status === "unknown" || item.status === "submitting") {
        const resolve = document.createElement("button"); resolve.type = "button";
        resolve.textContent = "我已核对抖音，确认没有这条投稿";
        resolve.addEventListener("click", async () => {
          if (!window.confirm("请先登录抖音创作中心，确认不存在这条投稿。只有确认未投稿后才能解除重复提交保护。确定继续？")) return;
          resolve.disabled = true;
          try {
            await api("/api/accounts/" + accountId + "/publications/" + item.id + "/resolve", {
              method: "POST", body: JSON.stringify({ confirmed_not_published: true })
            });
            douyinPendingIdempotencyKey = null;
            douyinPublishOutcomeUnknown = false;
            $("#douyin-publication-message").textContent = "已记录人工核对结果，可以重新发起投稿。";
            await loadDouyinPublicationHistory(accountId);
          } catch (error) {
            $("#douyin-publication-message").textContent = error.message;
            resolve.disabled = false;
          }
        });
        row.append(resolve);
      }
      return row;
    }));
  } catch (error) {
    root.textContent = error.message;
  }
}
async function loadWeChatDrafts(accountId) {
  const select = $("#wechat-draft-select");
  if (!select || !accountId) return;
  const data = await api("/api/accounts/" + accountId + "/wechat/drafts");
  const drafts = data.drafts || [];
  select.replaceChildren(...drafts.map(draft => {
    const option = document.createElement("option");
    option.value = draft.media_id; option.textContent = draft.title + " · " + draft.media_id;
    return option;
  }));
  const publish = $("#wechat-submit-publish");
  if (publish) publish.disabled = wechatPublishOutcomeUnknown || drafts.length === 0;
}
async function loadWeChatPublicationHistory(accountId) {
  const root = $("#wechat-publish-status");
  if (!root || !accountId) return;
  const data = await api("/api/accounts/" + accountId + "/publications");
  const rows = (data.submissions || []).filter(item => item.provider === "wechat_official_account");
  wechatPublishOutcomeUnknown = rows.some(item => item.status === "unknown" || item.status === "submitting");
  const publish = $("#wechat-submit-publish");
  if (publish) publish.disabled = wechatPublishOutcomeUnknown || !$("#wechat-draft-select").value;
  if (!rows.length) { root.textContent = "暂无公众号发布记录。"; return; }
  const labels = { submitting: "提交处理中", submitted_for_review: "已提交，等待微信发布状态回查", unknown: "结果待核对", failed: "提交失败" };
  root.replaceChildren(...rows.map(item => {
    const row = document.createElement("div"); row.className = "publication-history-row";
    const title = document.createElement("b");
    title.textContent = "微信投稿 #" + item.id + " · " + (item.status === "failed" && item.error_code === -1 ? "已人工确认未发布" : (labels[item.status] || item.status));
    const meta = document.createElement("small");
    meta.textContent = ["草稿：" + (item.provider_item_id || ""), "发布任务：" + (item.provider_video_id || ""), item.created_at].filter(Boolean).join(" · ");
    row.append(title, meta);
    if (item.status === "unknown" || item.status === "submitting") {
      const resolve = document.createElement("button"); resolve.type = "button";
      resolve.textContent = "我已核对公众号后台，确认没有这次发布";
      resolve.addEventListener("click", async () => {
        if (!window.confirm("请先在微信公众号后台确认该文章没有发布。确认后才会解除重复提交保护。继续？")) return;
        resolve.disabled = true;
        try {
          await api("/api/accounts/" + accountId + "/publications/" + item.id + "/resolve", {
            method: "POST", body: JSON.stringify({ confirmed_not_published: true })
          });
          wechatPendingIdempotencyKey = null;
          $("#wechat-publish-message").textContent = "已记录人工核对结果，可以重新提交。";
          await loadWeChatPublicationHistory(accountId);
        } catch (error) { $("#wechat-publish-message").textContent = error.message; resolve.disabled = false; }
      });
      row.append(resolve);
    }
    return row;
  }));
}
function localDateInputValue(value) {
  return [value.getFullYear(), String(value.getMonth() + 1).padStart(2, "0"),
    String(value.getDate()).padStart(2, "0")].join("-");
}
function initializeWeChatAnalyticsDates() {
  const begin = $("#wechat-analytics-begin");
  const end = $("#wechat-analytics-end");
  if (!begin || !end || begin.value || end.value) return;
  const lastComplete = new Date();
  lastComplete.setDate(lastComplete.getDate() - 2);
  const firstDay = new Date(lastComplete);
  firstDay.setDate(firstDay.getDate() - 6);
  begin.value = localDateInputValue(firstDay);
  end.value = localDateInputValue(lastComplete);
}
function updateWeChatAnalyticsDateControls() {
  const type = $("#wechat-analytics-type")?.value;
  const begin = $("#wechat-analytics-begin");
  const end = $("#wechat-analytics-end");
  if (!begin || !end) return;
  const singleDay = type !== "account_summary";
  end.disabled = singleDay;
  if (singleDay && begin.value) end.value = begin.value;
}
function renderWeChatAnalytics(report) {
  const root = $("#wechat-analytics-results");
  if (!root) return;
  root.replaceChildren();
  const records = Array.isArray(report.list) ? report.list : [];
  const summary = document.createElement("p");
  const delay = report.is_delay === true || report.is_delay === "true"
    ? "微信标记统计延迟"
    : report.is_delay === false || report.is_delay === "false"
      ? "微信未标记统计延迟"
      : "微信未返回延迟标记";
  summary.textContent = report.begin_date + " 至 " + report.end_date
    + " · 返回 " + records.length + " 条记录 · " + delay;
  root.append(summary);
  if (!records.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "微信返回空 list。可能当天无指标变化、数据尚未入库或统计延迟；不能将空结果解释为 0 阅读、0 分享或账号无权限。";
    root.append(empty);
  } else {
    const table = document.createElement("table");
    table.className = "analytics-table";
    const columns = Array.from(new Set(records.flatMap(item =>
      item && typeof item === "object" && !Array.isArray(item) ? Object.keys(item) : ["record"]
    ))).slice(0, 10);
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");
    for (const key of columns) {
      const cell = document.createElement("th");
      cell.textContent = key;
      headerRow.append(cell);
    }
    head.append(headerRow);
    const body = document.createElement("tbody");
    for (const record of records) {
      const row = document.createElement("tr");
      for (const key of columns) {
        const cell = document.createElement("td");
        const value = key === "record" ? record : record?.[key];
        cell.textContent = value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
        row.append(cell);
      }
      body.append(row);
    }
    table.append(head, body);
    root.append(table);
  }
  const details = document.createElement("details");
  const caption = document.createElement("summary");
  caption.textContent = "查看微信返回的完整原始数据";
  const pre = document.createElement("pre");
  pre.textContent = JSON.stringify(report, null, 2);
  details.append(caption, pre);
  root.append(details);
}
async function loadWeChatAnalytics() {
  const accountId = $("#wechat-publish-account")?.value;
  const type = $("#wechat-analytics-type")?.value;
  const begin = $("#wechat-analytics-begin")?.value;
  const end = $("#wechat-analytics-end")?.value;
  const status = $("#wechat-analytics-status");
  const button = $("#wechat-load-analytics");
  if (!accountId || !type || !begin || !end) {
    if (status) status.textContent = "请选择已连接的公众号和完整日期范围。";
    return;
  }
  if (type !== "account_summary" && begin !== end) {
    if (status) status.textContent = "该统计接口每次只能查询一天。";
    return;
  }
  if (button) button.disabled = true;
  if (status) status.textContent = "正在读取微信官方统计接口…";
  try {
    const query = new URLSearchParams({
      report_type: type, begin_date: begin, end_date: end
    });
    const data = await api("/api/accounts/" + accountId + "/wechat/analytics?" + query.toString());
    renderWeChatAnalytics(data.analytics);
    if (status) status.textContent = data.analytics.notice || "微信数据读取完成。";
  } catch (error) {
    $("#wechat-analytics-results").textContent = error.message;
    if (status) status.textContent = error.status === 403
      ? "当前公众号没有获准使用该统计接口，请核对企业认证与微信后台接口权限。"
      : error.message;
  } finally {
    if (button) button.disabled = false;
  }
}
async function loadAccounts() {
  const button = $("#douyin-connect");
  const messageEl = $("#account-message");
  const root = $("#connected-account-list");
  try {
    const data = await api("/api/accounts");
    if (button) button.disabled = !(data.token_encryption_configured && data.douyin_app_configured);
    const wechatConnectButton = $("#wechat-connect-form button[type=submit]");
    if (wechatConnectButton) wechatConnectButton.disabled = !data.token_encryption_configured;
    if (!data.token_encryption_configured) $("#wechat-connect-message").textContent = "Supabase Vault 加密服务暂不可用，平台凭据连接已暂停。";
    if (douyinResult === "connected") {
      messageEl.textContent = "抖音账号授权完成，账号资料已同步。";
    } else if (douyinResult === "cancelled") {
      messageEl.textContent = "你已取消抖音授权。";
    } else if (!data.token_encryption_configured) {
      messageEl.textContent = "Supabase Vault 加密服务暂不可用，平台账号连接已暂停。";
    } else if (!data.douyin_app_configured) {
      messageEl.textContent = "尚未配置抖音开放平台应用。请在 Supabase Edge Function Secrets 设置 MEDIAFORGE_DOUYIN_CLIENT_KEY、MEDIAFORGE_DOUYIN_CLIENT_SECRET、MEDIAFORGE_DOUYIN_REDIRECT_URI=https://xiaokai-useful-box.us.ci/mediaforge/oauth/douyin/callback，以及 MEDIAFORGE_DOUYIN_SCOPES=user_info,video.create。";
    } else {
      messageEl.textContent = "抖音授权会跳转至官方页面；当前仅请求配置的最小权限。";
    }
    const wechatAccounts = data.accounts.filter(account => account.provider === "wechat_official_account" && account.status === "connected");
    const wechatPanel = $("#wechat-compose-panel");
    const wechatSelect = $("#wechat-publish-account");
    if (wechatPanel) wechatPanel.hidden = wechatAccounts.length === 0;
    if (wechatSelect) {
      const previousWechat = wechatSelect.value;
      wechatSelect.replaceChildren(...wechatAccounts.map(account => {
        const option = document.createElement("option"); option.value = String(account.id);
        option.textContent = safeText(account.display_name || account.platform_account_id); return option;
      }));
      if (wechatAccounts.some(account => String(account.id) === previousWechat)) wechatSelect.value = previousWechat;
    }
    const publishAccounts = data.accounts.filter(account => account.provider === "douyin" && account.status === "connected" && (account.scopes || []).includes("video.create"));
    const publishForm = $("#douyin-publish-form");
    const accountSelect = $("#douyin-publish-account");
    if (publishForm) publishForm.hidden = publishAccounts.length === 0;
    if (accountSelect) {
      const previous = accountSelect.value;
      accountSelect.replaceChildren(...publishAccounts.map(account => {
        const option = document.createElement("option"); option.value = String(account.id);
        option.textContent = safeText(account.display_name || account.platform_account_id); return option;
      }));
      if (publishAccounts.some(account => String(account.id) === previous)) accountSelect.value = previous;
    }
    if (!publishAccounts.length && data.accounts.some(account => account.provider === "douyin")) {
      messageEl.textContent = "抖音账号已连接，但未授予 video.create。需先在开放平台申请该能力，并将 MEDIAFORGE_DOUYIN_SCOPES 加入 video.create 后重新授权。";
    }
    if (!data.accounts.length) {
      root.innerHTML = '<span class="muted">暂无已连接账号。</span>';
      const publishForm = $("#douyin-publish-form"); if (publishForm) publishForm.hidden = true;
      return;
    }
    root.replaceChildren(...data.accounts.map(account => {
      const row = document.createElement("div"); row.className = "connected-account-row";
      const info = document.createElement("div");
      const name = document.createElement("b"); name.textContent = safeText(account.display_name || account.platform_account_id);
      const meta = document.createElement("small");
      const providerLabel = account.provider === "wechat_official_account" ? "微信公众号（AppID 凭据）" : account.provider === "douyin" ? "抖音 OAuth" : account.provider;
      meta.textContent = safeText(providerLabel) + " · " + safeText(account.status) + " · 权限：" + ((account.scopes || []).join("、") || "未返回");
      info.append(name, meta);
      const actions = document.createElement("div"); actions.className = "account-row-actions";
      if (["douyin", "wechat_official_account"].includes(account.provider) && account.status === "connected") {
        const refresh = document.createElement("button"); refresh.type = "button"; refresh.textContent = "刷新授权令牌";
        refresh.addEventListener("click", async () => {
          refresh.disabled = true;
          try {
            const result = await api("/api/accounts/" + account.id + "/refresh", { method: "POST" });
            messageEl.textContent = result.notice;
            await loadAccounts();
          } catch (error) { messageEl.textContent = error.message; }
          finally { refresh.disabled = false; }
        });
        actions.append(refresh);
      }
      const disconnect = document.createElement("button"); disconnect.type = "button"; disconnect.textContent = "清除本地令牌";
      disconnect.addEventListener("click", async () => {
        disconnect.disabled = true;
        try {
          await api("/api/accounts/" + account.id, { method: "DELETE" });
          messageEl.textContent = "本地令牌与加密凭据已清除。请按平台要求在对应后台撤销或轮换授权凭据。";
          await loadAccounts();
        } catch (error) { messageEl.textContent = error.message; }
        finally { disconnect.disabled = false; }
      });
      actions.append(disconnect);
      row.append(info, actions); return row;
    }));
    if (publishAccounts.length) {
      await loadDouyinPublicationHistory(String(accountSelect.value || publishAccounts[0].id));
    } else {
      douyinPublishOutcomeUnknown = false;
      for (const url of douyinImagePreviews.values()) URL.revokeObjectURL(url);
      douyinImagePreviews.clear();
      douyinUploadedImages.clear();
      const uploadList = $("#douyin-uploaded-images"); if (uploadList) uploadList.textContent = "尚未上传图片。";
    }
    if (wechatAccounts.length) {
      const wechatAccountId = String(wechatSelect.value || wechatAccounts[0].id);
      await loadWeChatDrafts(wechatAccountId);
      await loadWeChatPublicationHistory(wechatAccountId);
    } else {
      wechatPublishOutcomeUnknown = false;
      const panel = $("#wechat-compose-panel"); if (panel) panel.hidden = true;
    }
  } catch (error) {
    if (button) button.disabled = true;
    messageEl.textContent = error.message;
    root.textContent = "账号列表暂时不可用。";
  }
}
async function refresh() { await Promise.all([loadDashboard(), loadSources(), loadItems(), loadProfile(), loadTopics(), loadCalendar(), loadArticleAnalysis(), loadAIStatus(), loadPlatforms(), loadIntegrations(), loadAccounts()]); }
$("#calendar-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('button[type="submit"]');
  const scheduledValue = $("#calendar-scheduled-at").value;
  if (!scheduledValue) {
    $("#calendar-message").textContent = "请选择预计发布时间。";
    return;
  }
  const scheduled = new Date(scheduledValue);
  if (Number.isNaN(scheduled.getTime())) {
    $("#calendar-message").textContent = "预计发布时间无效。";
    return;
  }
  button.disabled = true;
  $("#calendar-message").textContent = "正在保存内容计划…";
  try {
    const topicValue = $("#calendar-topic-id").value.trim();
    const result = await api("/api/calendar", {
      method: "POST",
      body: JSON.stringify({
        title: $("#calendar-title").value,
        scheduled_at: scheduled.toISOString(),
        platform: $("#calendar-platform").value,
        topic_id: topicValue || null,
        draft_id: $("#calendar-draft-id").value.trim() || null,
        notes: $("#calendar-notes").value
      })
    });
    $("#calendar-message").textContent = "已加入内容日历。计划编号 #" + result.entry.id;
    $("#calendar-form").reset();
    await loadCalendar();
  } catch (error) {
    $("#calendar-message").textContent = error.message;
  } finally { button.disabled = false; }
});
$("#calendar-filter-apply")?.addEventListener("click", loadCalendar);
$("#analyze-profile")?.addEventListener("click", async event => {
  const button = event.currentTarget; const panel = $("#profile-suggestions");
  button.disabled = true; panel.textContent = "正在分析已导入文章样本…";
  try {
    const result = await api("/api/profile/analyze", { method: "POST", body: "{}" });
    const s = result.suggestion; panel.replaceChildren();
    const summary = document.createElement("p");
    summary.textContent = `赛道建议：${s.niche}；读者需求：${s.audience}；表达风格：${s.tone}；置信度：${s.confidence}`;
    const keywords = document.createElement("p"); keywords.textContent = "关键词建议：" + (s.keywords || []).join("、");
    const excluded = document.createElement("p"); excluded.textContent = "可能的排除主题：" + (s.excluded_keywords || []).join("、");
    const caveats = document.createElement("p"); caveats.textContent = "注意事项：" + (s.caveats || []).join("；");
    const evidence = document.createElement("ul");
    for (const item of (s.evidence || [])) {
      const li = document.createElement("li"); li.textContent = item.observation + "（样例：" + (item.examples || []).join("、") + "）"; evidence.append(li);
    }
    const apply = document.createElement("button"); apply.type = "button"; apply.textContent = "应用到画像表单（不自动保存）";
    apply.addEventListener("click", () => {
      $("#profile-niche").value = s.niche;
      $("#profile-audience").value = s.audience;
      $("#profile-tone").value = s.tone;
      $("#profile-keywords").value = (s.keywords || []).join("，");
      $("#profile-excluded").value = (s.excluded_keywords || []).join("，");
      $("#profile-message").textContent = "建议已填入表单；请检查后手动点击保存账号画像。";
    });
    panel.append(summary, keywords, excluded, evidence, caveats, apply);
    const notice = document.createElement("small"); notice.textContent = result.notice; panel.append(notice);
  } catch (error) { panel.textContent = error.message; }
  finally { button.disabled = false; }
});
$("#import-articles")?.addEventListener("click", async event => {
  const button = event.currentTarget; const files = Array.from($("#article-files").files || []);
  if (!files.length) { $("#article-analysis").textContent = "请先选择 TXT、Markdown、HTML 或 JSON 备份文件。"; return; }
  if (files.length > 20) { $("#article-analysis").textContent = "一次最多选择 20 个文件；JSON 备份文件可包含最多 100 篇文章。"; return; }
  if (files.reduce((sum, file) => sum + file.size, 0) > 10 * 1024 * 1024) { $("#article-analysis").textContent = "单次选择文件总大小不能超过 10 MiB。"; return; }
  button.disabled = true;
  const totals = { received: 0, inserted: 0, duplicates: 0 };
  try {
    const articles = [];
    for (const file of files) {
      const isJson = /\.json$/i.test(file.name) || file.type === "application/json";
      if (isJson) {
        const parsed = JSON.parse(await file.text());
        const records = Array.isArray(parsed) ? parsed : parsed?.articles;
        if (!Array.isArray(records) || !records.length) throw new Error(file.name + " 不是有效的文章 JSON 备份。");
        for (const record of records) {
          if (!record || typeof record !== "object" || Array.isArray(record)) throw new Error(file.name + " 中包含无效文章记录。");
          const content = typeof record.content === "string" ? record.content : record.content_text;
          if (typeof content !== "string") throw new Error(file.name + " 中有文章缺少 content/content_text。");
          articles.push({
            title: String(record.title ?? ""),
            content,
            source_url: String(record.source_url ?? ""),
            platform: String(record.platform ?? "")
          });
        }
      } else {
        if (file.size > 300000) throw new Error(file.name + " 超过 300 KB 限制。");
        articles.push({ title: file.name.replace(/\.[^.]+$/, ""), content: await file.text() });
      }
    }
    if (!articles.length || articles.length > 100) throw new Error("一次最多导入 100 篇文章。");
    for (const [index, article] of articles.entries()) {
      if (!article.title.trim() || !article.content.trim()) throw new Error(`第 ${index + 1} 篇文章缺少标题或正文。`);
      if (article.content.length > 300000) throw new Error(`第 ${index + 1} 篇文章超过 300,000 字符限制。`);
      if (article.source_url) {
        let source;
        try { source = new URL(article.source_url); } catch { throw new Error(`第 ${index + 1} 篇文章的来源链接无效。`); }
        if (!["http:", "https:"].includes(source.protocol) || source.username || source.password) {
          throw new Error(`第 ${index + 1} 篇文章的来源链接必须是无凭据的 HTTP(S) 地址。`);
        }
      }
    }
    const payloads = [];
    let batch = [];
    let batchChars = 0;
    for (const article of articles) {
      const candidate = [...batch, article];
      const candidateChars = batchChars + article.content.length;
      const candidatePayload = JSON.stringify({ articles: candidate });
      const exceedsBatchLimit = batch.length >= 20
        || candidateChars > 1000000
        || new TextEncoder().encode(candidatePayload).length > 4 * 1024 * 1024;
      if (batch.length && exceedsBatchLimit) {
        payloads.push(JSON.stringify({ articles: batch }));
        batch = [article];
        batchChars = article.content.length;
      } else {
        batch = candidate;
        batchChars = candidateChars;
      }
      const singlePayload = JSON.stringify({ articles: batch });
      if (new TextEncoder().encode(singlePayload).length > 4 * 1024 * 1024) {
        throw new Error("单篇文章 JSON 超过 4 MiB 请求限制。");
      }
    }
    if (batch.length) payloads.push(JSON.stringify({ articles: batch }));
    for (const payload of payloads) {
      const result = await api("/api/articles/import", { method: "POST", body: payload });
      totals.received += result.received;
      totals.inserted += result.inserted;
      totals.duplicates += result.duplicates;
    }
    $("#article-analysis").textContent = `收到 ${totals.received} 篇，新增 ${totals.inserted} 篇，重复 ${totals.duplicates} 篇。`;
    $("#article-files").value = "";
    await loadArticleAnalysis();
  } catch (error) {
    const partial = totals.received
      ? `已处理 ${totals.received} 篇（新增 ${totals.inserted} 篇，重复 ${totals.duplicates} 篇）；`
      : "";
    $("#article-analysis").textContent = partial + error.message;
  }
  finally { button.disabled = false; }
});
$("#profile-form")?.addEventListener("submit", async event => {
  event.preventDefault(); const button = event.submitter || event.currentTarget.querySelector('button[type="submit"]');
  if (button) button.disabled = true;
  try {
    await api("/api/profile", { method: "PUT", body: JSON.stringify(mfCurrentProfilePayload()) });
    const msg = $("#profile-message");
    if (msg) { msg.textContent = "账号画像已保存，选题评分与平台适配会参考这些信息。"; msg.classList.remove("is-error"); }
    await Promise.all([loadTopics().catch(() => {}), loadOverview().catch(() => {})]);
  } catch (error) { const msg = $("#profile-message"); if (msg) { msg.textContent = mfFriendlyError(error.message); msg.classList.add("is-error"); } }
  finally { if (button) button.disabled = false; }
});
$("#topic-filter")?.addEventListener("change", () => loadTopics().catch(error => { $("#topic-message").textContent = error.message; }));
$("#item-search-form")?.addEventListener("submit", async event => {
  event.preventDefault(); itemQuery = $("#item-query").value.trim();
  try { await loadItems(); } catch (error) { message(error.message, true); }
});
$("#clear-item-search")?.addEventListener("click", async () => {
  itemQuery = ""; $("#item-query").value = "";
  try { await loadItems(); } catch (error) { message(error.message, true); }
});
$("#generate-topics")?.addEventListener("click", async event => {
  const button = event.currentTarget; button.disabled = true;
  try {
    const result = await api("/api/topics/generate", { method: "POST", body: JSON.stringify({ limit: 100 }) });
    $("#topic-message").textContent = `分析 ${result.generated} 条内容，新增 ${result.inserted} 个候选；排除 ${result.skipped_excluded} 条。分数仅为规则排序，不代表流量预测。`;
    await loadTopics();
  } catch (error) { $("#topic-message").textContent = error.message; }
  finally { button.disabled = false; }
});
$("#import-opml")?.addEventListener("click", async event => {
  const button = event.currentTarget; const file = $("#opml-file").files?.[0];
  if (!file) { message("请先选择 OPML 文件。", true); return; }
  if (file.size > 512 * 1024) { message("OPML 文件不能超过 512 KiB。", true); return; }
  button.disabled = true;
  try {
    const result = await api("/api/sources/import-opml", {
      method: "POST", body: JSON.stringify({ opml: await file.text() })
    });
    message(`发现 ${result.discovered} 个来源，新增 ${result.added} 个，重复 ${result.duplicates} 个。`);
    await loadSources();
  } catch (error) { message(error.message, true); }
  finally { button.disabled = false; }
});
$("#source-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const button = event.submitter; button.disabled = true;
  try {
    await api("/api/sources", { method: "POST", body: JSON.stringify({
      name: $("#source-name").value.trim(), url: $("#source-url").value.trim()
    }) });
    $("#source-form").reset(); message("来源已添加。现在可以点击同步。"); await loadSources();
  } catch (error) { message(error.message, true); }
  finally { button.disabled = false; }
});
$("#sync-all")?.addEventListener("click", async event => {
  const button = event.currentTarget; button.disabled = true;
  try {
    const result = await api("/api/sources/sync", { method: "POST" });
    const added = result.results.reduce((sum, item) => sum + (item.inserted || 0), 0);
    message(`同步任务完成，新增 ${added} 条；失败 ${result.results.filter(x => x.status === "error").length} 个来源。`);
    await refresh();
  } catch (error) { message(error.message, true); }
  finally { button.disabled = false; }
});
$("#content-review-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button[type=submit]");
  const output = $("#content-review-result");
  button.disabled = true;
  output.textContent = "正在检查内容…";
  try {
    const result = await api("/api/content/diagnose", {
      method: "POST",
      body: JSON.stringify({
        title: $("#review-title").value,
        body: $("#review-body").value,
        platform: $("#review-platform").value,
        source_urls: $("#review-sources").value.split(/\r?\n/).map(value => value.trim()).filter(Boolean)
      })
    });
    const heading = document.createElement("b");
    heading.textContent = `检查完成：${result.summary.issue_count} 项提示（${result.summary.warnings} 项警告，${result.summary.review_items} 项待核验，${result.summary.info} 项建议）`;
    const list = document.createElement("div");
    list.className = "review-issues";
    if (!result.issues.length) {
      const clean = document.createElement("p");
      clean.textContent = "没有触发当前规则检查项。仍建议人工核对事实、版权和平台要求。";
      list.append(clean);
    }
    for (const issue of result.issues) {
      const item = document.createElement("section");
      item.className = "review-issue " + issue.severity;
      const title = document.createElement("strong"); title.textContent = `${issue.severity.toUpperCase()} · ${issue.message}`;
      item.append(title);
      if (issue.evidence) { const evidence = document.createElement("p"); evidence.textContent = "命中内容：" + issue.evidence; item.append(evidence); }
      if (issue.recommendation) { const advice = document.createElement("p"); advice.textContent = "建议：" + issue.recommendation; item.append(advice); }
      list.append(item);
    }
    const limits = document.createElement("small");
    limits.textContent = result.limitations.join(" ");
    output.replaceChildren(heading, list, limits);
    output.classList.remove("muted");
  } catch (error) { output.textContent = error.message; }
  finally { button.disabled = false; }
});
$("#douyin-connect")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const result = await api("/api/accounts/douyin/oauth/start", { method: "POST", body: "{}" });
    $("#account-message").textContent = result.notice;
    window.location.assign(result.authorization_url);
  } catch (error) {
    $("#account-message").textContent = error.message;
    button.disabled = false;
  }
});
const douyinResult = new URLSearchParams(window.location.search).get("douyin");
if (douyinResult === "connected") $("#account-message").textContent = "抖音账号授权完成，正在同步账号信息…";
if (douyinResult === "cancelled") $("#account-message").textContent = "你已取消抖音授权。";
if (douyinResult) window.history.replaceState({}, "", window.location.pathname);
function renderDouyinUploadedImages() {
  const root = $("#douyin-uploaded-images");
  if (!root) return;
  if (!douyinUploadedImages.size) {
    root.textContent = "尚未上传图片。";
    return;
  }
  root.replaceChildren(...Array.from(douyinUploadedImages.entries()).map(([fileKey, imageId]) => {
    const row = document.createElement("div"); row.className = "uploaded-image-card";
    const preview = document.createElement("img");
    preview.alt = fileKey.split("|")[0];
    preview.src = douyinImagePreviews.get(fileKey) || "";
    const caption = document.createElement("small");
    caption.textContent = fileKey.split("|")[0] + " · 已上传";
    row.append(preview, caption);
    return row;
  }));
  const submit = $("#douyin-publish-submit");
  if (submit) submit.disabled = douyinPublishOutcomeUnknown || douyinUploadedImages.size < 1;
}
$("#douyin-publish-account")?.addEventListener("change", async () => {
  if (douyinPublishOutcomeUnknown) return;
  for (const url of douyinImagePreviews.values()) URL.revokeObjectURL(url);
  douyinImagePreviews.clear(); 
  douyinUploadedImages.clear(); douyinPendingIdempotencyKey = null;
  renderDouyinUploadedImages();
  await loadDouyinPublicationHistory(String($("#douyin-publish-account").value));
});
$("#douyin-image-files")?.addEventListener("change", () => {
  if (douyinPublishOutcomeUnknown) return;
  for (const url of douyinImagePreviews.values()) URL.revokeObjectURL(url);
  douyinImagePreviews.clear(); 
  douyinUploadedImages.clear(); douyinPendingIdempotencyKey = null;
  renderDouyinUploadedImages();
  $("#douyin-upload-status").textContent = "文件已更换，请上传图片。";
});
$("#douyin-upload-images")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const accountId = $("#douyin-publish-account").value;
  const files = Array.from($("#douyin-image-files").files || []);
  if (douyinPublishOutcomeUnknown) return;
  if (!accountId || files.length < 1 || files.length > 30) {
    $("#douyin-upload-status").textContent = "请选择 1–30 张图片和一个已授权账号。";
    return;
  }
  if (files.some(file => file.size <= 0 || file.size > 20 * 1024 * 1024)
      || files.reduce((total, file) => total + file.size, 0) > 100 * 1024 * 1024
      || files.some(file => !["image/jpeg", "image/png", "image/webp"].includes(file.type))) {
    $("#douyin-upload-status").textContent = "仅支持 JPEG/PNG/WebP；单张不超过 20 MiB，本批总量不超过 100 MiB。";
    return;
  }
  button.disabled = true;
  try {
    for (let index = 0; index < files.length; index++) {
      const file = files[index];
      const key = file.name + "|" + file.size + "|" + file.lastModified;
      if (douyinUploadedImages.has(key)) continue;
      $("#douyin-upload-status").textContent = "正在上传第 " + (index + 1) + "/" + files.length + " 张图片…";
      const response = await fetch("/api/accounts/" + accountId + "/douyin/images", {
        method: "POST",
        headers: { "Content-Type": file.type, "X-File-Name": encodeURIComponent(file.name) },
        body: file
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || ("图片上传失败：HTTP " + response.status));
      douyinUploadedImages.set(key, result.media.provider_image_id);
      if (!douyinImagePreviews.has(key)) douyinImagePreviews.set(key, URL.createObjectURL(file));
      renderDouyinUploadedImages();
    }
    $("#douyin-upload-status").textContent = "已上传 " + douyinUploadedImages.size + " 张图片；现在可以预览并确认投稿。";
  } catch (error) {
    $("#douyin-upload-status").textContent = error.message + "；已成功上传的图片已保留，可再次点击继续。";
  } finally {
    button.disabled = douyinPublishOutcomeUnknown;
    const submit = $("#douyin-publish-submit");
    if (submit) submit.disabled = douyinPublishOutcomeUnknown || douyinUploadedImages.size < 1;
  }
});
$("#douyin-diagnose-content")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const textValue = $("#douyin-publish-text").value.trim();
  const root = $("#douyin-content-review");
  if (!textValue) { root.textContent = "请先填写图文文案。"; return; }
  button.disabled = true;
  root.textContent = "正在检查文案…";
  try {
    const result = await api("/api/content/diagnose", {
      method: "POST",
      body: JSON.stringify({ title: textValue, body: textValue, platform: "douyin", source_urls: [] })
    });
    const summary = document.createElement("b");
    summary.textContent = "发现 " + result.summary.issue_count + " 项提示（警告 " + result.summary.warnings + "，需核验 " + result.summary.review_items + "，信息提示 " + result.summary.info + "）";
    const nodes = [summary];
    for (const issue of result.issues) {
      const row = document.createElement("div"); row.className = "content-review-issue";
      const heading = document.createElement("b"); heading.textContent = "[" + issue.severity + "] " + issue.message;
      row.append(heading);
      if (issue.evidence) { const evidence = document.createElement("small"); evidence.textContent = "检测内容：" + issue.evidence; row.append(evidence); }
      if (issue.recommendation) { const advice = document.createElement("small"); advice.textContent = "建议：" + issue.recommendation; row.append(advice); }
      nodes.push(row);
    }
    const note = document.createElement("small");
    note.textContent = "这是规则型编辑提示，不是平台官方审核，也不能替代对来源和事实的核验。";
    nodes.push(note);
    root.replaceChildren(...nodes);
  } catch (error) {
    root.textContent = error.message;
  } finally { button.disabled = douyinPublishOutcomeUnknown; }
});
$("#douyin-publish-text")?.addEventListener("input", () => {
  $("#douyin-content-review").textContent = "文案已修改，请重新运行检查。";
});
$("#douyin-publish-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  if (douyinPublishOutcomeUnknown) return;
  const accountId = $("#douyin-publish-account").value;
  const textValue = $("#douyin-publish-text").value.trim();
  const imageIds = Array.from(douyinUploadedImages.values());

  if (!accountId || !textValue || textValue.length > 1000 || imageIds.length < 1 || imageIds.length > 30) {
    $("#douyin-publication-message").textContent = "请填写 1–1000 字正文，并上传 1–30 张图片。";
    return;
  }
  const visibility = "审核期间仅自己可见；审核通过后的展示状态由抖音平台决定";
  const fileNames = Array.from(douyinUploadedImages.keys()).map(key => key.split("|")[0]).join("、");
  const preview = "即将向抖音提交图文：\n\n账号：" + $("#douyin-publish-account").selectedOptions[0].textContent
    + "\n可见范围：" + visibility + "\n图片：" + imageIds.length + " 张（" + fileNames + "）\n\n正文：\n" + textValue
    + "\n\n提交后将进入抖音审核；审核期间通常仅自己可见，不代表已公开发布。确认继续？";
  if (!window.confirm(preview)) return;
  if (!douyinPendingIdempotencyKey) douyinPendingIdempotencyKey = window.crypto.randomUUID();
  const button = $("#douyin-publish-submit");
  button.disabled = true;
  $("#douyin-publication-message").textContent = "正在提交抖音审核…";
  try {
    const result = await api("/api/accounts/" + accountId + "/douyin/publish-image-text", {
      method: "POST",
      body: JSON.stringify({
        confirm_publish: true,
        idempotency_key: douyinPendingIdempotencyKey,
        text: textValue,
        image_ids: imageIds,
      })
    });
    douyinPendingIdempotencyKey = null;
    douyinPublishOutcomeUnknown = false;
    $("#douyin-publication-message").textContent = result.notice
      + (result.submission?.provider_item_id ? " 投稿编号：" + result.submission.provider_item_id : "");
    await loadDouyinPublicationHistory(String(accountId));
  } catch (error) {
    if (error.data?.status === "failed" || error.data?.submission?.status === "failed") {
      douyinPendingIdempotencyKey = null;
      douyinPublishOutcomeUnknown = false;
    } else if (error.status == null || error.status === 409 || error.data?.status === "unknown" || error.data?.status === "submitting" || error.status >= 500) {
      douyinPublishOutcomeUnknown = true;
      $("#douyin-publication-message").textContent = "提交结果暂不确定。请先核对抖音创作中心，系统已锁定本次请求，避免重复投稿。";
      await loadDouyinPublicationHistory(String(accountId));
    } else {
      douyinPendingIdempotencyKey = null;
      $("#douyin-publication-message").textContent = error.message;
    }
  } finally {
    button.disabled = douyinPublishOutcomeUnknown || douyinUploadedImages.size < 1;
  }
});
$("#douyin-refresh-history")?.addEventListener("click", async () => {
  await loadDouyinPublicationHistory(String($("#douyin-publish-account").value));
});
$("#wechat-connect-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  $("#wechat-connect-message").textContent = "正在验证 AppID/AppSecret 并获取微信接口凭据…";
  try {
    const result = await api("/api/accounts/wechat/connect", {
      method: "POST",
      body: JSON.stringify({
        app_id: $("#wechat-app-id").value.trim(),
        app_secret: $("#wechat-app-secret").value,
        display_name: $("#wechat-display-name").value.trim()
      })
    });
    $("#wechat-app-secret").value = "";
    $("#wechat-connect-message").textContent = result.notice;
    await loadAccounts();
  } catch (error) {
    $("#wechat-connect-message").textContent = error.message;
  } finally { button.disabled = false; }
});
$("#wechat-publish-account")?.addEventListener("change", async () => {
  wechatCoverMediaId = "";
  $("#wechat-cover-status").textContent = "请为当前公众号重新上传封面。";
  const analyticsRoot = $("#wechat-analytics-results");
  const analyticsStatus = $("#wechat-analytics-status");
  if (analyticsRoot) analyticsRoot.textContent = "切换账号后，请重新读取该公众号的数据。";
  if (analyticsStatus) analyticsStatus.textContent = "尚未读取当前公众号的统计数据。";
  const id = String($("#wechat-publish-account").value);
  await loadWeChatDrafts(id);
  await loadWeChatPublicationHistory(id);
});
$("#wechat-upload-cover")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const file = $("#wechat-cover-file").files?.[0];
  const accountId = $("#wechat-publish-account").value;
  if (!file || !accountId || file.type !== "image/jpeg" || file.size <= 0 || file.size > 64 * 1024) {
    $("#wechat-cover-status").textContent = "请选择不超过 64 KiB 的 JPEG 封面。";
    return;
  }
  button.disabled = true;
  try {
    const response = await fetch("/api/accounts/" + accountId + "/wechat/covers", {
      method: "POST",
      headers: { "Content-Type": file.type, "X-File-Name": encodeURIComponent(file.name) },
      body: file
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || ("封面上传失败：HTTP " + response.status));
    wechatCoverMediaId = result.cover.media_id;
    $("#wechat-cover-status").textContent = "封面已上传：" + wechatCoverMediaId;
  } catch (error) { $("#wechat-cover-status").textContent = error.message; }
  finally { button.disabled = false; }
});
$("#wechat-upload-inline")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const accountId = $("#wechat-publish-account").value;
  const files = Array.from($("#wechat-inline-files").files || []);
  if (!accountId || !files.length || files.length > 20
      || files.some(file => !["image/jpeg", "image/png"].includes(file.type) || file.size <= 0 || file.size >= 1024 * 1024)
      || files.reduce((total, file) => total + file.size, 0) > 10 * 1024 * 1024) {
    $("#wechat-inline-status").textContent = "请选择 1–20 张 JPG/PNG 正文图片；单张小于 1 MiB，本批不超过 10 MiB。";
    return;
  }
  button.disabled = true;
  try {
    const inserted = [];
    for (let index = 0; index < files.length; index++) {
      const file = files[index];
      $("#wechat-inline-status").textContent = "正在上传正文图片 " + (index + 1) + "/" + files.length + "…";
      const response = await fetch("/api/accounts/" + accountId + "/wechat/images", {
        method: "POST",
        headers: { "Content-Type": file.type, "X-File-Name": encodeURIComponent(file.name) },
        body: file
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || ("正文图片上传失败：HTTP " + response.status));
      inserted.push('<p><img src="' + result.image.url + '" alt="' + file.name.replace(/["<>]/g, "") + '" /></p>');
    }
    const editor = $("#wechat-article-content");
    editor.value += (editor.value ? "\n" : "") + inserted.join("\n");
    $("#wechat-inline-status").textContent = "已上传并插入 " + inserted.length + " 张微信正文图片。";
  } catch (error) { $("#wechat-inline-status").textContent = error.message; }
  finally { button.disabled = false; }
});
$("#wechat-create-draft")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const accountId = $("#wechat-publish-account").value;
  if (!accountId || !wechatCoverMediaId) {
    $("#wechat-publish-message").textContent = "请先选择公众号并上传 JPEG 封面。";
    return;
  }
  button.disabled = true;
  try {
    const result = await api("/api/accounts/" + accountId + "/wechat/drafts", {
      method: "POST",
      body: JSON.stringify({
        title: $("#wechat-article-title").value,
        author: $("#wechat-article-author").value,
        digest: $("#wechat-article-digest").value,
        content: $("#wechat-article-content").value,
        content_source_url: $("#wechat-article-source").value,
        thumb_media_id: wechatCoverMediaId
      })
    });
    $("#wechat-publish-message").textContent = result.notice + " 草稿 ID：" + result.draft.media_id;
    await loadWeChatDrafts(String(accountId));
    $("#wechat-draft-select").value = result.draft.media_id;
  } catch (error) { $("#wechat-publish-message").textContent = error.message; }
  finally { button.disabled = false; }
});
$("#wechat-refresh-drafts")?.addEventListener("click", async () => {
  const id = String($("#wechat-publish-account").value);
  await loadWeChatDrafts(id);
});
$("#wechat-analytics-type")?.addEventListener("change", updateWeChatAnalyticsDateControls);
$("#wechat-analytics-begin")?.addEventListener("change", updateWeChatAnalyticsDateControls);
$("#wechat-load-analytics")?.addEventListener("click", loadWeChatAnalytics);
$("#wechat-draft-select")?.addEventListener("change", () => {
  const button = $("#wechat-submit-publish");
  if (button) button.disabled = wechatPublishOutcomeUnknown || !$("#wechat-draft-select").value;
});
$("#wechat-submit-publish")?.addEventListener("click", async event => {
  const button = event.currentTarget;
  const accountId = $("#wechat-publish-account").value;
  const mediaId = $("#wechat-draft-select").value;
  if (!accountId || !mediaId || wechatPublishOutcomeUnknown) return;
  const draftTitle = $("#wechat-draft-select").selectedOptions[0]?.textContent || mediaId;
  if (!window.confirm("即将提交微信公众号发布任务：\n\n" + draftTitle + "\n\n这将调用微信正式发布接口。发布资格受账号主体、认证状态和平台权限限制；提交成功不代表文章已经公开，必须继续查询微信 publish_status。确认提交？")) return;
  if (!wechatPendingIdempotencyKey) wechatPendingIdempotencyKey = window.crypto.randomUUID();
  button.disabled = true;
  $("#wechat-publish-message").textContent = "正在向微信提交发布任务…";
  try {
    const result = await api("/api/accounts/" + accountId + "/wechat/publish", {
      method: "POST",
      body: JSON.stringify({
        confirm_publish: true,
        idempotency_key: wechatPendingIdempotencyKey,
        media_id: mediaId
      })
    });
    wechatPendingIdempotencyKey = null;
    $("#wechat-publish-id").value = result.submission.provider_video_id || "";
    $("#wechat-publish-message").textContent = result.notice;
    await loadWeChatPublicationHistory(String(accountId));
  } catch (error) {
    if (error.data?.status === "failed") {
      wechatPendingIdempotencyKey = null;
    } else if (error.status == null || error.status === 409 || error.data?.status === "unknown" || error.data?.status === "submitting" || error.status >= 500) {
      $("#wechat-publish-message").textContent = "微信提交结果暂不确定。请先查询公众号后台，系统已锁定本次请求，避免重复发布。";
      await loadWeChatPublicationHistory(String(accountId));
    } else {
      wechatPendingIdempotencyKey = null;
      $("#wechat-publish-message").textContent = error.message;
    }
  } finally {
    button.disabled = wechatPublishOutcomeUnknown || !$("#wechat-draft-select").value;
  }
});
$("#wechat-query-publish")?.addEventListener("click", async () => {
  const accountId = $("#wechat-publish-account").value;
  const publishId = $("#wechat-publish-id").value.trim();
  const root = $("#wechat-publish-status");
  if (!accountId || !publishId) { root.textContent = "请先提交发布任务或填写 publish_id。"; return; }
  root.textContent = "正在查询微信发布状态…";
  try {
    const result = await api("/api/accounts/" + accountId + "/wechat/publish-status", {
      method: "POST", body: JSON.stringify({ publish_id: publishId })
    });
    const status = result.publish;
    const label = { published: "已发布", publishing: "微信处理中", originality_review_failed: "原创审核未通过", publish_failed: "发布失败", platform_review_rejected: "平台审核未通过", deleted: "文章已删除", system_blocked: "系统拦截" }[status.status_label] || status.status_label;
    root.replaceChildren();
    const heading = document.createElement("b"); heading.textContent = label + "（publish_status=" + status.publish_status + "）";
    root.append(heading);
    for (const url of status.article_urls || []) {
      const link = document.createElement("a"); link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; link.textContent = url;
      root.append(link);
    }
    if (status.fail_idx?.length) {
      const fail = document.createElement("small"); fail.textContent = "失败文章序号：" + status.fail_idx.join("、"); root.append(fail);
    }
  } catch (error) { root.textContent = error.message; }
});
$("#analytics-import-submit")?.addEventListener("click", importCreatorAnalytics);
$("#analytics-filter-apply")?.addEventListener("click", loadCreatorAnalytics);
$("#analytics-performance-run")?.addEventListener("click", loadAnalyticsPerformance);
initializeWeChatAnalyticsDates();
updateWeChatAnalyticsDateControls();
api("/api/health").then(data => {
  const el = $("#health");
  if (el) el.textContent = data.ok ? "● 本地服务正常 · v" + data.version : "服务异常";
  refresh().catch(error => message(error.message, true));
}).catch(() => { const el = $("#health"); if (el) el.textContent = "服务状态未知"; });



/* ===== MediaForge v0.4 SPA layer ===== */
/* ==========================================================================
   MediaForge v0.4 · SPA 视图路由 + 情报工作台增强层
   - 视图切换（侧栏 / 移动端嵌入导航 / URL hash）
   - 总览：KPI、近 14 天趋势图、内容流水线、近期排期、热线选题、活跃来源
   - 热点雷达：精选源模板库、来源筛选、分页、一键转选题
   - 选题研究：排序、证据数、详情抽屉（评分拆解 + 证据来源 + 一键生成草稿）
   - AI 创作：草稿库、AI 写作助手（标题建议 / 开头 / 大纲 / 润色 / 精简 / 扩写）
   - 多平台排版工坊：草稿 × 平台版本生成、导出、平台规则速览
   - 内容日历：月度网格视图 + 点击日期快速排期
   - 设置：服务与模型状态、数据备份
   ========================================================================== */

const MF_VIEW_META = {
  overview: { eyebrow: "OVERVIEW", title: "总览", sub: "今天从哪一篇开始？先看赛道、排期和待办。" },
  quick: { eyebrow: "CONTENT KIT", title: "快速创作", sub: "一句话 + 几行素材，变成标题、初稿、图卡和发布素材包。" },
  radar: { eyebrow: "DISCOVERY", title: "热点雷达", sub: "按赛道选几个公开来源，把今天的热点收进来。" },
  profile: { eyebrow: "AUDIENCE", title: "我的赛道", sub: "告诉我们你想为谁写什么，30 秒建好账号画像。" },
  topics: { eyebrow: "INTELLIGENCE", title: "选题库", sub: "看看今天什么值得写，再决定从哪一篇开始。" },
  editor: { eyebrow: "CREATION", title: "写稿台", sub: "编辑、打磨你的草稿；AI 是可选的加速器。" },
  format: { eyebrow: "FORMATTING", title: "多平台排版", sub: "一份核心内容，七种平台表达。" },
  calendar: { eyebrow: "PLANNING", title: "内容日历", sub: "月历排期与计划清单，选题或草稿一键入历。" },
  review: { eyebrow: "EDITORIAL QUALITY", title: "内容诊断", sub: "夸大表达、结构、来源核验与可读性检查。" },
  publish: { eyebrow: "PUBLISHING & ANALYTICS", title: "发布与复盘", sub: "复制、导出、打开创作中心，再记录发布与复盘。" },
  settings: { eyebrow: "SETTINGS", title: "设置", sub: "连接你的 AI 模型（可选）、查看服务状态与备份数据。" },
};
let mfActiveView = "";

function mfEl(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
function mfDate(value, withTime = false) {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  const pad = n => String(n).padStart(2, "0");
  const base = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  return withTime ? `${base} ${pad(d.getHours())}:${pad(d.getMinutes())}` : base;
}
let mfToastTimer = 0;
function mfToast(text, isError = false) {
  const node = $("#toast");
  if (!node) return;
  node.textContent = text;
  node.classList.toggle("is-error", !!isError);
  node.classList.add("is-show");
  clearTimeout(mfToastTimer);
  mfToastTimer = setTimeout(() => node.classList.remove("is-show"), 2800);
}
async function mfCopy(text, okMsg = "已复制到剪贴板") {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement("textarea");
      ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.append(ta); ta.select();
      document.execCommand("copy"); ta.remove();
    }
    mfToast(okMsg);
  } catch (_) {
    mfToast("复制失败，请手动选择文本复制", true);
  }
}
function mfIsViewActive(name) { return mfActiveView === name; }
function mfFriendlyError(messageText) {
  const text = String(messageText || "");
  if (/AI provider is not configured/i.test(text)) {
    return "尚未配置 AI 模型：请在服务端环境变量中设置 MEDIAFORGE_AI_BASE_URL、MEDIAFORGE_AI_MODEL、MEDIAFORGE_AI_API_KEY，然后重启服务。";
  }
  if (/OPENAI_API_KEY|api key/i.test(text) && /missing|not set|invalid/i.test(text)) {
    return "AI 模型配置不可用：请检查 MEDIAFORGE_AI_BASE_URL、MEDIAFORGE_AI_MODEL、MEDIAFORGE_AI_API_KEY 配置。";
  }
  const map = [
    [/A source with this URL already exists/i, "这个订阅源地址已经添加过了。"],
    [/Only the default HTTP or HTTPS port is allowed/i, "订阅源地址只支持默认端口（HTTP 80 或 HTTPS 443）。"],
    [/Localhost feed URLs are blocked/i, "出于安全考虑，不能添加本机（localhost）订阅源地址，请填写公网可访问的 RSS/Atom 地址。"],
    [/Private, loopback, link-local and reserved IPs are blocked/i, "出于安全考虑，不能添加内网、本机或保留 IP 的订阅源地址。"],
    [/Source URL must be an absolute HTTP\(S\) URL/i, "订阅源地址必须是完整的 http:// 或 https:// 链接。"],
    [/Source URL must not contain credentials/i, "订阅源地址不能包含用户名或密码。"],
    [/Source URL contains an invalid port/i, "订阅源地址里的端口无效。"],
    [/Source name is required/i, "请填写订阅源名称。"],
    [/Source is disabled/i, "该订阅源已被停用，请先启用后再同步。"],
    [/Import creator-owned articles before profile analysis|No imported creator articles are available for analysis/i, "请先在「创作者画像」中导入你自己的文章，再运行 AI 画像分析。"],
    [/Article content must be text|Each article needs a title and non-empty content/i, "文章内容格式不正确：每篇文章都需要标题和正文。"],
    [/Article source_url must be an absolute HTTP\(S\) URL without credentials|Source URLs must be credential-free HTTP\(S\) URLs/i, "文章链接必须是完整的 http:// 或 https:// 链接，且不能包含账号密码。"],
    [/An article exceeds the 300,000 character limit|An import batch exceeds the 1,000,000 character limit/i, "文章内容过长，超出了单篇或单次导入的长度上限。"],
    [/Request must be a JSON object/i, "请求格式不正确，请刷新页面后重试。"],
    [/Provide at least a title or body/i, "请至少填写标题或正文后再诊断。"],
    [/Title or body exceeds the review size limit/i, "标题或正文过长，超出了内容诊断的长度上限。"],
    [/Unsupported platform/i, "暂不支持该平台。"],
    [/start_date cannot be later than end_date/i, "开始日期不能晚于结束日期。"],
    [/Dates must use YYYY-MM-DD/i, "日期格式应为 YYYY-MM-DD。"],
    [/Unsupported calendar status/i, "不支持的内容日历状态。"],
    [/Unsupported analytics platform/i, "不支持的数据分析平台。"],
    [/Unsupported image content type|Only valid JPEG, PNG and WebP image files are accepted/i, "仅支持 JPEG、PNG、WebP 格式的图片。"],
    [/Each image upload must be between 1 byte and 20 MiB|Each image must be between 1 byte and 20 MiB/i, "单张图片大小需在 20 MiB 以内。"],
    [/Image upload body was incomplete/i, "图片上传不完整，请重试。"],
    [/Every image must first be uploaded for this Douyin account/i, "请先上传图片，再发布抖音图文。"],
    [/Choose 1–30 unique images uploaded for this Douyin account|Douyin image-text caption must contain 1–1000 characters/i, "抖音图文需要 1–30 张不重复图片，正文 1–1000 字。"],
    [/This account has not granted the video\.create scope/i, "该账号未授予 video.create 权限，请重新授权并申请视频发布能力。"],
    [/Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY|Account token encryption is not configured|Account token encryption is unavailable|Account token encryption is misconfigured/i, "账号令牌加密密钥未配置，暂时无法连接或操作平台账号。"],
    [/Explicit publish confirmation is required|Explicit confirmation that the post is absent from Douyin is required/i, "需要先勾选明确的发布/状态确认，才能继续操作。"],
    [/Publish request outcome is unknown/i, "发布请求结果未知，请先到平台后台核对状态，不要重复提交。"],
    [/A valid idempotency key is required|Idempotency key was already used for different content/i, "发布请求已变化或重复，请刷新页面后重试。"],
    [/AI base URL must be a clean origin\/path|AI endpoint must use HTTPS/i, "AI 接口地址配置不合规：请使用 HTTPS 且不要在地址里带账号、查询参数或片段。"],
    [/Run and save AI evidence analysis for this topic before generating an evidence-assisted draft|Saved research analysis is unavailable for this topic/i, "请先在选题里运行并保存 AI 证据分析，再生成证据辅助草稿。"],
    [/Draft not found/i, "草稿不存在或已被删除。"],
    [/Topic not found/i, "选题不存在或已被删除。"],
    [/Item not found/i, "文章条目不存在或已被删除。"],
    [/Source not found/i, "订阅源不存在或已被删除。"],
    [/Article not found/i, "文章不存在或已被删除。"],
    [/Variant not found/i, "平台版本不存在或已被删除。"],
    [/Calendar entry not found/i, "日历计划不存在或已被删除。"],
    [/Research analysis not found/i, "研究分析记录不存在或已被删除。"],
    [/Connected (WeChat Official )?[Aa]ccount not found/i, "已连接的账号不存在或已解除绑定。"],
    [/WeChat Official Account not found/i, "微信公众号账号不存在或已解除绑定。"],
    [/HTML export is currently available for WeChat variants only/i, "HTML 导出目前仅支持微信公众号平台版本。"],
    [/Invalid OAuth provider/i, "不支持的授权平台。"],
    [/action 支持 titles/i, "不支持的 AI 创作动作。"],
    [/A saved WeChat draft media_id is required|The selected draft was not created by this connected MediaForge account/i, "请选择由当前账号在 MediaForge 中创建的公众号草稿。"],
    [/Each article must be an object/i, "导入的文章数据格式不正确。"],
    [/OAuth state is invalid, expired or already used/i, "授权状态已失效，请重新发起授权。"],
    [/API endpoint not found|route_not_found/i, "接口不存在，请确认本地服务与控制台版本一致。"],
  ];
  for (const [re, replacement] of map) { if (replacement && re.test(text)) return replacement; }
  return text || "操作失败";
}

function mfActivateView(name, options = {}) {
  if (!MF_VIEW_META[name]) name = "overview";
  mfActiveView = name;
  document.querySelectorAll(".view[data-view]").forEach(v => v.classList.toggle("is-active", v.dataset.view === name));
  document.querySelectorAll("[data-view-link]").forEach(a => a.classList.toggle("active", a.dataset.viewLink === name));
  const meta = MF_VIEW_META[name];
  const eyebrowEl = $("#view-eyebrow"), titleEl = $("#view-title"), subEl = $("#view-sub");
  if (eyebrowEl) eyebrowEl.textContent = meta.eyebrow;
  if (titleEl) titleEl.textContent = meta.title;
  if (subEl) subEl.textContent = meta.sub;
  document.title = `${meta.title} · 小K自媒体工坊`;
  try {
    if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  } catch (_) { /* sandboxed iframe may block history */ }
  if (!options.silent) { try { window.scrollTo({ top: 0, behavior: "auto" }); } catch (_) { window.scrollTo(0, 0); } }
  if (name === "overview") loadOverview().catch(() => {});
  if (name === "quick") loadQuickCreate().catch(() => {});
  if (name === "radar") ensureTemplateLibrary();
  if (name === "profile") { loadProfile().catch(() => {}); loadArticleAnalysis().catch(() => {}); }
  if (name === "topics") loadTopics().catch(() => {});
  if (name === "editor") loadDraftLibrary().catch(() => {});
  if (name === "format") loadFormatWorkspace().catch(() => {});
  if (name === "calendar") renderCalendarBoard().catch(() => {});
  if (name === "review") mfPopulateReviewDrafts().catch(() => {});
  if (name === "publish") mfInitPublishAssistant().catch(() => {});
  if (name === "settings") loadSettings().catch(() => {});
  return name;
}

/* 原有代码里的 `$("#editor").scrollIntoView(...)` / `$("#calendar").scrollIntoView(...)` 在 SPA 中
   需要先切到对应视图再滚动。 */
const mfNativeScrollIntoView = Element.prototype.scrollIntoView;
Element.prototype.scrollIntoView = function (...args) {
  const view = this.closest && this.closest(".view[data-view]");
  if (view) mfActivateView(view.dataset.view, { silent: true });
  return mfNativeScrollIntoView.apply(this, args);
};

document.addEventListener("click", (event) => {
  const target = event.target.closest("[data-view-link], [data-goto]");
  if (!target) return;
  event.preventDefault();
  mfActivateView(target.dataset.viewLink || target.dataset.goto);
});
window.addEventListener("hashchange", () => {
  const name = String(location.hash || "").replace(/^#/, "").split("?")[0];
  if (MF_VIEW_META[name] && name !== mfActiveView) mfActivateView(name, { silent: false });
});

/* --------------------------------------------------------------------------
   1. 总览
   -------------------------------------------------------------------------- */
function renderTrendChart(trend) {
  const box = $("#ov-trend");
  if (!box) return;
  const list = Array.isArray(trend) ? trend : [];
  const total = list.reduce((sum, d) => sum + (Number(d.count) || 0), 0);
  const peak = list.reduce((m, d) => Math.max(m, Number(d.count) || 0), 0);
  const tag = $("#ov-trend-tag");
  if (tag) tag.textContent = list.length ? `近 ${list.length} 天 · 共 ${total} 条 · 峰值 ${peak}` : "暂无数据";
  if (!list.length) { box.replaceChildren(mfEl("span", "muted", "暂无趋势数据，先同步来源。")); return; }
  const W = 560, H = 196, left = 30, right = 14, top = 14, bottom = 26;
  const max = Math.max(1, peak);
  const stepX = (W - left - right) / Math.max(1, list.length - 1);
  const pts = list.map((d, i) => ({
    x: left + i * stepX,
    y: top + (H - top - bottom) * (1 - (Number(d.count) || 0) / max),
    date: String(d.date || ""),
    count: Number(d.count) || 0,
  }));
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const baseY = H - bottom;
  const area = `${line} L${pts[pts.length - 1].x.toFixed(1)},${baseY} L${pts[0].x.toFixed(1)},${baseY} Z`;
  const labelIdx = new Set([0, Math.floor((list.length - 1) / 2), list.length - 1]);
  const labels = pts.map((p, i) => labelIdx.has(i)
    ? `<text x="${p.x.toFixed(1)}" y="${H - 7}" text-anchor="middle" font-size="10" fill="var(--text-3)">${p.date.slice(5)}</text>` : "").join("");
  const dots = pts.map(p => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3" fill="var(--panel)" stroke="var(--accent)" stroke-width="2"><title>${p.date}：${p.count} 条</title></circle>`).join("");
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="近 ${list.length} 天采集趋势">
    <defs><linearGradient id="mf-trend-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.30"/>
      <stop offset="100%" stop-color="var(--accent)" stop-opacity="0.02"/>
    </linearGradient></defs>
    <line x1="${left}" y1="${baseY}" x2="${W - right}" y2="${baseY}" stroke="var(--line)" stroke-width="1"/>
    <line x1="${left}" y1="${(top + baseY) / 2}" x2="${W - right}" y2="${(top + baseY) / 2}" stroke="var(--line-2)" stroke-dasharray="4 4"/>
    <path d="${area}" fill="url(#mf-trend-grad)"/>
    <path d="${line}" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
    ${dots}${labels}
  </svg>`;
}

function renderOnboarding(data, aiStatus, profileData) {
  const box = $("#ov-onboard-steps");
  const panel = $("#ov-onboarding");
  if (!box || !panel) return;
  const profile = profileData?.profile || {};
  const topics = Object.values(data.topics_by_status || {}).reduce((a, b) => a + (Number(b) || 0), 0);
  const steps = [
    { key: "profile", done: Boolean(String(profile.niche || "").trim()), title: "选定你的赛道", note: String(profile.niche || "").trim() ? `赛道：${safeText(String(profile.niche).slice(0, 20))}` : "点一个方向，自动填好画像（约 30 秒）", goto: "profile" },
    { key: "sources", done: Number(data.sources_total || 0) > 0, title: "订阅热点来源", note: Number(data.sources_total || 0) > 0 ? `已添加 ${data.sources_total} 个来源` : "按分类一键订阅 2–3 组公开来源", goto: "radar" },
    { key: "topics", done: topics > 0, title: "生成第一批选题", note: topics > 0 ? `已有 ${topics} 个选题候选` : "采集内容后一键生成带评分的选题", goto: "topics" },
    { key: "drafts", done: Number(data.drafts_saved || 0) > 0, title: "保存第一篇草稿", note: Number(data.drafts_saved || 0) > 0 ? `已保存 ${data.drafts_saved} 篇草稿` : "用「本地提纲（免 AI）」就能起稿", goto: "editor" },
  ];
  const doneCount = steps.filter(step => step.done).length;
  panel.hidden = doneCount === steps.length;
  const progress = $("#ov-onboard-progress");
  if (progress) progress.textContent = `${doneCount} / ${steps.length}`;
  box.replaceChildren(...steps.map((step, index) => {
    const btn = mfEl("button", "onboard-step" + (step.done ? " is-done" : ""));
    btn.type = "button"; btn.dataset.goto = step.goto;
    btn.append(mfEl("span", "ob-num", step.done ? "✓" : String(index + 1)), mfEl("b", "", step.title), mfEl("small", "", step.note));
    return btn;
  }));
}

async function loadOverview() {
  let data;
  try { data = await api("/api/overview"); } catch (error) { return; }
  let aiStatus = null, profileData = null;
  try { [aiStatus, profileData] = await Promise.all([api("/api/ai/status"), api("/api/profile")]); } catch (_) {}
  renderOnboarding(data, aiStatus, profileData);
  mfRenderOverviewStudio(data, aiStatus, profileData);
  const byStatus = data.topics_by_status || {};
  const topicTotal = Object.values(byStatus).reduce((a, b) => a + (Number(b) || 0), 0);
  const topicPending = (byStatus.suggested || 0) + (byStatus.saved || 0) + (byStatus.in_progress || 0);

  const kpiBox = $("#ov-kpis");
  if (kpiBox) {
    const kpis = [
      ["选题候选", topicTotal, `待处理 ${topicPending} 个`, "topics"],
      ["平台版本", data.variants_total || 0, "已生成多平台文案", "format"],
      ["证据分析", data.research_analyses_total || 0, "研究分析记录", "topics"],
      ["待发布排期", data.calendar_pending || 0, "计划中 / 准备完成", "calendar"],
      ["启用来源", `${data.sources_enabled ?? 0}/${data.sources_total ?? 0}`, "公开 RSS / Atom", "radar"],
    ];
    kpiBox.replaceChildren(...kpis.map(([label, value, note, view]) => {
      const card = mfEl("button", "kpi-card");
      card.type = "button";
      card.style.textAlign = "left";
      card.style.cursor = "pointer";
      card.dataset.goto = view;
      card.append(mfEl("small", "", label), mfEl("b", "", String(value)), mfEl("em", "", note));
      return card;
    }));
  }

  renderTrendChart(data.trend);

  const pipe = $("#ov-pipeline");
  if (pipe) {
    const steps = [
      ["01", "热点采集", "已采集内容条目", data.items_total ?? 0, "radar"],
      ["02", "选题候选", "规则引擎生成的候选", topicTotal, "topics"],
      ["03", "可编辑草稿", "已保存的草稿", data.drafts_saved ?? 0, "editor"],
      ["04", "平台版本", "多平台排版产物", data.variants_total ?? 0, "format"],
      ["05", "内容排期", "待发布 / 准备完成", data.calendar_pending ?? 0, "calendar"],
    ];
    pipe.replaceChildren(...steps.map(([idx, title, note, num, view]) => {
      const row = document.createElement("a");
      row.className = "pipe-step"; row.href = "#" + view; row.dataset.goto = view;
      row.append(mfEl("span", "pipe-idx", idx));
      const body = mfEl("span", "pipe-body");
      body.append(mfEl("b", "", title), mfEl("small", "", note));
      row.append(body, mfEl("span", "pipe-num", String(num)));
      return row;
    }));
  }

  const upcoming = $("#ov-upcoming");
  if (upcoming) {
    const rows = data.upcoming_calendar || [];
    if (!rows.length) upcoming.replaceChildren(mfEl("span", "muted", "暂无排期。可在内容日历或选题卡片中加入计划。"));
    else upcoming.replaceChildren(...rows.map(entry => {
      const item = document.createElement("a");
      item.className = "mini-item"; item.href = "#calendar"; item.dataset.goto = "calendar";
      const title = mfEl("b", "", entry.title || "未命名计划");
      const meta = `${mfDate(entry.scheduled_at, true)} · ${(calendarPlatformLabels[entry.platform] || "未指定平台")} · ${(calendarStatusLabels[entry.status] || entry.status)}`;
      item.append(title, mfEl("small", "", meta));
      return item;
    }));
  }

  const topicBox = $("#ov-topics");
  if (topicBox) {
    const rows = data.recent_topics || [];
    if (!rows.length) topicBox.replaceChildren(mfEl("span", "muted", "暂无选题。去「选题库」点击生成选题。"));
    else topicBox.replaceChildren(...rows.map(topic => {
      const item = document.createElement("button");
      item.type = "button"; item.className = "mini-item";
      item.style.textAlign = "left"; item.style.cursor = "pointer"; item.style.background = "";
      const title = mfEl("b");
      title.append(mfEl("span", "mini-score", `${topic.score} 分`), document.createTextNode(topic.title || "未命名选题"));
      item.append(title, mfEl("small", "", `${(mfStatusLabels[topic.status] || topic.status || "")} · 证据 ${topic.evidence_count ?? 1} 条`));
      item.addEventListener("click", () => { mfActivateView("topics"); openTopicDrawer(topic.id).catch(() => {}); });
      return item;
    }));
  }

  const itemBox = $("#ov-items");
  if (itemBox) {
    const rows = data.recent_items || [];
    if (!rows.length) itemBox.replaceChildren(mfEl("span", "muted", "暂无采集内容。去「热点雷达」添加来源并同步。"));
    else itemBox.replaceChildren(...rows.map(item => {
      const link = document.createElement("a");
      link.className = "mini-item"; link.href = item.url || "#"; link.target = "_blank"; link.rel = "noopener noreferrer";
      link.append(mfEl("b", "", item.title || "未命名内容"), mfEl("small", "", `${item.source_name || ""} · ${mfDate(item.published_at || item.fetched_at)}`));
      return link;
    }));
  }

  const srcBox = $("#ov-sources");
  if (srcBox) {
    const rows = data.top_sources || [];
    if (!rows.length) srcBox.replaceChildren(mfEl("span", "muted", "还没有来源。"));
    else {
      const max = Math.max(1, ...rows.map(r => Number(r.item_count) || 0));
      srcBox.replaceChildren(...rows.map(r => {
        const row = mfEl("div", "source-bar");
        const name = mfEl("span", "", r.name || "未命名来源"); name.title = r.name || "";
        const track = mfEl("div", "bar-track");
        const fill = mfEl("div", "bar-fill");
        fill.style.width = `${Math.max(4, Math.round(100 * (Number(r.item_count) || 0) / max))}%`;
        track.append(fill);
        row.append(name, track, mfEl("b", "", `${r.item_count ?? 0} 条`));
        return row;
      }));
    }
  }
}

/* --------------------------------------------------------------------------
   2. 热点雷达：来源模板库 + 条目分页/筛选/转选题
   -------------------------------------------------------------------------- */
let mfTemplatesLoaded = false;
let mfTemplateData = null;
let mfTemplateFilter = "all";
const mfTemplateSourceUrls = new Set();

function mfTemplateSubscribed(tpl) {
  return mfTemplateSourceUrls.has(String(tpl.url || "").trim());
}

async function mfRefreshTemplateSourceState() {
  try {
    const data = await api("/api/sources");
    mfTemplateSourceUrls.clear();
    for (const source of (data.sources || [])) mfTemplateSourceUrls.add(String(source.url || "").trim());
  } catch (_) { /* 保留现有状态 */ }
}

async function mfSubscribeTemplate(tpl, button, card) {
  if (button) button.disabled = true;
  try {
    await api("/api/sources", { method: "POST", body: JSON.stringify({ name: tpl.name, url: tpl.url }) });
    mfTemplateSourceUrls.add(String(tpl.url || "").trim());
    if (card) card.classList.add("is-subscribed");
    if (button) { button.textContent = "已订阅 ✓"; button.disabled = true; }
    mfToast(`已订阅：${tpl.name}，点「同步全部来源」开始采集`);
    await loadSources();
    return true;
  } catch (error) {
    if (/存在|duplicate|already/i.test(error.message || "")) {
      mfTemplateSourceUrls.add(String(tpl.url || "").trim());
      if (card) card.classList.add("is-subscribed");
      if (button) { button.textContent = "已订阅 ✓"; button.disabled = true; }
      return true;
    }
    if (button) button.disabled = false;
    mfToast(error.message || "订阅失败", true);
    return false;
  }
}

async function mfSubscribeCategory(category, trigger) {
  if (trigger) trigger.disabled = true;
  const targets = (category.items || []).filter(tpl => !mfTemplateSubscribed(tpl));
  if (!targets.length) { mfToast("本类来源都已经订阅过了"); if (trigger) trigger.disabled = false; return; }
  let added = 0, failed = 0;
  for (const tpl of targets) {
    try {
      await api("/api/sources", { method: "POST", body: JSON.stringify({ name: tpl.name, url: tpl.url }) });
      mfTemplateSourceUrls.add(String(tpl.url || "").trim());
      added += 1;
    } catch (error) {
      if (/存在|duplicate|already/i.test(error.message || "")) {
        mfTemplateSourceUrls.add(String(tpl.url || "").trim());
      } else { failed += 1; }
    }
  }
  mfToast(`「${category.name}」已加入 ${added} 个来源${failed ? `，${failed} 个失败` : ""}，记得点「同步全部来源」`);
  await loadSources();
  mfRenderTemplateLibrary();
}

function mfRenderTemplateLibrary() {
  const box = $("#template-list");
  if (!box || !mfTemplateData) return;
  const categories = mfTemplateData.categories || [];
  const allCount = categories.reduce((sum, cat) => sum + (cat.items || []).length, 0);
  const stats = mfEl("div", "tpl-filter-hint", `共 ${allCount} 个公开来源 · 已订阅 ${mfTemplateSourceUrls.size} 个；建议每个赛道先选 2–3 个，不用全订阅。`);
  const filterBar = mfEl("div", "tpl-filter-bar");
  const filterOptions = [{ name: "all", label: `全部方向 (${allCount})` }, ...categories.map(cat => ({ name: cat.name, label: `${cat.name} (${cat.items.length})` }))];
  for (const opt of filterOptions) {
    const chip = mfEl("button", "tpl-filter-chip" + (mfTemplateFilter === opt.name ? " is-active" : ""), opt.label);
    chip.type = "button";
    chip.addEventListener("click", () => { mfTemplateFilter = opt.name; mfRenderTemplateLibrary(); });
    filterBar.append(chip);
  }
  const visible = mfTemplateFilter === "all" ? categories : categories.filter(cat => cat.name === mfTemplateFilter);
  const actionRow = mfEl("div", "tpl-filter-actions");
  actionRow.append(stats);
  if (visible.length === 1) {
    const subAll = mfEl("button", "ghost-btn", `订阅「${visible[0].name}」全部（${visible[0].items.length} 个）`);
    subAll.type = "button";
    subAll.disabled = visible[0].items.every(mfTemplateSubscribed);
    if (subAll.disabled) subAll.textContent = "本类已全部订阅 ✓";
    subAll.addEventListener("click", () => mfSubscribeCategory(visible[0], subAll));
    actionRow.append(subAll);
  }
  const frag = document.createDocumentFragment();
  frag.append(filterBar, actionRow);
  for (const cat of visible) {
    const group = mfEl("div", "template-group");
    const heading = mfEl("h4");
    heading.append(document.createTextNode(cat.name), mfEl("span", "", `${cat.items.length} 个源`));
    const pending = cat.items.filter(tpl => !mfTemplateSubscribed(tpl));
    const subCat = mfEl("button", "link-btn", pending.length ? `订阅本类全部（${pending.length}）` : "本类已全部订阅 ✓");
    subCat.type = "button";
    subCat.disabled = !pending.length;
    subCat.addEventListener("click", () => mfSubscribeCategory(cat, subCat));
    heading.append(subCat);
    const grid = mfEl("div", "template-grid");
    for (const tpl of cat.items) {
      const subscribed = mfTemplateSubscribed(tpl);
      const card = mfEl("div", "template-card" + (subscribed ? " is-subscribed" : ""));
      card.append(mfEl("b", "", tpl.name));
      card.append(mfEl("small", "", tpl.desc || ""));
      const meta = mfEl("div", "template-meta");
      meta.append(mfEl("span", "chip", cat.name), mfEl("span", "chip gray", tpl.url.includes("atom") ? "Atom" : "RSS"));
      card.append(meta);
      const templateUrlText = mfEl("small", "", tpl.url);
      templateUrlText.title = tpl.url;
      card.append(templateUrlText);
      const btn = mfEl("button", "", subscribed ? "已订阅 ✓" : "一键订阅");
      btn.type = "button";
      btn.disabled = subscribed;
      btn.addEventListener("click", () => mfSubscribeTemplate(tpl, btn, card));
      card.append(btn);
      grid.append(card);
    }
    group.append(heading, grid);
    frag.append(group);
  }
  box.replaceChildren(frag);
}

async function ensureTemplateLibrary(force = false) {
  const box = $("#template-list");
  if (!box) return;
  if (mfTemplatesLoaded && !force) { mfRenderTemplateLibrary(); return; }
  try {
    const [data] = await Promise.all([api("/api/sources/templates"), mfRefreshTemplateSourceState()]);
    mfTemplatesLoaded = true;
    mfTemplateData = data;
    mfRenderTemplateLibrary();
  } catch (error) {
    box.replaceChildren(mfEl("span", "muted", "模板库暂时不可用：" + error.message));
  }
}

const mfItemView = { offset: 0, limit: 30, count: 0, sourceId: "" };
function mfRenderItemRow(item) {
  const row = document.createElement("article");
  row.className = "item-row";
  const title = document.createElement("a");
  title.textContent = safeText(item.title);
  title.href = safeText(item.url);
  title.target = "_blank"; title.rel = "noopener noreferrer";
  const summary = document.createElement("p");
  summary.textContent = safeText(item.summary);
  const foot = mfEl("div", "item-foot");
  const meta = mfEl("small");
  const multi = (item.source_count || 0) > 1 ? ` · ${item.source_count} 个来源` : "";
  meta.textContent = `${safeText(item.source_name)} · ${mfDate(item.published_at || item.fetched_at, true)}${multi}`;
  const convert = mfEl("button", "ghost-btn", "转为选题");
  convert.type = "button";
  convert.addEventListener("click", async () => {
    convert.disabled = true;
    try {
      const result = await api(`/api/items/${item.id}/topic`, { method: "POST", body: "{}" });
      convert.textContent = "已转选题 ✓";
      mfToast(result.notice || "已生成选题候选");
      loadTopics().catch(() => {});
    } catch (error) {
      convert.disabled = false;
      mfToast(error.message, true);
    }
  });
  foot.append(meta, convert);
  row.append(title, summary, foot);
  return row;
}
async function mfFetchItemsPage(append) {
  const params = new URLSearchParams();
  params.set("limit", String(mfItemView.limit));
  params.set("offset", String(mfItemView.offset));
  if (itemQuery) params.set("q", itemQuery);
  if (mfItemView.sourceId) params.set("source_id", mfItemView.sourceId);
  const data = await api("/api/items?" + params.toString());
  const items = data.items || [];
  mfItemView.count = Number(data.count ?? items.length);
  const countEl = $("#item-count"); if (countEl) countEl.textContent = `${mfItemView.count} 条`;
  const range = $("#item-range");
  if (range) range.textContent = mfItemView.count ? `已显示 ${Math.min(mfItemView.offset + items.length, mfItemView.count)} / ${mfItemView.count} 条` : "";
  const list = $("#item-list");
  if (!list) return;
  if (!append) list.replaceChildren();
  if (!items.length && !append) {
    list.append(mfEl("span", "muted", itemQuery || mfItemView.sourceId ? "没有匹配的内容，试试更换关键词或来源筛选。" : "同步来源后，采集到的文章会显示在这里。"));
  }
  const frag = document.createDocumentFragment();
  items.forEach(item => frag.append(mfRenderItemRow(item)));
  list.append(frag);
  const more = $("#item-load-more");
  if (more) more.hidden = mfItemView.offset + items.length >= mfItemView.count;
}
async function mfLoadItems() {
  mfItemView.offset = 0;
  await mfFetchItemsPage(false);
}
loadItems = mfLoadItems;

const mfOrigLoadSources = loadSources;
loadSources = async function () {
  await mfOrigLoadSources();
  try {
    const data = await api("/api/sources");
    const select = $("#item-source-filter");
    if (select) {
      const prev = select.value || mfItemView.sourceId;
      select.replaceChildren(mfEl("option", "", "全部来源"));
      select.firstChild.value = "";
      for (const s of data.sources || []) {
        const opt = document.createElement("option");
        opt.value = String(s.id); opt.textContent = s.name;
        select.append(opt);
      }
      if ([...select.options].some(o => o.value === prev)) select.value = prev;
    }
  } catch (_) { /* 保留旧选项 */ }
  if (mfTemplatesLoaded && mfTemplateData) {
    await mfRefreshTemplateSourceState();
    mfRenderTemplateLibrary();
  }
};
$("#item-source-filter")?.addEventListener("change", (event) => {
  mfItemView.sourceId = event.currentTarget.value || "";
  mfLoadItems().catch(error => message(error.message, true));
});
$("#item-load-more")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  btn.disabled = true;
  mfItemView.offset += mfItemView.limit;
  try { await mfFetchItemsPage(true); } catch (error) { message(error.message, true); mfItemView.offset = Math.max(0, mfItemView.offset - mfItemView.limit); }
  finally { btn.disabled = false; }
});
$("#btn-show-templates")?.addEventListener("click", async (event) => {
  const box = $("#template-list");
  if (!box) return;
  const show = box.hidden;
  box.hidden = !show;
  event.currentTarget.textContent = show ? "收起模板库" : "展开模板库";
  if (show) await ensureTemplateLibrary();
});

/* --------------------------------------------------------------------------
   3. 选题研究：排序 + 证据数 + 详情抽屉
   -------------------------------------------------------------------------- */
const mfStatusLabels = { suggested: "待处理", saved: "已收藏", in_progress: "创作中", done: "已完成", dismissed: "已忽略" };
const mfScoreLabels = {
  relevance: "关键词相关度", freshness: "时效分", source_evidence: "来源证据分",
  source_count: "来源数量", evidence_count: "证据条数", matched_keywords: "命中关键词",
  completeness: "摘要完整度",
};
function openDrawerShell(title) {
  const drawer = $("#topic-drawer"), backdrop = $("#drawer-backdrop"), titleEl = $("#drawer-title"), body = $("#drawer-body");
  if (!drawer || !body) return null;
  if (titleEl) titleEl.textContent = title || "详情";
  body.replaceChildren();
  drawer.hidden = false; if (backdrop) backdrop.hidden = false;
  return body;
}
function closeTopicDrawer() {
  const drawer = $("#topic-drawer"), backdrop = $("#drawer-backdrop");
  if (drawer) drawer.hidden = true;
  if (backdrop) backdrop.hidden = true;
}
$("#drawer-close")?.addEventListener("click", closeTopicDrawer);
$("#drawer-backdrop")?.addEventListener("click", closeTopicDrawer);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeTopicDrawer(); });

async function openTopicDrawer(topicId) {
  const body = openDrawerShell("选题详情");
  if (!body) return;
  body.append(mfEl("p", "muted", "正在读取选题详情…"));
  let topic;
  try {
    const data = await api(`/api/topics/${topicId}`);
    topic = data.topic;
  } catch (error) {
    body.replaceChildren(mfEl("p", "message error", error.message || "读取失败"));
    return;
  }
  const titleEl = $("#drawer-title"); if (titleEl) titleEl.textContent = topic.title || "选题详情";
  body.replaceChildren();

  const meta = mfEl("div", "format-meta");
  meta.append(mfEl("span", "topic-score", `规则分 ${topic.score}/100`));
  meta.append(mfEl("span", "tag", mfStatusLabels[topic.status] || topic.status || "待处理"));
  if (topic.evidence_count) meta.append(mfEl("span", "tag", `${topic.evidence_count} 条证据`));
  if (topic.evidence_source_count) meta.append(mfEl("span", "tag", `${topic.evidence_source_count} 个来源`));
  if (topic.published_at) meta.append(mfEl("span", "tag", `来源发布 ${mfDate(topic.published_at, true)}`));
  body.append(meta);

  const actions = mfEl("div", "drawer-actions");
  const draftBtn = mfEl("button", "", "生成 AI 草稿");
  draftBtn.type = "button";
  draftBtn.addEventListener("click", async () => {
    draftBtn.disabled = true;
    try {
      const result = await api("/api/drafts/generate", { method: "POST", body: JSON.stringify({ topic_id: topic.id }) });
      await loadPlatforms();
      renderDraft(result.draft, result.notice);
      closeTopicDrawer();
      mfActivateView("editor", { silent: true });
      mfToast(`草稿 #${result.draft.id} 已生成`);
      loadDraftLibrary().catch(() => {});
    } catch (error) { mfToast(mfFriendlyError(error.message), true); }
    finally { draftBtn.disabled = false; }
  });
  const briefLink = document.createElement("a");
  briefLink.className = "ghost-btn";
  briefLink.href = `/api/topics/${topic.id}/brief?format=markdown`;
  briefLink.download = `mediaforge-topic-${topic.id}-brief.md`;
  briefLink.textContent = "下载研究简报 Markdown";
  const copyBtn = mfEl("button", "ghost-btn", "复制选题标题");
  copyBtn.type = "button";
  copyBtn.addEventListener("click", () => mfCopy(topic.title || "", "选题标题已复制"));
  actions.append(draftBtn, briefLink, copyBtn);
  if (topic.source_url) {
    const srcLink = document.createElement("a");
    srcLink.className = "ghost-btn"; srcLink.href = topic.source_url; srcLink.target = "_blank"; srcLink.rel = "noopener noreferrer";
    srcLink.textContent = "打开原始来源";
    actions.append(srcLink);
  }
  body.append(actions);

  if (topic.suggested_angle) {
    const sec = mfEl("div", "drawer-section");
    sec.append(mfEl("h4", "", "推荐切入角度"), mfEl("p", "", topic.suggested_angle));
    body.append(sec);
  }
  if (topic.rationale) {
    const sec = mfEl("div", "drawer-section");
    sec.append(mfEl("h4", "", "评分依据"), mfEl("p", "", topic.rationale));
    body.append(sec);
  }
  if (topic.score_breakdown && typeof topic.score_breakdown === "object") {
    const sec = mfEl("div", "drawer-section");
    sec.append(mfEl("h4", "", "评分拆解"));
    const list = mfEl("div", "kv-list");
    for (const [key, value] of Object.entries(topic.score_breakdown)) {
      const row = mfEl("div", "kv-row");
      row.append(mfEl("span", "", mfScoreLabels[key] || key));
      row.append(mfEl("b", "", Array.isArray(value) ? (value.length ? value.join("、") : "未命中") : String(value)));
      list.append(row);
    }
    sec.append(list);
    body.append(sec);
  }
  const evidence = topic.evidence || [];
  const evSec = mfEl("div", "drawer-section");
  evSec.append(mfEl("h4", "", `证据来源（${evidence.length}）`));
  if (!evidence.length) evSec.append(mfEl("p", "muted", "暂无证据条目。"));
  for (const ev of evidence) {
    const card = mfEl("div", "research-claim");
    const link = document.createElement("a");
    link.href = ev.url || "#"; link.target = "_blank"; link.rel = "noopener noreferrer";
    link.textContent = ev.title || ev.url || "未命名来源";
    link.style.fontWeight = "650";
    card.append(link);
    card.append(mfEl("small", "", `${ev.source_name || ""}${ev.author ? " · " + ev.author : ""} · ${mfDate(ev.published_at || ev.fetched_at, true)}`));
    if (ev.summary) card.append(mfEl("p", "", String(ev.summary).slice(0, 320)));
    evSec.append(card);
  }
  body.append(evSec);
}

let mfTopicsDecorating = 0;
async function mfDecorateTopics() {
  const list = $("#topic-list");
  if (!list || !list.querySelector(".topic-row")) return;
  const seq = ++mfTopicsDecorating;
  const statusFilter = $("#topic-filter")?.value || "";
  let data;
  try { data = await api("/api/topics" + (statusFilter ? "?status=" + encodeURIComponent(statusFilter) : "")); } catch (_) { return; }
  if (seq !== mfTopicsDecorating) return;
  const byTitle = new Map();
  for (const topic of data.topics || []) {
    if (!byTitle.has(topic.title)) byTitle.set(topic.title, []);
    byTitle.get(topic.title).push(topic);
  }
  const rows = [...list.querySelectorAll(".topic-row")];
  for (const row of rows) {
    const titleEl = row.querySelector("b");
    const title = (titleEl?.textContent || "").trim();
    const pool = byTitle.get(title) || [];
    const topic = pool.shift();
    if (!topic) continue;
    row.dataset.topicId = String(topic.id);
    row.dataset.score = String(topic.score ?? 0);
    row.dataset.created = String(topic.created_at || topic.id || "");
    const heading = row.querySelector(".topic-top") || row.firstElementChild;
    if (heading && (topic.evidence_count || 0) > 1 && !heading.querySelector(".evidence-tag")) {
      heading.append(mfEl("span", "tag evidence-tag", `${topic.evidence_count} 条证据`));
    }
    if (titleEl) {
      titleEl.style.cursor = "pointer";
      titleEl.title = "点击查看选题详情";
      titleEl.addEventListener("click", () => openTopicDrawer(topic.id).catch(() => {}));
    }
    const primary = row.querySelector(".topic-primary") || row.querySelector(".topic-actions");
    if (primary && !primary.querySelector("[data-detail-btn]")) {
      const detailBtn = mfEl("button", "ghost-btn", "查看详情");
      detailBtn.type = "button";
      detailBtn.dataset.detailBtn = "1";
      detailBtn.addEventListener("click", () => openTopicDrawer(topic.id).catch(() => {}));
      const toggle = primary.querySelector(".topic-more-toggle");
      if (toggle) primary.insertBefore(detailBtn, toggle); else primary.append(detailBtn);
    }
  }
  const sort = $("#topic-sort")?.value || "score";
  rows.sort((a, b) => sort === "new"
    ? String(b.dataset.created || "").localeCompare(String(a.dataset.created || "")) || Number(b.dataset.topicId || 0) - Number(a.dataset.topicId || 0)
    : Number(b.dataset.score || 0) - Number(a.dataset.score || 0));
  rows.forEach(row => list.append(row));
}
const mfOrigLoadTopics = loadTopics;
loadTopics = async function () {
  await mfOrigLoadTopics();
  await mfDecorateTopics();
};
$("#topic-sort")?.addEventListener("change", () => loadTopics().catch(error => { $("#topic-message").textContent = error.message; }));

/* --------------------------------------------------------------------------
   4. AI 创作：草稿库 + AI 写作助手
   -------------------------------------------------------------------------- */
let mfCurrentDraft = null;
let mfPendingFormatDraft = "";
let mfPendingFormatPlatform = "";
let mfPendingPublishDraft = "";
let mfPendingPublishPlatform = "";
function mfMarkCurrentDraft() {
  document.querySelectorAll("#draft-list .draft-item").forEach(btn => {
    btn.classList.toggle("is-current", !!(mfCurrentDraft && String(btn.dataset.draftId) === String(mfCurrentDraft.id)));
  });
}
function mfSyncComposeUI() {
  const box = $("#compose-tools");
  if (!box) return;
  if (!mfCurrentDraft) { box.hidden = true; return; }
  box.hidden = false;
  const target = $("#compose-target"); if (target) target.textContent = `草稿 #${mfCurrentDraft.id}`;
  const result = $("#compose-result"); if (result) { result.hidden = true; result.replaceChildren(); }
}
async function loadDraftLibrary() {
  const list = $("#draft-list");
  if (!list) return;
  let data;
  try { data = await api("/api/drafts"); } catch (error) { list.replaceChildren(mfEl("span", "muted", "草稿库暂时不可用：" + error.message)); return; }
  const drafts = data.drafts || [];
  const countEl = $("#draft-count"); if (countEl) countEl.textContent = String(drafts.length);
  if (!drafts.length) {
    list.replaceChildren(mfEl("span", "muted", "还没有草稿。去「选题研究」生成一份 AI 草稿。"));
  } else {
    list.replaceChildren(...drafts.map(d => {
      const btn = mfEl("button", "draft-item");
      btn.type = "button"; btn.dataset.draftId = String(d.id);
      btn.append(mfEl("b", "", d.title || "未命名草稿"));
      btn.append(mfEl("small", "", `#${d.id} · ${mfDate(d.created_at, true)} · ${d.model || "未知模型"}`));
      btn.addEventListener("click", async () => {
        try {
          const res = await api(`/api/drafts/${d.id}`);
          await loadPlatforms();
          renderDraft(res.draft, `已载入草稿 #${res.draft.id}（创建于 ${mfDate(res.draft.created_at, true)}）`);
          mfActivateView("editor", { silent: true });
        } catch (error) { mfToast(error.message, true); }
      });
      return btn;
    }));
  }
  mfMarkCurrentDraft();
}

const mfOrigRenderDraft = renderDraft;
renderDraft = function (draft, noticeText) {
  mfCurrentDraft = draft || null;
  mfOrigRenderDraft(draft, noticeText);
  $("#draft-output")?.classList.remove("muted");
  mfSyncComposeUI();
  mfMarkCurrentDraft();
};

function mfEditorFields() {
  const titleEl = document.querySelector("#draft-output .draft-title-input");
  const bodyEl = document.querySelector("#draft-output .draft-body-editor");
  return { titleEl, bodyEl };
}
function mfEditorNote() { return document.querySelector("#draft-output > small"); }
async function mfSaveCurrentDraft(title, bodyMarkdown, okMessage) {
  if (!mfCurrentDraft) throw new Error("请先打开一份草稿");
  const res = await api(`/api/drafts/${mfCurrentDraft.id}`, {
    method: "PUT", body: JSON.stringify({ title, body_markdown: bodyMarkdown }),
  });
  mfCurrentDraft = res.draft;
  const note = mfEditorNote();
  if (note) note.textContent = res.notice || "已保存";
  loadDraftLibrary().catch(() => {});
  if (okMessage) mfToast(okMessage);
  return res.draft;
}

async function mfRunCompose(action, button) {
  if (!mfCurrentDraft) { mfToast("请先在草稿库打开一份草稿，或从选题生成草稿。", true); return; }
  const { titleEl, bodyEl } = mfEditorFields();
  const title = titleEl ? titleEl.value : mfCurrentDraft.title;
  const body = bodyEl ? bodyEl.value : mfCurrentDraft.body_markdown;
  const resultBox = $("#compose-result");
  button.disabled = true;
  try {
    // 先把编辑器里的最新内容落库，保证 AI 基于最新文本工作
    if (title !== mfCurrentDraft.title || body !== mfCurrentDraft.body_markdown) {
      await mfSaveCurrentDraft(title, body, null);
    }
    const res = await api(`/api/drafts/${mfCurrentDraft.id}/compose`, {
      method: "POST", body: JSON.stringify({ action, count: 5 }),
    });
    if (!resultBox) return;
    resultBox.hidden = false;
    resultBox.replaceChildren();
    if (action === "titles") {
      resultBox.append(mfEl("h4", "", "AI 标题建议（点击应用即保存）"));
      const titles = res.titles || [];
      if (!titles.length) resultBox.append(mfEl("p", "muted", "模型没有返回标题建议。"));
      titles.forEach((t, i) => {
        const row = mfEl("div", "compose-title-option");
        row.append(mfEl("span", "", t));
        const apply = mfEl("button", "", "应用");
        apply.type = "button";
        apply.addEventListener("click", async () => {
          apply.disabled = true;
          try {
            const cur = mfEditorFields();
            const nextTitle = String(t).replace(/^["“”\s]+|["“”\s]+$/g, "");
            if (cur.titleEl) cur.titleEl.value = nextTitle;
            await mfSaveCurrentDraft(nextTitle, cur.bodyEl ? cur.bodyEl.value : mfCurrentDraft.body_markdown, "标题已应用并保存");
          } catch (error) { mfToast(error.message, true); apply.disabled = false; }
        });
        row.append(apply);
        resultBox.append(row);
      });
    } else {
      const labels = { polish: "润色结果", shorten: "精简结果", expand: "扩写结果", outline: "文章大纲", hook: "开头钩子" };
      resultBox.append(mfEl("h4", "", labels[action] || "AI 结果"));
      const pre = document.createElement("pre");
      pre.textContent = res.result || "";
      resultBox.append(pre);
      if (res.notice) resultBox.append(mfEl("p", "hint", res.notice));
      const actions = mfEl("div", "drawer-actions");
      const apply = mfEl("button", "", action === "outline" || action === "hook" ? "插入到正文开头" : "替换正文并保存");
      apply.type = "button";
      apply.addEventListener("click", async () => {
        apply.disabled = true;
        try {
          const cur = mfEditorFields();
          const result = res.result || "";
          const nextBody = (action === "outline" || action === "hook")
            ? result + "\n\n" + (cur.bodyEl ? cur.bodyEl.value : mfCurrentDraft.body_markdown)
            : result;
          if (cur.bodyEl) cur.bodyEl.value = nextBody;
          await mfSaveCurrentDraft(cur.titleEl ? cur.titleEl.value : mfCurrentDraft.title, nextBody, "AI 结果已写入草稿并保存");
        } catch (error) { mfToast(error.message, true); apply.disabled = false; }
      });
      const copy = mfEl("button", "ghost-btn", "复制结果");
      copy.type = "button";
      copy.addEventListener("click", () => mfCopy(res.result || "", "已复制 AI 结果"));
      actions.append(apply, copy);
      resultBox.append(actions);
    }
  } catch (error) {
    const friendly = mfFriendlyError(error.message);
    if (resultBox) {
      resultBox.hidden = false;
      resultBox.replaceChildren(mfEl("p", "message error", friendly));
    }
    mfToast(friendly, true);
  } finally { button.disabled = false; }
}
document.querySelectorAll("#compose-tools [data-compose]").forEach(btn => {
  btn.addEventListener("click", () => mfRunCompose(btn.dataset.compose, btn));
});

/* --------------------------------------------------------------------------
   5. 多平台排版工坊
   -------------------------------------------------------------------------- */
async function loadFormatWorkspace() {
  if (!platformProfiles.length) { try { await loadPlatforms(); } catch (_) {} }
  const platformSelect = $("#format-platform-select");
  if (platformSelect) {
    const prev = platformSelect.value;
    platformSelect.replaceChildren(...platformProfiles.map(p => {
      const opt = document.createElement("option");
      opt.value = p.id; opt.textContent = p.label;
      return opt;
    }));
    if (prev && [...platformSelect.options].some(o => o.value === prev)) platformSelect.value = prev;
    if (mfPendingFormatPlatform) {
      const wanted = mfPendingFormatPlatform; mfPendingFormatPlatform = "";
      if ([...platformSelect.options].some(o => o.value === wanted)) platformSelect.value = wanted;
    }
  }
  const rulesBox = $("#platform-rules");
  if (rulesBox && platformProfiles.length) {
    rulesBox.replaceChildren(...platformProfiles.map(p => {
      const card = mfEl("div", "platform-rule");
      card.append(mfEl("b", "", p.label), mfEl("span", "", p.format || ""));
      card.append(mfEl("small", "", `结构：${p.structure || "-"}`));
      card.append(mfEl("small", "", `风格：${p.style || "-"}`));
      return card;
    }));
  }
  await mfFillFormatDrafts();
  mfUpdateFormatPackLink();
}
async function mfFillFormatDrafts() {
  const select = $("#format-draft-select");
  if (!select) return;
  let drafts = [];
  try { drafts = (await api("/api/drafts")).drafts || []; } catch (_) {}
  const preferred = mfPendingFormatDraft || select.value || (mfCurrentDraft ? String(mfCurrentDraft.id) : "");
  mfPendingFormatDraft = "";
  select.replaceChildren();
  if (!drafts.length) {
    const opt = document.createElement("option");
    opt.value = ""; opt.textContent = "暂无草稿，请先在「选题库」生成本地提纲或 AI 草稿";
    select.append(opt);
  } else {
    for (const d of drafts) {
      const opt = document.createElement("option");
      opt.value = String(d.id); opt.textContent = `#${d.id} · ${d.title || "未命名草稿"}`;
      select.append(opt);
    }
    if (preferred && [...select.options].some(o => o.value === preferred)) select.value = preferred;
  }
}
function mfUpdateChecklistLink() {
  const platform = $("#format-platform-select")?.value || "wechat";
  const link = $("#format-checklist");
  if (!link) return;
  link.href = `/api/publishing/checklist?platform=${encodeURIComponent(platform)}`;
  link.download = `mediaforge-${platform}-publishing-checklist.md`;
}
$("#format-platform-select")?.addEventListener("change", () => {
  mfUpdateChecklistLink();
  mfUpdateFormatPackLink();
  mfShowExistingVariants().catch(() => {});
});
$("#format-draft-select")?.addEventListener("change", () => { mfUpdateFormatPackLink(); mfShowExistingVariants().catch(() => {}); });
$("#format-pack-theme")?.addEventListener("change", () => mfUpdateFormatPackLink());
function mfUpdateFormatPackLink() {
  const link = $("#format-pack-download");
  if (!link) return;
  const draftId = $("#format-draft-select")?.value || "";
  const platform = $("#format-platform-select")?.value || "wechat";
  const theme = $("#format-pack-theme")?.value || "forest";
  if (!draftId) { link.href = "#"; link.removeAttribute("download"); link.setAttribute("aria-disabled", "true"); link.style.opacity = ".55"; return; }
  link.href = `/api/drafts/${draftId}/asset-pack?platform=${encodeURIComponent(platform)}&theme=${encodeURIComponent(theme)}`;
  link.download = `mediaforge-${platform}-${draftId}-pack.zip`;
  link.removeAttribute("aria-disabled");
  link.style.opacity = "";
}
$("#format-pack-download")?.addEventListener("click", (event) => {
  if (!($("#format-draft-select")?.value || "")) {
    event.preventDefault();
    mfToast("请先选择一份草稿，再下载素材包。", true);
  }
});
async function mfGenerateAllFormats(btn) {
  const out = $("#format-output"), msg = $("#format-message");
  const draftId = $("#format-draft-select")?.value;
  if (!draftId) { if (msg) msg.textContent = "请先选择一份草稿。"; mfToast("请先选择一份草稿", true); return; }
  btn.disabled = true;
  if (msg) msg.textContent = "正在为 7 个平台生成本地适配版本（免 AI）…";
  try {
    const res = await api(`/api/drafts/${draftId}/variants/bulk`, { method: "POST", body: JSON.stringify({ mode: "local" }) });
    const variants = res.variants || [];
    if (out) {
      out.classList.remove("muted");
      out.replaceChildren();
      out.append(mfEl("h4", "", `草稿 #${draftId} · 全部 7 个平台本地版本`));
      if (res.notice) out.append(mfEl("p", "hint", res.notice));
      const list = mfEl("div", "format-all-list");
      for (const variant of variants) {
        const label = platformProfiles.find(p => p.id === variant.platform)?.label || variant.platform;
        const details = document.createElement("details");
        details.className = "format-all-item";
        const summary = document.createElement("summary");
        const left = document.createElement("b"); left.textContent = label;
        const right = document.createElement("span"); right.textContent = `${(variant.body_markdown || "").length} 字 · 点击展开`;
        summary.append(left, right);
        const pre = document.createElement("pre"); pre.textContent = variant.body_markdown || "";
        const actions = mfEl("div", "format-all-actions");
        const dl = document.createElement("a");
        dl.className = "ghost-btn tiny-btn"; dl.href = `/api/draft-variants/${variant.id}/export`;
        dl.download = `mediaforge-${variant.platform}-${draftId}.md`; dl.textContent = "下载 Markdown";
        const copy = mfEl("button", "ghost-btn tiny-btn", "复制全文");
        copy.type = "button";
        copy.addEventListener("click", () => mfCopy(variant.body_markdown || "", `${label}文案已复制`));
        actions.append(dl, copy);
        details.append(summary, pre, actions);
        list.append(details);
      }
      out.append(list);
    }
    if (msg) msg.textContent = res.notice || "7 个平台版本已全部生成。";
    mfToast("7 个平台版本已全部生成");
    mfUpdateFormatPackLink();
  } catch (error) {
    const friendly = mfFriendlyError(error.message);
    if (msg) msg.textContent = friendly;
    if (out) { out.classList.remove("muted"); out.replaceChildren(mfEl("p", "message error", friendly)); }
    mfToast(friendly, true);
  } finally { btn.disabled = false; }
}
$("#format-generate-all")?.addEventListener("click", (event) => mfGenerateAllFormats(event.currentTarget));
$("#format-use-current")?.addEventListener("click", async () => {
  if (!mfCurrentDraft) { mfToast("当前没有打开的草稿，请先在「AI 创作」打开一份。", true); return; }
  await mfFillFormatDrafts();
  const select = $("#format-draft-select");
  if (select) select.value = String(mfCurrentDraft.id);
  mfToast(`已选择当前草稿 #${mfCurrentDraft.id}`);
  mfShowExistingVariants().catch(() => {});
});
async function mfShowExistingVariants() {
  const out = $("#format-output");
  const draftId = $("#format-draft-select")?.value;
  if (!out || !draftId) return;
  try {
    const data = await api(`/api/drafts/${draftId}/variants`);
    const variants = data.variants || [];
    if (!variants.length) return;
    out.classList.remove("muted");
    out.replaceChildren();
    out.append(mfEl("h4", "", `草稿 #${draftId} 已生成的平台版本`));
    const list = mfEl("div", "drawer-actions");
    for (const v of variants) {
      const label = platformProfiles.find(p => p.id === v.platform)?.label || v.platform;
      const a = document.createElement("a");
      a.className = "ghost-btn";
      a.href = `/api/draft-variants/${v.id}/export`;
      a.download = `mediaforge-${v.platform}-${draftId}.md`;
      a.textContent = `${label} · 下载`;
      list.append(a);
    }
    out.append(list);
  } catch (_) {}
}
async function mfGenerateFormatVariant(mode, btn) {
  const out = $("#format-output"), msg = $("#format-message");
  const draftId = $("#format-draft-select")?.value;
  const platform = $("#format-platform-select")?.value || "wechat";
  if (!draftId) { if (msg) msg.textContent = "请先选择一份草稿。"; return; }
  btn.disabled = true;
  if (msg) msg.textContent = mode === "local" ? "正在按平台结构规则本地适配（不需要 AI）…" : "正在按平台模板生成版本…";
  try {
    const payload = { platform };
    if (mode === "local") payload.mode = "local";
    const res = await api(`/api/drafts/${draftId}/variants`, { method: "POST", body: JSON.stringify(payload) });
    const variant = res.variant;
    const label = platformProfiles.find(p => p.id === platform)?.label || platform;
    if (out) {
      out.classList.remove("muted");
      out.replaceChildren();
      out.append(mfEl("h4", "", `${label} · ${mode === "local" ? "本地适配版本" : "平台版本"}`));
      const meta = mfEl("div", "format-meta");
      meta.append(mfEl("span", "tag", `${(variant.body_markdown || "").length} 字`));
      meta.append(mfEl("span", "tag", `生成于 ${mfDate(variant.created_at || new Date().toISOString(), true)}`));
      meta.append(mfEl("span", "tag", `草稿 #${draftId}`));
      if (mode === "local") meta.append(mfEl("span", "tag", "免 AI · 规则适配"));
      out.append(meta);
      if (res.notice) out.append(mfEl("p", "hint", res.notice));
      const pre = document.createElement("pre");
      pre.textContent = variant.body_markdown || "";
      out.append(pre);
      const actions = mfEl("div", "drawer-actions");
      const dl = document.createElement("a");
      dl.className = "primary-btn"; dl.href = `/api/draft-variants/${variant.id}/export`;
      dl.download = `mediaforge-${platform}-${draftId}.md`; dl.textContent = "下载平台版本 Markdown";
      const copy = mfEl("button", "ghost-btn", "复制全文");
      copy.type = "button";
      copy.addEventListener("click", () => mfCopy(variant.body_markdown || "", "平台版本文案已复制"));
      actions.append(dl, copy);
      if (platform === "wechat") {
        const html = document.createElement("a");
        html.className = "ghost-btn"; html.href = `/api/draft-variants/${variant.id}/export?format=html`;
        html.download = `mediaforge-wechat-${draftId}.html`; html.textContent = "下载微信 HTML";
        actions.append(html);
      }
      out.append(actions);
    }
    if (msg) msg.textContent = res.notice || "平台版本已生成。";
    mfToast(`${label} ${mode === "local" ? "本地适配版本" : "平台版本"}已生成`);
  } catch (error) {
    const friendly = mfFriendlyError(error.message);
    if (msg) msg.textContent = friendly;
    if (out) { out.classList.remove("muted"); out.replaceChildren(mfEl("p", "message error", friendly)); }
    mfToast(friendly, true);
  } finally { btn.disabled = false; }
}
$("#format-generate")?.addEventListener("click", (event) => mfGenerateFormatVariant("ai", event.currentTarget));
$("#format-generate-local")?.addEventListener("click", (event) => mfGenerateFormatVariant("local", event.currentTarget));
mfUpdateChecklistLink();

/* --------------------------------------------------------------------------
   6. 内容日历：月度网格
   -------------------------------------------------------------------------- */
const mfCalState = { cursor: new Date(), boardEntries: [], boardLoading: false };
mfCalState.cursor.setDate(1);
function mfLocalDateKey(date) {
  const pad = n => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}
async function renderCalendarBoard() {
  const grid = $("#calendar-grid"), label = $("#cal-month-label");
  if (!grid) return;
  const y = mfCalState.cursor.getFullYear(), m = mfCalState.cursor.getMonth();
  if (label) label.textContent = `${y} 年 ${m + 1} 月`;
  grid.replaceChildren();
  // 周一为一周起点的 42 格
  const first = new Date(y, m, 1);
  const offset = (first.getDay() + 6) % 7;
  const start = new Date(y, m, 1 - offset);
  const cells = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    cells.push(d);
  }
  const rangeStart = new Date(cells[0].getFullYear(), cells[0].getMonth(), cells[0].getDate() - 1);
  const rangeEnd = new Date(cells[41].getFullYear(), cells[41].getMonth(), cells[41].getDate() + 1);
  let entries = [];
  try {
    const result = await api(`/api/calendar?start_date=${mfLocalDateKey(rangeStart)}&end_date=${mfLocalDateKey(rangeEnd)}`);
    entries = result.entries || [];
  } catch (error) {
    grid.append(mfEl("span", "muted", "日历数据读取失败：" + error.message));
    return;
  }
  const byDay = new Map();
  for (const entry of entries) {
    const d = new Date(entry.scheduled_at);
    if (Number.isNaN(d.getTime())) continue;
    const key = mfLocalDateKey(d);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(entry);
  }
  const todayKey = mfLocalDateKey(new Date());
  grid.replaceChildren(...cells.map(d => {
    const key = mfLocalDateKey(d);
    const cell = mfEl("div", "cal-cell");
    const inMonth = d.getMonth() === m;
    if (!inMonth) cell.classList.add("is-outside");
    if (key === todayKey) cell.classList.add("is-today");
    cell.dataset.date = key;
    cell.title = `${key} · 点击快速排期`;
    const day = mfEl("span", "cal-day", String(d.getDate()));
    cell.append(day);
    const dayEntries = byDay.get(key) || [];
    if (dayEntries.length) {
      const dots = mfEl("div", "cal-dots");
      const seen = new Set();
      for (const entry of dayEntries.slice(0, 6)) {
        const dot = mfEl("span", "cal-dot " + (entry.platform || "none"));
        dot.title = `${entry.title || "计划"}（${entry.platform || "未指定平台"}）`;
        dots.append(dot);
        seen.add(entry.platform || "none");
      }
      cell.append(dots);
      const firstEntry = dayEntries[0];
      cell.append(mfEl("span", "cal-more", `${dayEntries.length > 1 ? dayEntries.length + " 项 · " : ""}${firstEntry.title || ""}`));
    }
    cell.addEventListener("click", () => {
      const input = $("#calendar-scheduled-at");
      if (input) input.value = `${key}T10:00`;
      const msg = $("#calendar-message");
      if (msg) msg.textContent = `已选择 ${key}，填写标题后即可加入内容日历。`;
      $("#calendar-form")?.scrollIntoView({ behavior: "smooth", block: "center" });
      $("#calendar-title")?.focus();
    });
    return cell;
  }));
}
$("#cal-prev")?.addEventListener("click", () => {
  mfCalState.cursor = new Date(mfCalState.cursor.getFullYear(), mfCalState.cursor.getMonth() - 1, 1);
  renderCalendarBoard().catch(() => {});
});
$("#cal-next")?.addEventListener("click", () => {
  mfCalState.cursor = new Date(mfCalState.cursor.getFullYear(), mfCalState.cursor.getMonth() + 1, 1);
  renderCalendarBoard().catch(() => {});
});
$("#cal-today")?.addEventListener("click", () => {
  mfCalState.cursor = new Date(); mfCalState.cursor.setDate(1);
  renderCalendarBoard().catch(() => {});
});
const mfOrigLoadCalendar = loadCalendar;
loadCalendar = async function () {
  await mfOrigLoadCalendar();
  if (mfIsViewActive("calendar")) await renderCalendarBoard();
};

/* --------------------------------------------------------------------------
   7. 设置
   -------------------------------------------------------------------------- */
let mfHealthInfo = null;
async function loadSettings() {
  const statusBox = $("#settings-status");
  const versionTag = $("#settings-version");
  if (!statusBox) return;
  let health = mfHealthInfo;
  try { health = mfHealthInfo = await api("/api/health"); } catch (_) {}
  let summary = null;
  try { summary = await api("/api/dashboard/summary"); } catch (_) {}
  let ai = null;
  try { ai = await api("/api/ai/status"); } catch (_) {}
  if (versionTag) versionTag.textContent = health ? `v${health.version}` : "未知版本";
  const rows = [
    ["服务版本", health ? `v${health.version} · ${health.stage || "ok"}` : "不可用"],
    ["AI 模型", ai ? (ai.configured ? `已配置 · ${ai.model || "未知模型"}` : "未配置（设置 MEDIAFORGE_AI_BASE_URL / MODEL / API_KEY）") : "未知"],
    ["热点来源", summary ? `${summary.sources_enabled}/${summary.sources_total} 启用` : "—"],
    ["采集内容", summary ? `${summary.items_total} 条` : "—"],
    ["导入历史文章", summary ? `${summary.articles_imported} 篇` : "—"],
    ["已保存草稿", summary ? `${summary.drafts_saved} 份` : "—"],
    ["能力清单", health && Array.isArray(health.capabilities) ? `${health.capabilities.length} 项已启用` : "—"],
  ];
  statusBox.replaceChildren(...rows.map(([k, v]) => {
    const row = mfEl("div", "kv-row");
    row.append(mfEl("span", "", k), mfEl("b", "", String(v)));
    return row;
  }));
}

/* --------------------------------------------------------------------------
   8. 全局刷新 & 初始化
   -------------------------------------------------------------------------- */
const mfOrigRefresh = refresh;
refresh = async function () {
  await mfOrigRefresh();
  if (mfIsViewActive("overview")) loadOverview().catch(() => {});
};
$("#btn-test-ai")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  btn.disabled = true;
  const message = $("#settings-ai-message");
  if (message) { message.textContent = "正在刷新连接状态…"; message.classList.remove("is-error"); }
  try {
    await mfRefreshAiConnectionStatus(true);
  } catch (error) {
    if (message) { message.textContent = error.message || "测试失败"; message.classList.add("is-error"); }
  } finally { btn.disabled = false; }
});
$("#btn-refresh-all")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  btn.disabled = true;
  try {
    await refresh();
    if (mfIsViewActive("editor")) await loadDraftLibrary();
    if (mfIsViewActive("format")) await loadFormatWorkspace();
    if (mfIsViewActive("calendar")) await renderCalendarBoard();
    if (mfIsViewActive("settings")) await loadSettings();
    if (mfIsViewActive("overview")) await loadOverview();
    mfToast("数据已刷新");
  } catch (error) { mfToast(error.message || "刷新失败", true); }
  finally { btn.disabled = false; }
});

/* --------------------------------------------------------------------------
   9. v0.5 创作者编辑部：赛道预设 / 今日工作台 / 发布助手 / 内容诊断载入
   -------------------------------------------------------------------------- */
const MF_PLATFORM_OPTIONS = [
  { id: "wechat", label: "微信公众号" },
  { id: "xiaohongshu", label: "小红书" },
  { id: "douyin", label: "抖音" },
  { id: "weibo", label: "微博" },
  { id: "baijiahao", label: "百家号" },
  { id: "zhihu", label: "知乎" },
  { id: "toutiao", label: "今日头条" },
];
const MF_GOAL_OPTIONS = [
  { id: "grow", label: "涨粉曝光" },
  { id: "authority", label: "专业信任" },
  { id: "monetize", label: "接单变现" },
  { id: "lead", label: "引流获客" },
  { id: "habit", label: "稳定更新" },
  { id: "brand", label: "个人品牌" },
  { id: "community", label: "社群运营" },
];
const MF_TRACKS = [
  { key: "ai_tools", name: "AI 工具与效率", icon: "🤖", desc: "教程、测评、工作流", category: "科技与商业", niche: "AI 工具与效率", audience: "想用 AI 提效的大学生、职场人和自由职业者", tone: "直接、实用、有判断，少讲概念多给步骤", keywords: ["AI 工具", "大模型", "Agent", "效率工作流", "提示词"], excluded: ["币圈", "纯娱乐八卦"], goals: ["grow", "authority", "monetize"], platforms: ["xiaohongshu", "wechat", "zhihu", "douyin"], primary: "xiaohongshu" },
  { key: "tech_business", name: "科技与商业", icon: "📈", desc: "公司、产品与行业趋势", category: "科技与商业", niche: "科技与商业观察", audience: "关注科技行业的从业者、投资人和创业团队", tone: "克制、有信息量，讲清来龙去脉", keywords: ["科技公司", "商业模式", "产品发布", "行业趋势"], excluded: ["未经证实的爆料"], goals: ["authority", "brand", "grow"], platforms: ["wechat", "zhihu", "toutiao", "weibo"], primary: "wechat" },
  { key: "product_ops", name: "产品与运营", icon: "🧩", desc: "产品方法、增长与用户", category: "产品与创作", niche: "产品与运营方法", audience: "产品经理、运营、独立开发者和早期创业者", tone: "结构化、案例先行、可落地", keywords: ["产品设计", "用户研究", "增长", "运营", "商业化"], excluded: ["空泛成功学"], goals: ["authority", "monetize", "lead"], platforms: ["zhihu", "wechat", "xiaohongshu"], primary: "zhihu" },
  { key: "coding", name: "开发与技术", icon: "💻", desc: "编程、开源与工程实践", category: "开发与技术", niche: "软件开发与工程实践", audience: "开发者、技术负责人和想入门编程的人", tone: "清晰、准确、代码与步骤并重", keywords: ["开源", "前端", "后端", "AI 编程", "工程实践"], excluded: ["未经验证的性能结论"], goals: ["authority", "brand", "community"], platforms: ["zhihu", "wechat", "baijiahao"], primary: "zhihu" },
  { key: "finance_career", name: "财经与职场", icon: "💼", desc: "商业财经、求职与成长", category: "财经与职场", niche: "财经与职场成长", audience: "关注个人成长、理财和职场发展的年轻上班族", tone: "理性、审慎、不制造焦虑", keywords: ["职场", "理财", "商业", "个人成长", "行业观察"], excluded: ["荐股", "稳赚承诺"], goals: ["grow", "authority", "monetize"], platforms: ["toutiao", "wechat", "xiaohongshu"], primary: "toutiao" },
  { key: "education", name: "教育学习", icon: "📚", desc: "学习方法、备考与工具", category: "教育与健康", niche: "学习方法与教育成长", audience: "学生、家长、老师和终身学习者", tone: "耐心、具体、有鼓励感", keywords: ["学习方法", "备考", "阅读", "教育", "知识管理"], excluded: ["焦虑营销"], goals: ["authority", "grow", "community"], platforms: ["xiaohongshu", "wechat", "zhihu"], primary: "xiaohongshu" },
  { key: "health", name: "健康与心理", icon: "🌿", desc: "身心健康、习惯与科普", category: "教育与健康", niche: "身心健康与生活方式", audience: "想改善作息、情绪和健康习惯的普通上班族", tone: "温和、有依据、避免绝对化", keywords: ["健康", "心理", "睡眠", "运动", "习惯"], excluded: ["替代正规医疗的建议"], goals: ["authority", "grow", "habit"], platforms: ["xiaohongshu", "wechat", "douyin"], primary: "xiaohongshu" },
  { key: "lifestyle", name: "生活方式", icon: "🍳", desc: "美食、旅行与日常灵感", category: "生活方式与亲子", niche: "生活方式与日常灵感", audience: "热爱生活、喜欢实用攻略和真实体验的年轻人", tone: "轻松、真诚、有画面感", keywords: ["生活方式", "美食", "旅行", "家居", "好物"], excluded: ["未体验的云测评"], goals: ["grow", "brand", "monetize"], platforms: ["xiaohongshu", "douyin", "weibo"], primary: "xiaohongshu" },
  { key: "parenting", name: "亲子与家庭", icon: "🧸", desc: "育儿经验、亲子关系", category: "生活方式与亲子", niche: "亲子教育与家庭生活", audience: "新手父母和关注亲子关系的家庭", tone: "共情、务实、不评判", keywords: ["亲子", "育儿", "家庭", "儿童成长", "绘本"], excluded: ["制造育儿焦虑"], goals: ["grow", "community", "brand"], platforms: ["xiaohongshu", "douyin", "wechat"], primary: "xiaohongshu" },
  { key: "film_sports", name: "影视与体育", icon: "🎬", desc: "影视评论、赛事与娱乐", category: "影视娱乐与体育", niche: "影视娱乐与体育观察", audience: "喜欢追剧、看电影和关注体育赛事的用户", tone: "有观点、讲事实、尊重作品与运动员", keywords: ["影视", "剧评", "体育", "赛事", "娱乐"], excluded: ["搬运盗版", "恶意引战"], goals: ["grow", "community", "brand"], platforms: ["weibo", "douyin", "toutiao"], primary: "weibo" },
  { key: "design_digital", name: "设计·数码·摄影", icon: "🎨", desc: "设计、数码测评与摄影", category: "设计·数码·汽车", niche: "设计与数码产品", audience: "设计师、数码爱好者和摄影创作者", tone: "审美在线、细节准确、不堆参数", keywords: ["设计", "数码", "摄影", "评测", "创意"], excluded: ["云评测"], goals: ["authority", "brand", "monetize"], platforms: ["xiaohongshu", "zhihu", "douyin"], primary: "xiaohongshu" },
  { key: "auto", name: "汽车与出行", icon: "🚗", desc: "新车、新能源与出行", category: "设计·数码·汽车", niche: "汽车与新能源出行", audience: "准备买车、关注新能源和汽车文化的用户", tone: "客观、数据准确、不做夸大对比", keywords: ["汽车", "新能源", "电动车", "试驾", "出行"], excluded: ["未试驾的臆测"], goals: ["grow", "authority", "monetize"], platforms: ["douyin", "toutiao", "wechat"], primary: "douyin" },
];
const mfProfileState = { platforms: new Set(), goals: new Set() };
function mfPlatformLabel(id) { return (MF_PLATFORM_OPTIONS.find(p => p.id === id) || {}).label || id || "未设置"; }
function mfGoalLabel(id) { return (MF_GOAL_OPTIONS.find(g => g.id === id) || {}).label || id; }
function mfTrackByKey(key) { return MF_TRACKS.find(t => t.key === key) || null; }

function mfSyncChoiceChips() {
  document.querySelectorAll("#profile-platforms .choice-chip").forEach(btn => {
    const active = mfProfileState.platforms.has(btn.dataset.value);
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", active ? "true" : "false");
  });
  document.querySelectorAll("#profile-goals .choice-chip").forEach(btn => {
    const active = mfProfileState.goals.has(btn.dataset.value);
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", active ? "true" : "false");
  });
  document.querySelectorAll("#track-grid .track-card").forEach(card => {
    card.classList.toggle("is-active", card.dataset.trackKey === ($("#profile-track-key")?.value || ""));
  });
}
function mfEnsureProfileControls() {
  const grid = $("#track-grid");
  if (grid && !grid.dataset.built) {
    grid.dataset.built = "1";
    for (const tpl of MF_TRACKS) {
      const card = mfEl("button", "track-card");
      card.type = "button";
      card.dataset.trackKey = tpl.key;
      card.append(mfEl("span", "track-icon", tpl.icon), mfEl("b", "", tpl.name), mfEl("small", "", tpl.desc));
      card.append(mfEl("em", "", `${tpl.category} · 主阵地 ${mfPlatformLabel(tpl.primary)}`));
      card.addEventListener("click", () => {
        $("#profile-track-key").value = tpl.key;
        $("#profile-niche").value = tpl.niche;
        $("#profile-audience").value = tpl.audience;
        $("#profile-tone").value = tpl.tone;
        $("#profile-keywords").value = tpl.keywords.join("，");
        $("#profile-excluded").value = tpl.excluded.join("，");
        mfProfileState.platforms = new Set(tpl.platforms);
        mfProfileState.goals = new Set(tpl.goals);
        const primary = $("#profile-primary-platform");
        if (primary) primary.value = tpl.primary;
        mfSyncChoiceChips();
        const msg = $("#profile-message");
        if (msg) { msg.textContent = `已按「${tpl.name}」预填画像，可继续修改后点「保存账号画像」。`; msg.classList.remove("is-error"); }
      });
      grid.append(card);
    }
  }
  const pBox = $("#profile-platforms");
  if (pBox && !pBox.dataset.built) {
    pBox.dataset.built = "1";
    pBox.replaceChildren(...MF_PLATFORM_OPTIONS.map(opt => {
      const chip = mfEl("button", "choice-chip", opt.label);
      chip.type = "button"; chip.dataset.value = opt.id;
      chip.addEventListener("click", () => {
        if (mfProfileState.platforms.has(opt.id)) mfProfileState.platforms.delete(opt.id);
        else mfProfileState.platforms.add(opt.id);
        mfSyncChoiceChips();
      });
      return chip;
    }));
  }
  const gBox = $("#profile-goals");
  if (gBox && !gBox.dataset.built) {
    gBox.dataset.built = "1";
    gBox.replaceChildren(...MF_GOAL_OPTIONS.map(opt => {
      const chip = mfEl("button", "choice-chip", opt.label);
      chip.type = "button"; chip.dataset.value = opt.id;
      chip.addEventListener("click", () => {
        if (mfProfileState.goals.has(opt.id)) mfProfileState.goals.delete(opt.id);
        else mfProfileState.goals.add(opt.id);
        mfSyncChoiceChips();
      });
      return chip;
    }));
  }
  const primary = $("#profile-primary-platform");
  if (primary && !primary.dataset.built) {
    primary.dataset.built = "1";
    primary.replaceChildren(mfEl("option", "", "未指定"));
    primary.firstChild.value = "";
    for (const opt of MF_PLATFORM_OPTIONS) {
      const option = document.createElement("option");
      option.value = opt.id; option.textContent = opt.label;
      primary.append(option);
    }
  }
  mfSyncChoiceChips();
}
function mfCurrentProfilePayload() {
  const split = value => String(value || "").split(/[,，、;；]/).map(x => x.trim()).filter(Boolean);
  const primary = $("#profile-primary-platform")?.value || "";
  const platforms = [...mfProfileState.platforms];
  if (primary && !platforms.includes(primary)) platforms.push(primary);
  return {
    niche: $("#profile-niche").value, audience: $("#profile-audience").value,
    tone: $("#profile-tone").value, keywords: split($("#profile-keywords").value),
    excluded_keywords: split($("#profile-excluded").value),
    track_key: $("#profile-track-key")?.value || "",
    primary_platform: primary,
    goals: [...mfProfileState.goals],
    platforms,
  };
}
const mfOrigLoadProfile = loadProfile;
loadProfile = async function () {
  const data = await api("/api/profile");
  const p = data.profile || {};
  mfEnsureProfileControls();
  $("#profile-niche").value = p.niche || "";
  $("#profile-audience").value = p.audience || "";
  $("#profile-tone").value = p.tone || "";
  $("#profile-keywords").value = (p.keywords || []).join(", ");
  $("#profile-excluded").value = (p.excluded_keywords || []).join(", ");
  const trackKey = $("#profile-track-key"); if (trackKey) trackKey.value = p.track_key || "";
  const primary = $("#profile-primary-platform"); if (primary) primary.value = p.primary_platform || "";
  mfProfileState.platforms = new Set(Array.isArray(p.platforms) ? p.platforms : []);
  mfProfileState.goals = new Set(Array.isArray(p.goals) ? p.goals : []);
  mfSyncChoiceChips();
};

function mfRenderOverviewStudio(data, aiStatus, profileData) {
  const dateEl = $("#ov-date-label");
  if (dateEl) {
    try { dateEl.textContent = new Date().toLocaleDateString("zh-CN", { month: "long", day: "numeric", weekday: "long" }); }
    catch (_) { dateEl.textContent = ""; }
  }
  const p = profileData?.profile || {};
  const chipBox = $("#ov-track-chips");
  if (chipBox) {
    chipBox.replaceChildren();
    if (String(p.niche || "").trim()) {
      const addChip = (label, value) => { const chip = mfEl("span", "hero-chip"); chip.append(mfEl("b", "", label + " "), document.createTextNode(value)); chipBox.append(chip); };
      addChip("赛道", p.niche);
      if (p.primary_platform) addChip("主阵地", mfPlatformLabel(p.primary_platform));
      if (Array.isArray(p.platforms) && p.platforms.length) addChip("同步平台", p.platforms.map(mfPlatformLabel).join(" / "));
      if (Array.isArray(p.goals) && p.goals.length) addChip("目标", p.goals.slice(0, 3).map(mfGoalLabel).join(" · "));
    } else {
      const chip = mfEl("button", "hero-chip", "＋ 先选一个赛道，30 秒建好画像");
      chip.type = "button"; chip.dataset.goto = "profile";
      chipBox.append(chip);
    }
  }
  const card = $("#ov-today-card");
  if (!card) return;
  const byStatus = data.topics_by_status || {};
  const topicTotal = Object.values(byStatus).reduce((a, b) => a + (Number(b) || 0), 0);
  const sourcesTotal = Number(data.sources_total || 0);
  const itemsTotal = Number(data.items_total || 0);
  const draftsSaved = Number(data.drafts_saved || 0);
  const hasProfile = Boolean(String(p.niche || "").trim());
  const doneCount = [hasProfile, sourcesTotal > 0, topicTotal > 0, draftsSaved > 0].filter(Boolean).length;
  const tasks = [];
  if (!hasProfile) tasks.push(["选定你的赛道", "点一个方向，画像自动填好（约 30 秒）", "profile"]);
  if (sourcesTotal === 0) tasks.push(["订阅 2–3 个热点来源", "按方向一键加入，再点「同步全部来源」", "radar"]);
  else if (itemsTotal === 0) tasks.push(["同步来源，收进今天的热点", "在热点雷达点「同步全部来源」", "radar"]);
  if (itemsTotal > 0 && topicTotal === 0) tasks.push(["把热点变成选题候选", "到选题库点「生成选题候选」", "topics"]);
  if (draftsSaved === 0) tasks.push(["保存第一篇草稿", "用「本地提纲（免 AI）」马上开始", "topics"]);
  else if (tasks.length < 2) tasks.push(["打开草稿继续打磨", `已保存 ${draftsSaved} 篇，接着写`, "editor"]);
  if (tasks.length < 3 && draftsSaved > 0) tasks.push(["给内容排个期", "在内容日历安排发布时间", "calendar"]);
  if (tasks.length < 3) tasks.push(["看看多平台排版", "一份草稿，七种平台表达", "format"]);
  while (tasks.length < 3) tasks.push(["打开 AI 写稿助手（可选）", "连接自己的模型或中转站即可使用", "settings"]);
  const head = mfEl("div", "today-card-head");
  head.append(mfEl("span", "", "今日工作台"), mfEl("b", "", `${doneCount} / 4 步已完成`));
  const label = mfEl("div", "today-section-label", "接下来做什么");
  const taskBox = mfEl("div", "today-tasks");
  tasks.slice(0, 3).forEach(([title, note, view], idx) => {
    const a = document.createElement("a");
    a.className = "today-task"; a.href = "#" + view; a.dataset.goto = view;
    const num = mfEl("span", "task-num", String(idx + 1));
    const text = mfEl("span"); text.append(mfEl("b", "", title), document.createElement("br"), mfEl("small", "", note));
    a.append(num, text, mfEl("span", "task-arrow", "→"));
    taskBox.append(a);
  });
  const tip = mfEl("div", "today-tip");
  if (aiStatus?.configured) {
    tip.append(mfEl("b", "", "AI 已就绪："), document.createTextNode(`${safeText(aiStatus.model || "你的模型")} 可以帮你起稿、润色和适配平台。`));
  } else {
    tip.append(mfEl("b", "", "不连 AI 也能用："), document.createTextNode("本地提纲、本地平台适配、排版与发布检查都不需要模型；想用 AI 时再到设置里连接自己的 API 或中转站。"));
  }
  card.replaceChildren(head, label, taskBox, tip);
}

/* 内容诊断：从草稿载入 */
async function mfPopulateReviewDrafts() {
  const select = $("#review-draft-select");
  if (!select) return;
  const prev = select.value;
  let drafts = [];
  try { drafts = (await api("/api/drafts")).drafts || []; } catch (_) {}
  select.replaceChildren(mfEl("option", "", drafts.length ? "手动粘贴内容" : "暂无草稿，先到选题库生成"));
  select.firstChild.value = "";
  for (const d of drafts) {
    const option = document.createElement("option");
    option.value = String(d.id); option.textContent = `#${d.id} · ${d.title || "未命名草稿"}`;
    select.append(option);
  }
  if (prev && [...select.options].some(o => o.value === prev)) select.value = prev;
}
$("#review-draft-select")?.addEventListener("change", async (event) => {
  const id = event.currentTarget.value;
  if (!id) return;
  try {
    const data = await api("/api/drafts/" + id);
    const draft = data.draft || {};
    $("#review-title").value = draft.title || "";
    $("#review-body").value = draft.body_markdown || "";
    const urls = [...new Set(String(draft.body_markdown || "").match(/https?:\/\/[^\s)>\]]+/g) || [])].slice(0, 12);
    const sources = $("#review-sources"); if (sources) sources.value = urls.join("\n");
  } catch (error) { mfToast(mfFriendlyError(error.message), true); }
});

/* 发布助手：复制 / 导出 / 打开创作中心 / 人工标记已发布 */
const MF_PUBLISH_CENTERS = {
  wechat: "https://mp.weixin.qq.com/", xiaohongshu: "https://creator.xiaohongshu.com/",
  douyin: "https://creator.douyin.com/", weibo: "https://weibo.com/",
  baijiahao: "https://baijiahao.baidu.com/", zhihu: "https://zhuanlan.zhihu.com/write",
  toutiao: "https://mp.toutiao.com/",
};
const mfPublishState = { drafts: [], draft: null, variant: null, title: "", body: "", platform: "" };
function mfPublishMessage(text, isError = false) {
  const el = $("#publish-message");
  if (!el) return;
  el.textContent = text || "";
  el.classList.toggle("is-error", Boolean(isError));
}
function mfEnsurePublishPlatforms() {
  const select = $("#publish-platform-select");
  if (!select || select.dataset.built) return;
  select.dataset.built = "1";
  select.replaceChildren(...MF_PLATFORM_OPTIONS.map(p => { const o = document.createElement("option"); o.value = p.id; o.textContent = p.label; return o; }));
}
function mfStripLeadingTitle(body, title) {
  const lines = String(body || "").split(/\r?\n/);
  if (lines.length && lines[0].trim().replace(/^#\s+/, "") === String(title || "").trim()) return lines.slice(1).join("\n").replace(/^\s*\n/, "");
  return String(body || "");
}
async function mfLoadPublishDrafts() {
  mfEnsurePublishPlatforms();
  const select = $("#publish-draft-select");
  if (!select) return;
  const preferred = mfPendingPublishDraft || select.value || (mfCurrentDraft ? String(mfCurrentDraft.id) : "");
  const pendingPlatform = mfPendingPublishPlatform;
  mfPendingPublishDraft = ""; mfPendingPublishPlatform = "";
  const platformSelect = $("#publish-platform-select");
  if (pendingPlatform && platformSelect && [...platformSelect.options].some(o => o.value === pendingPlatform)) platformSelect.value = pendingPlatform;
  let drafts = [];
  try { drafts = (await api("/api/drafts")).drafts || []; } catch (error) { mfPublishMessage(mfFriendlyError(error.message), true); }
  mfPublishState.drafts = drafts;
  select.replaceChildren();
  if (!drafts.length) {
    const option = mfEl("option", "", "暂无草稿，请先到选题库生成提纲或草稿");
    option.value = ""; select.append(option);
  } else {
    for (const d of drafts) {
      const option = document.createElement("option");
      option.value = String(d.id); option.textContent = `#${d.id} · ${d.title || "未命名草稿"}`;
      select.append(option);
    }
    if (preferred && [...select.options].some(o => o.value === preferred)) select.value = preferred;
  }
  await mfRefreshPublishPreview();
}
async function mfRefreshPublishPreview() {
  const draftId = $("#publish-draft-select")?.value || "";
  const platform = $("#publish-platform-select")?.value || "wechat";
  const meta = $("#publish-preview-meta"), bodyEl = $("#publish-preview-body");
  mfPublishState.draft = null; mfPublishState.variant = null; mfPublishState.title = ""; mfPublishState.body = ""; mfPublishState.platform = platform;
  if (!meta || !bodyEl) return;
  if (!draftId) {
    meta.textContent = "还没有草稿。可以先到「选题库」用本地提纲（免 AI）生成一份。";
    bodyEl.textContent = "这里会显示即将复制到平台的标题与正文。";
    return;
  }
  meta.textContent = "正在整理发布预览…";
  try {
    const [draftRes, variantRes] = await Promise.all([
      api("/api/drafts/" + draftId),
      api(`/api/drafts/${draftId}/variants`).catch(() => ({ variants: [] })),
    ]);
    const draft = draftRes.draft || {};
    const variants = (variantRes.variants || []).filter(v => v.platform === platform);
    const variant = variants.sort((a, b) => Number(b.id) - Number(a.id))[0] || null;
    const body = variant ? mfStripLeadingTitle(variant.body_markdown || "", draft.title) : String(draft.body_markdown || "");
    mfPublishState.draft = draft; mfPublishState.variant = variant; mfPublishState.title = draft.title || "未命名草稿";
    mfPublishState.body = body.trim();
    meta.replaceChildren();
    meta.append(mfEl("b", "", mfPublishState.title), mfEl("span", "tag", mfPlatformLabel(platform)), mfEl("span", "tag", variant ? (String(variant.model || "").startsWith("local") ? "本地适配版本" : "AI 平台版本") : "使用草稿原文"));
    if (variant) meta.append(mfEl("small", "", `版本 #${variant.id} · ${mfDate(variant.created_at, true)}`));
    bodyEl.textContent = mfPublishState.body || "（正文为空）";
    mfPublishMessage(variant ? `已载入 ${mfPlatformLabel(platform)} ${String(variant.model || "").startsWith("local") ? "本地适配" : "AI"} 版本，确认后复制或导出。` : "还没有该平台的适配版本，当前展示草稿原文；可先到「多平台排版」生成平台版本。");
  } catch (error) {
    meta.textContent = "预览加载失败：" + mfFriendlyError(error.message);
    bodyEl.textContent = "";
  }
}
async function mfInitPublishAssistant() {
  if (!platformProfiles.length) { try { await loadPlatforms(); } catch (_) {} }
  mfEnsurePublishPlatforms();
  await mfLoadPublishDrafts();
}
async function mfDownloadUrl(url, filename) {
  const a = document.createElement("a");
  a.href = url; a.download = filename || "";
  document.body.append(a); a.click(); a.remove();
}
$("#publish-draft-select")?.addEventListener("change", () => { mfRefreshPublishPreview().catch(() => {}); });
$("#publish-platform-select")?.addEventListener("change", () => {
  mfRefreshPublishPreview().catch(() => {});
  const box = $("#publish-checklist-box"); if (box) box.hidden = true;
});
$("#publish-preview")?.addEventListener("click", () => mfRefreshPublishPreview().catch(() => {}));
$("#publish-copy-title")?.addEventListener("click", () => {
  if (!mfPublishState.title) { mfPublishMessage("请先选择一份草稿。", true); return; }
  mfCopy(mfPublishState.title, "标题已复制，去平台粘贴吧");
});
$("#publish-copy-body")?.addEventListener("click", () => {
  if (!mfPublishState.body) { mfPublishMessage("当前没有可复制的正文。", true); return; }
  mfCopy(mfPublishState.body, "正文已复制（不含标题）");
});
$("#publish-download-md")?.addEventListener("click", () => {
  const draft = mfPublishState.draft;
  if (!draft) { mfPublishMessage("请先选择一份草稿。", true); return; }
  const url = mfPublishState.variant ? `/api/draft-variants/${mfPublishState.variant.id}/export` : `/api/drafts/${draft.id}/export`;
  mfDownloadUrl(url, `mediaforge-${mfPublishState.platform}-${draft.id}.md`);
  mfPublishMessage("已开始下载 Markdown，可直接编辑或转换为 Word / PDF。");
});
$("#publish-download-html")?.addEventListener("click", () => {
  const draft = mfPublishState.draft;
  if (!draft) { mfPublishMessage("请先选择一份草稿。", true); return; }
  const useVariant = mfPublishState.variant && mfPublishState.platform === "wechat";
  const url = useVariant ? `/api/draft-variants/${mfPublishState.variant.id}/export?format=html` : `/api/drafts/${draft.id}/export?format=html`;
  mfDownloadUrl(url, `mediaforge-${mfPublishState.platform}-${draft.id}.html`);
  mfPublishMessage("已开始下载 HTML（适合公众号图文排版或浏览器打开后另存 PDF）。");
});
$("#publish-open-platform")?.addEventListener("click", () => {
  const platform = mfPublishState.platform || $("#publish-platform-select")?.value || "wechat";
  const url = MF_PUBLISH_CENTERS[platform];
  if (!url) { mfPublishMessage("暂未收录该平台的创作中心地址，请手动打开平台官网。", true); return; }
  const a = document.createElement("a");
  a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
  document.body.append(a); a.click(); a.remove();
  mfPublishMessage(`已在新标签页打开${mfPlatformLabel(platform)}创作中心；发布前请再次核对内容与平台规则。`);
});
$("#publish-load-checklist")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  const platform = $("#publish-platform-select")?.value || "wechat";
  const box = $("#publish-checklist-box");
  if (!box) return;
  btn.disabled = true;
  try {
    const data = await api(`/api/publishing/checklist?platform=${encodeURIComponent(platform)}&format=json`);
    const title = mfEl("h4", "", data.title || `${mfPlatformLabel(platform)}发布前检查清单`);
    const list = document.createElement("ol");
    for (const step of data.steps || []) list.append(mfEl("li", "", String(step)));
    const notice = mfEl("p", "notice", data.notice || "");
    const dl = mfEl("a", "ghost-btn", "下载 Markdown 版检查清单");
    dl.href = `/api/publishing/checklist?platform=${encodeURIComponent(platform)}`;
    dl.download = `mediaforge-${platform}-publishing-checklist.md`;
    box.replaceChildren(title, list, notice, dl);
    box.hidden = false;
    mfPublishMessage("检查清单已载入，发布前请逐项确认。");
  } catch (error) { mfPublishMessage(mfFriendlyError(error.message), true); }
  finally { btn.disabled = false; }
});
$("#publish-mark-done")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  const draft = mfPublishState.draft, platform = mfPublishState.platform || "wechat";
  if (!draft) { mfPublishMessage("请先选择一份草稿。", true); return; }
  if (!window.confirm(`确认已将《${mfPublishState.title}》人工发布到${mfPlatformLabel(platform)}？\n\n这只会在本地内容日历里记录「已发布（人工记录）」，不会替你操作平台，也不代表平台已审核通过。`)) return;
  btn.disabled = true;
  try {
    await api("/api/calendar", { method: "POST", body: JSON.stringify({
      title: mfPublishState.title, scheduled_at: new Date().toISOString(), platform, status: "published",
      topic_id: draft.topic_id || null, draft_id: draft.id,
      notes: `发布助手人工记录为已发布；请补填作品链接与后台数据。${mfPublishState.variant ? `使用平台版本 #${mfPublishState.variant.id}` : "使用草稿原文"}`,
    }) });
    mfPublishMessage("已记录到内容日历（已发布 · 人工记录）。记得保存作品链接并到复盘区导入后台数据。");
    mfToast("已记录为已发布（人工记录）");
    loadCalendar().catch(() => {}); loadOverview().catch(() => {});
  } catch (error) { mfPublishMessage(mfFriendlyError(error.message), true); }
  finally { btn.disabled = false; }
});

/* --------------------------------------------------------------------------
   10. v0.5 AI 模型连接设置（本机保存 / 环境变量优先 / 测试连接）
   -------------------------------------------------------------------------- */
let mfAiSettingsState = { settings: null, presets: [] };
function mfAiSourceLabel(source) {
  return { environment: "环境变量", local_settings: "本机设置文件", none: "未配置" }[source] || "未配置";
}
function mfSetAiSettingsMessage(text, isError = false) {
  const el = $("#ai-settings-message");
  if (!el) return;
  el.textContent = text || "";
  el.classList.toggle("is-error", Boolean(isError));
}
function mfApplyAiPreset(preset, button) {
  if (!preset || mfAiSettingsState.settings?.env_locked) return;
  const base = $("#ai-base-url"), model = $("#ai-model");
  if (base) base.value = preset.base_url || "";
  if (model) model.value = preset.model || "";
  document.querySelectorAll("#ai-provider-presets .provider-preset").forEach(btn => btn.classList.toggle("is-active", btn === button));
  const key = $("#ai-api-key");
  if (key) {
    key.value = "";
    key.placeholder = preset.id === "custom" ? "填写你的中转站 / 兼容接口 API Key" : `填写 ${preset.name} 的 API Key`;
    if (!preset.base_url) base?.focus(); else key?.focus();
  }
  mfSetAiSettingsMessage(preset.id === "custom" ? "已选择「自定义 / 中转站」：请填写接口地址、模型和 API Key，然后点「保存配置」。" : `已填入「${preset.name}」的地址与模型；填入 API Key 后保存，或先点「测试连接」。`);
}
function mfRenderAiSettingsForm(settings) {
  mfAiSettingsState.settings = settings;
  const s = settings || {};
  const presetsBox = $("#ai-provider-presets");
  if (presetsBox) {
    mfAiSettingsState.presets = s.presets || [];
    presetsBox.replaceChildren(...mfAiSettingsState.presets.map(preset => {
      const btn = mfEl("button", "provider-preset", preset.name);
      btn.type = "button"; btn.dataset.presetId = preset.id;
      btn.title = `${preset.note || ""}${preset.base_url ? "\n" + preset.base_url : ""}`;
      if ((s.base_url && preset.base_url && s.base_url === preset.base_url) || (s.model && preset.model === s.model)) btn.classList.add("is-active");
      btn.disabled = Boolean(s.env_locked);
      btn.addEventListener("click", () => mfApplyAiPreset(preset, btn));
      return btn;
    }));
  }
  const locked = Boolean(s.env_locked);
  const base = $("#ai-base-url"), model = $("#ai-model"), key = $("#ai-api-key"), allow = $("#ai-allow-local");
  if (base) { base.value = s.base_url || ""; base.disabled = locked; }
  if (model) { model.value = s.model || ""; model.disabled = locked; }
  if (allow) { allow.checked = Boolean(s.allow_local_http); allow.disabled = locked; }
  if (key) {
    key.value = "";
    key.disabled = locked;
    key.placeholder = locked ? "由环境变量 MEDIAFORGE_AI_API_KEY 提供（此处不回显）" : (s.api_key_configured ? "已保存 Key · 留空表示保持不变" : "sk-...（可留空，部分本机接口不需要 Key）");
  }
  const save = $("#ai-settings-save"), clear = $("#btn-ai-clear");
  if (save) save.disabled = locked;
  if (clear) { clear.disabled = locked || !s.api_key_configured && !s.configured; }
  const badge = $("#ai-settings-badge");
  if (badge) {
    if (s.configured) badge.textContent = `已连接 · ${safeText(s.model || "模型")}（${mfAiSourceLabel(s.source)}）`;
    else if (locked) badge.textContent = "环境变量不完整";
    else badge.textContent = "未连接（可选 · 本地写作可用）";
  }
  if (locked) mfSetAiSettingsMessage("当前由环境变量提供配置，页面只展示状态，不能覆盖或清除。");
}
async function mfRefreshAiConnectionStatus(showMessage = true) {
  try {
    const data = await loadAIStatus();
    await loadSettings();
    if (!showMessage) return data;
    const message = $("#settings-ai-message");
    if (message) {
      if (data?.configured) {
        message.textContent = `已连接 · ${safeText(data.model || "模型")}（${mfAiSourceLabel(data.source)}）`;
        message.classList.remove("is-error");
      } else {
        message.textContent = "未连接 AI 模型：可以用本地提纲与本地适配；要启用 AI，请在上方填写并保存配置。";
        message.classList.add("is-error");
      }
    }
    return data;
  } catch (error) {
    const message = $("#settings-ai-message");
    if (message) { message.textContent = mfFriendlyError(error.message); message.classList.add("is-error"); }
    return null;
  }
}
loadSettings = async function () {
  const statusBox = $("#settings-status");
  const versionTag = $("#settings-version");
  if (!statusBox) return;
  let health = mfHealthInfo;
  try { health = mfHealthInfo = await api("/api/health"); } catch (_) {}
  let summary = null;
  try { summary = await api("/api/dashboard/summary"); } catch (_) {}
  let ai = null;
  try { ai = await api("/api/ai/status"); } catch (_) {}
  let settingsPayload = null;
  try { settingsPayload = (await api("/api/ai/settings")).settings; } catch (_) {}
  if (!settingsPayload && ai) settingsPayload = ai;
  if (settingsPayload) mfRenderAiSettingsForm(settingsPayload);
  if (versionTag) versionTag.textContent = health ? `v${health.version}` : "未知版本";
  const aiText = settingsPayload
    ? (settingsPayload.configured ? `已连接 · ${settingsPayload.model || "未知模型"}（${mfAiSourceLabel(settingsPayload.source)}）` : "未连接（仍可用本地提纲与本地平台适配）")
    : "未知";
  const rows = [
    ["服务版本", health ? `v${health.version} · ${health.stage || "ok"}` : "不可用"],
    ["AI 模型", aiText],
    ["凭证存储", settingsPayload ? (settingsPayload.env_locked ? "环境变量（页面只读）" : settingsPayload.api_key_configured ? "本机 ai_settings.json（0600，不回显）" : "尚未设置") : "—"],
    ["热点来源", summary ? `${summary.sources_enabled}/${summary.sources_total} 启用` : "—"],
    ["采集内容", summary ? `${summary.items_total} 条` : "—"],
    ["导入历史文章", summary ? `${summary.articles_imported} 篇` : "—"],
    ["已保存草稿", summary ? `${summary.drafts_saved} 份` : "—"],
    ["能力清单", health && Array.isArray(health.capabilities) ? `${health.capabilities.length} 项已启用` : "—"],
  ];
  statusBox.replaceChildren(...rows.map(([k, v]) => {
    const row = mfEl("div", "kv-row");
    row.append(mfEl("span", "", k), mfEl("b", "", String(v)));
    return row;
  }));
};
$("#ai-settings-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const s = mfAiSettingsState.settings || {};
  if (s.env_locked) { mfSetAiSettingsMessage("当前由环境变量提供配置；如需在页面修改，请先移除 MEDIAFORGE_AI_* 环境变量并重启服务。", true); return; }
  const save = $("#ai-settings-save");
  const payload = {
    base_url: $("#ai-base-url").value.trim(),
    model: $("#ai-model").value.trim(),
    allow_local_http: Boolean($("#ai-allow-local").checked),
  };
  const keyValue = $("#ai-api-key").value.trim();
  if (keyValue) payload.api_key = keyValue;
  if (save) save.disabled = true;
  mfSetAiSettingsMessage("正在保存配置到本机…");
  try {
    const result = await api("/api/ai/settings", { method: "PUT", body: JSON.stringify(payload) });
    mfRenderAiSettingsForm(result.settings);
    mfSetAiSettingsMessage(result.notice || "AI 配置已保存到本机。");
    mfToast("AI 配置已保存");
    await Promise.all([loadAIStatus().catch(() => {}), loadSettings().catch(() => {})]);
  } catch (error) { mfSetAiSettingsMessage(mfFriendlyError(error.message), true); }
  finally { if (save && !(mfAiSettingsState.settings || {}).env_locked) save.disabled = false; }
});
$("#btn-ai-settings-test")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  const s = mfAiSettingsState.settings || {};
  const payload = {};
  if (!s.env_locked) {
    payload.base_url = $("#ai-base-url").value.trim();
    payload.model = $("#ai-model").value.trim();
    payload.allow_local_http = Boolean($("#ai-allow-local").checked);
    const keyValue = $("#ai-api-key").value.trim();
    if (keyValue) payload.api_key = keyValue;
    if (!payload.base_url || !payload.model) { mfSetAiSettingsMessage("请先填写接口地址（Base URL）和模型名称，再测试连接。", true); return; }
  }
  btn.disabled = true;
  mfSetAiSettingsMessage("正在向模型发送一条最小测试消息…");
  try {
    const result = await api("/api/ai/settings/test", { method: "POST", body: JSON.stringify(payload) });
    mfSetAiSettingsMessage(`连接成功：模型 ${result.model} 返回「${result.reply || "OK"}」，延迟 ${result.latency_ms} ms（${result.provider_host || "接口"}）。${s.env_locked ? "" : " 记得点「保存配置」让设置生效。"}`);
    mfToast("AI 连接测试成功");
  } catch (error) { mfSetAiSettingsMessage(mfFriendlyError(error.message), true); }
  finally { btn.disabled = false; }
});
$("#btn-ai-clear")?.addEventListener("click", async (event) => {
  const btn = event.currentTarget;
  if (mfAiSettingsState.settings?.env_locked) { mfSetAiSettingsMessage("当前由环境变量提供配置，不能在页面清除。", true); return; }
  if (!window.confirm("清除本机保存的 AI 接口地址、模型和 API Key？\n\n清除后仍可使用本地提纲、本地平台适配和其他本地功能。")) return;
  btn.disabled = true;
  try {
    const result = await api("/api/ai/settings", { method: "DELETE" });
    mfRenderAiSettingsForm(result.settings);
    mfSetAiSettingsMessage(result.notice || "已清除本机保存的 AI 配置。");
    mfToast("已清除本机 AI 配置");
    await Promise.all([loadAIStatus().catch(() => {}), loadSettings().catch(() => {})]);
  } catch (error) { mfSetAiSettingsMessage(mfFriendlyError(error.message), true); }
  finally { btn.disabled = false; }
});


/* ==========================================================================
   v0.6 · 快速创作 ContentKit
   ========================================================================== */
let mfQuickState = null;
let mfQuickTopics = [];
let mfQuickVisualSeq = 0;
let mfQuickBusy = false;

function mfQuickSetMessage(text, isError = false) {
  const el = $("#quick-message");
  if (!el) return;
  el.textContent = text || "";
  el.classList.toggle("is-error", !!isError);
}

async function loadQuickCreate() {
  const select = $("#quick-topic-pick");
  if (select) {
    try {
      const data = await api("/api/topics");
      mfQuickTopics = data.topics || [];
      const current = select.value;
      select.replaceChildren(new Option("— 不用已有选题，按上面的想法新建 —", ""));
      for (const topic of mfQuickTopics.slice(0, 80)) {
        const label = String(topic.title || "未命名选题").slice(0, 46);
        select.append(new Option(label, String(topic.id)));
      }
      if (current && mfQuickTopics.some(t => String(t.id) === current)) select.value = current;
    } catch (_) { /* 选题加载失败不阻塞快速创作 */ }
  }
  const statusEl = $("#quick-ai-status");
  const aiRadio = $("#quick-mode-ai");
  const aiChoice = $("#quick-ai-choice");
  try {
    const status = await api("/api/ai/status");
    if (status.configured) {
      if (statusEl) statusEl.textContent = `已连接 · ${status.model || "模型"}`;
      if (aiRadio) aiRadio.disabled = false;
      aiChoice?.classList.remove("is-disabled");
    } else {
      if (statusEl) statusEl.textContent = "未配置 · 请先用本地模式";
      if (aiRadio) { aiRadio.disabled = true; if (aiRadio.checked) { const local = document.querySelector('input[name="quick-mode"][value="local"]'); if (local) local.checked = true; } }
      aiChoice?.classList.add("is-disabled");
    }
  } catch (_) {
    if (statusEl) statusEl.textContent = "状态未知 · 请先用本地模式";
    if (aiRadio) aiRadio.disabled = true;
    aiChoice?.classList.add("is-disabled");
  }
}

function mfQuickApplySample(text) {
  const parts = String(text || "").split("|");
  let current = "";
  const parsed = { idea: "", notes: [], goal: "", platform: "" };
  for (const part of parts) {
    if (/^idea:/.test(part)) { current = "idea"; parsed.idea = part.slice(5); }
    else if (/^notes:/.test(part)) { current = "notes"; parsed.notes.push(part.slice(6)); }
    else if (/^goal:/.test(part)) { current = "goal"; parsed.goal = part.slice(5); }
    else if (/^platform:/.test(part)) { current = "platform"; parsed.platform = part.slice(9); }
    else if (current === "notes") parsed.notes.push(part);
  }
  const ideaInput = $("#quick-idea"), notesInput = $("#quick-notes"), topicSelect = $("#quick-topic-pick");
  if (ideaInput) ideaInput.value = parsed.idea;
  if (notesInput) notesInput.value = parsed.notes.join("\n");
  if (topicSelect) topicSelect.value = "";
  if (parsed.platform) { const p = $("#quick-platform"); if (p) p.value = parsed.platform; }
  if (parsed.goal) {
    const g = document.querySelector(`input[name="quick-goal"][value="${parsed.goal}"]`);
    if (g) g.checked = true;
  }
  mfQuickSetMessage("示例已填入。可以直接点「生成整套内容包」，也可以改成你自己的内容。");
  $("#quick-create-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function mfQuickRenderResult(result) {
  mfQuickState = result;
  const kit = result.kit || {};
  const draft = result.draft || {};
  const box = $("#quick-result");
  if (!box) return;
  box.hidden = false;
  const titleEl = $("#quick-result-title");
  if (titleEl) titleEl.textContent = kit.draft_title || draft.title || "你的内容包";
  const meta = $("#quick-result-meta");
  if (meta) {
    meta.replaceChildren();
    const tags = [
      kit.platform_label || kit.platform || "",
      kit.goal_label || "",
      kit.used_ai ? "AI 深度成稿" : "本地内容包（未调用 AI）",
      `草稿 #${draft.id || "—"}`,
    ].filter(Boolean);
    for (const text of tags) { const span = document.createElement("span"); span.textContent = text; meta.append(span); }
  }
  const titlesEl = $("#quick-titles");
  if (titlesEl) {
    titlesEl.replaceChildren();
    (kit.titles || []).forEach((titleText, idx) => {
      const row = document.createElement("div");
      row.className = "quick-title-row" + (idx === 0 ? " is-top" : "");
      const b = document.createElement("b"); b.textContent = titleText;
      const btn = document.createElement("button");
      btn.type = "button"; btn.className = "ghost-btn tiny-btn"; btn.textContent = idx === 0 ? "推荐 · 复制" : "复制";
      btn.addEventListener("click", () => mfCopy(titleText, "标题已复制"));
      row.append(b, btn);
      titlesEl.append(row);
    });
  }
  $("#quick-cover-title").textContent = kit.cover_title || draft.title || "";
  const hooks = $("#quick-hooks");
  if (hooks) {
    hooks.replaceChildren();
    for (const hook of (kit.hooks || [])) { const li = document.createElement("li"); li.textContent = hook; hooks.append(li); }
  }
  const summaryEl = $("#quick-summary");
  if (summaryEl) summaryEl.textContent = kit.summary || "";
  const points = $("#quick-card-points");
  if (points) {
    points.replaceChildren();
    for (const point of (kit.card_points || [])) { const li = document.createElement("li"); li.textContent = point; points.append(li); }
  }
  const tagsEl = $("#quick-hashtags");
  if (tagsEl) {
    tagsEl.replaceChildren();
    for (const tag of (kit.hashtags || [])) { const span = document.createElement("span"); span.textContent = tag; tagsEl.append(span); }
  }
  $("#quick-first-comment").textContent = kit.first_comment || "";
  const tipsEl = $("#quick-publish-tips");
  if (tipsEl) {
    tipsEl.replaceChildren();
    for (const tip of (kit.publish_tips || [])) { const li = document.createElement("li"); li.textContent = tip; tipsEl.append(li); }
  }
  const preview = $("#quick-draft-preview");
  if (preview) preview.textContent = kit.draft_markdown || draft.body_markdown || "";
  const draftMeta = $("#quick-draft-meta");
  if (draftMeta) draftMeta.textContent = `${String(kit.draft_markdown || "").length} 字 · 草稿 #${draft.id || "—"}`;
  const theme = $("#quick-theme")?.value || "forest";
  mfQuickUpdatePackLink(theme);
  mfQuickLoadVisuals(theme).catch(() => {});
}

function mfQuickUpdatePackLink(theme) {
  const link = $("#quick-pack-download");
  const state = mfQuickState;
  if (!link || !state || !state.draft) return;
  const platform = state.kit?.platform || "xiaohongshu";
  link.href = `/api/drafts/${state.draft.id}/asset-pack?platform=${encodeURIComponent(platform)}&theme=${encodeURIComponent(theme || "forest")}`;
  link.download = `mediaforge-${platform}-${state.draft.id}-pack.zip`;
  link.classList.toggle("is-disabled", false);
}

async function mfQuickLoadVisuals(theme) {
  const state = mfQuickState;
  const grid = $("#quick-visuals");
  if (!state || !state.draft || !grid) return;
  const seq = ++mfQuickVisualSeq;
  grid.innerHTML = '<span class="muted">正在本地生成封面和图卡…</span>';
  const platform = state.kit?.platform || "xiaohongshu";
  try {
    const data = await api(`/api/drafts/${state.draft.id}/visuals?platform=${encodeURIComponent(platform)}&theme=${encodeURIComponent(theme || "forest")}`);
    if (seq !== mfQuickVisualSeq) return;
    const visuals = data.visuals || {};
    const makeFigure = (label, svg, wide) => {
      const fig = document.createElement("figure");
      fig.className = "quick-visual-card" + (wide ? " is-wide" : "");
      const holder = document.createElement("div");
      holder.innerHTML = svg || "";
      const caption = document.createElement("figcaption");
      const left = document.createElement("span"); left.textContent = label;
      const right = document.createElement("span"); right.textContent = "SVG 矢量";
      caption.append(left, right);
      fig.append(holder, caption);
      return fig;
    };
    const parts = [];
    if (visuals.cover) {
      const coverWrap = document.createElement("div");
      coverWrap.className = "quick-visual-cover" + (visuals.cover.width > visuals.cover.height * 1.4 ? " is-wide" : "");
      coverWrap.append(makeFigure(`封面 · ${visuals.cover.width}×${visuals.cover.height}`, visuals.cover.svg, true));
      parts.push(coverWrap);
    }
    if ((visuals.cards || []).length) {
      const cardGrid = document.createElement("div");
      cardGrid.className = "quick-visual-card-grid";
      for (const card of visuals.cards) {
        cardGrid.append(makeFigure(`图卡 ${String(card.index).padStart(2, "0")} / ${String(card.total).padStart(2, "0")}`, card.svg, false));
      }
      parts.push(cardGrid);
    }
    grid.replaceChildren(...parts);
  } catch (error) {
    if (seq !== mfQuickVisualSeq) return;
    grid.innerHTML = `<span class="muted">视觉图卡生成失败：${safeText(mfFriendlyError(error.message))}</span>`;
  }
}

function mfBindQuickCreate() {
  const form = $("#quick-create-form");
  if (!form) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (mfQuickBusy) return;
    const idea = $("#quick-idea").value.trim();
    const topicId = $("#quick-topic-pick")?.value || "";
    if (!idea && !topicId) {
      mfQuickSetMessage("请先写一句你的内容想法，或从选题库里选一个已有选题。", true);
      $("#quick-idea")?.focus();
      return;
    }
    const mode = document.querySelector('input[name="quick-mode"]:checked')?.value || "local";
    const goal = document.querySelector('input[name="quick-goal"]:checked')?.value || "tutorial";
    const payload = {
      idea,
      notes: $("#quick-notes").value,
      platform: $("#quick-platform").value,
      goal,
      tone: $("#quick-tone").value.trim(),
      mode,
      topic_id: topicId ? Number(topicId) : null,
    };
    const btn = $("#quick-generate");
    mfQuickBusy = true;
    if (btn) { btn.disabled = true; btn.textContent = mode === "ai" ? "AI 正在写稿，请稍等…" : "正在整理内容包…"; }
    mfQuickSetMessage(mode === "ai" ? "正在调用你配置的模型写稿和适配平台，可能需要几十秒……" : "正在本地整理标题、初稿、图卡要点和平台版本……");
    try {
      const result = await api("/api/quick-create", { method: "POST", body: JSON.stringify(payload) });
      mfQuickRenderResult(result);
      mfQuickSetMessage(result.notice || "内容包已生成，已保存为草稿。");
      mfToast("整套内容包已生成");
      $("#quick-result")?.scrollIntoView({ behavior: "smooth", block: "start" });
      loadTopics().catch(() => {});
      loadDraftLibrary().catch(() => {});
      loadOverview().catch(() => {});
    } catch (error) {
      const friendly = mfFriendlyError(error.message);
      mfQuickSetMessage(friendly, true);
      mfToast(friendly, true);
    } finally {
      mfQuickBusy = false;
      if (btn) { btn.disabled = false; btn.textContent = "生成整套内容包"; }
    }
  });
  document.querySelectorAll("[data-quick-sample]").forEach(btn => {
    btn.addEventListener("click", () => mfQuickApplySample(btn.dataset.quickSample));
  });
  $("#quick-topic-pick")?.addEventListener("change", async (event) => {
    const id = event.currentTarget.value;
    if (!id) return;
    try {
      const data = await api(`/api/topics/${id}`);
      const topic = data.topic || {};
      const ideaInput = $("#quick-idea"), notesInput = $("#quick-notes");
      if (ideaInput && !ideaInput.value.trim()) ideaInput.value = topic.title || "";
      if (notesInput && !notesInput.value.trim()) {
        const lines = (topic.evidence || []).map(item => String(item.summary || "").trim()).filter(Boolean).slice(0, 4);
        notesInput.value = lines.join("\n");
      }
      mfQuickSetMessage("已带入选题标题和证据摘要，你可以继续补充自己的想法和素材。");
    } catch (error) { mfQuickSetMessage(mfFriendlyError(error.message), true); }
  });
  $("#quick-theme")?.addEventListener("change", (event) => {
    const theme = event.currentTarget.value || "forest";
    mfQuickUpdatePackLink(theme);
    mfQuickLoadVisuals(theme).catch(() => {});
  });
  $("#quick-open-editor")?.addEventListener("click", async () => {
    const state = mfQuickState;
    if (!state || !state.draft) return;
    if (!platformProfiles.length) { try { await loadPlatforms(); } catch (_) {} }
    renderDraft(state.draft, state.notice || "这是快速创作生成的草稿，可继续编辑、保存并生成平台版本。");
    mfActivateView("editor");
    loadDraftLibrary().catch(() => {});
    mfToast("已载入写稿台，可以继续修改");
  });
  $("#quick-goto-format")?.addEventListener("click", () => {
    const state = mfQuickState;
    if (!state || !state.draft) return;
    mfCurrentDraft = state.draft;
    mfPendingFormatDraft = String(state.draft.id);
    mfPendingFormatPlatform = state.kit?.platform || "xiaohongshu";
  });
  $("#quick-goto-publish")?.addEventListener("click", () => {
    const state = mfQuickState;
    if (!state || !state.draft) return;
    mfCurrentDraft = state.draft;
    mfPendingPublishDraft = String(state.draft.id);
    mfPendingPublishPlatform = state.kit?.platform || "xiaohongshu";
  });
  $("#quick-schedule")?.addEventListener("click", () => {
    const state = mfQuickState;
    if (!state || !state.draft) return;
    const draft = state.draft, kit = state.kit || {};
    const titleEl = $("#calendar-title"), topicEl = $("#calendar-topic-id"), draftEl = $("#calendar-draft-id");
    const platformEl = $("#calendar-platform"), notesEl = $("#calendar-notes"), whenEl = $("#calendar-scheduled-at");
    if (titleEl) titleEl.value = kit.draft_title || draft.title || "";
    if (topicEl) topicEl.value = draft.topic_id || "";
    if (draftEl) draftEl.value = draft.id || "";
    if (platformEl) platformEl.value = kit.platform || "";
    if (notesEl) notesEl.value = `来自快速创作草稿 #${draft.id}${kit.summary ? "：" + String(kit.summary).slice(0, 120) : ""}`;
    if (whenEl && !whenEl.value) {
      const d = new Date(); d.setDate(d.getDate() + 1); d.setHours(20, 0, 0, 0);
      const pad = n => String(n).padStart(2, "0");
      whenEl.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    }
    mfActivateView("calendar");
    setTimeout(() => whenEl?.focus(), 180);
    mfToast("已带入日历表单，确认时间后点「加入内容日历」");
  });
  $("#quick-copy-draft")?.addEventListener("click", () => mfCopy(mfQuickState?.kit?.draft_markdown || "", "正文已复制"));
  $("#quick-copy-cover")?.addEventListener("click", () => mfCopy(mfQuickState?.kit?.cover_title || "", "封面标题已复制"));
  $("#quick-copy-summary")?.addEventListener("click", () => mfCopy(mfQuickState?.kit?.summary || "", "摘要已复制"));
  $("#quick-copy-comment")?.addEventListener("click", () => mfCopy(mfQuickState?.kit?.first_comment || "", "首评已复制"));
}

mfBindQuickCreate();

(function mfInit() {
  // 健康状态文案（去掉重复圆点，由 CSS 渲染状态点）
  api("/api/health").then(data => {
    const el = $("#health");
    const stageLabel = data.stage === "hosted" ? "云端服务正常" : "本地服务正常";
    if (el) { el.textContent = data.ok ? `${stageLabel} · v${data.version}` : "服务异常"; el.classList.toggle("is-bad", !data.ok); }
    mfHealthInfo = data;
  }).catch(() => {});
  const initial = String(location.hash || "").replace(/^#/, "").split("?")[0];
  mfActivateView(MF_VIEW_META[initial] ? initial : "overview", { silent: false });
  // 旧页面里部分内层面板（#profile/#topics/#format/#publish 等）与视图 hash 同名，浏览器会在 load 后按锚点滚动；
  // 首次加载时延迟把页面拉回顶部，避免直接刷新 /#publish 时停在页面中间。
  const mfResetInitialScroll = () => { try { window.scrollTo(0, 0); } catch (_) {} };
  if (document.readyState === "complete") setTimeout(mfResetInitialScroll, 0);
  else window.addEventListener("load", () => setTimeout(mfResetInitialScroll, 0), { once: true });
  mfUpdateChecklistLink();
})();

})();
