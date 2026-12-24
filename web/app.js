const $ = (selector) => document.querySelector(selector);
const message = (text, isError = false) => {
  const el = $("#source-message");
  if (el) { el.textContent = text; el.className = isError ? "message error" : "message"; }
};
async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}
function safeText(value) { return String(value ?? ""); }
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
      const button = document.createElement("button"); button.type = "button"; button.textContent = "同步";
      button.addEventListener("click", async () => {
        button.disabled = true;
        try { const result = await api(`/api/sources/${source.id}/sync`, { method: "POST" }); message(result.status === "not_modified" ? "来源没有更新。" : `同步完成，新增 ${result.inserted} 条内容。`); await refresh(); }
        catch (error) { message(error.message, true); }
        finally { button.disabled = false; }
      });
      row.append(info, button); return row;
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
async function refresh() { await Promise.all([loadSources(), loadItems()]); }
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
api("/api/health").then(data => {
  const el = $("#health");
  if (el) el.textContent = data.ok ? "● 本地服务正常 · v" + data.version : "服务异常";
  refresh().catch(error => message(error.message, true));
}).catch(() => { const el = $("#health"); if (el) el.textContent = "服务状态未知"; });
