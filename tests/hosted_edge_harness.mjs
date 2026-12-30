// Node-based contract harness for the hosted Supabase Edge Function
// `supabase/functions/mediaforge-api/index.ts`.
//
// It emulates the small slice of PostgREST, ai-auth and the free AI gateway that
// the Edge Function talks to, then drives the real request handler end to end.
// Requires Node.js >= 22.6 (native TypeScript type stripping).
//
// Usage: node tests/hosted_edge_harness.mjs

import assert from "node:assert/strict";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const EDGE_ENTRY = path.resolve(HERE, "..", "supabase", "functions", "mediaforge-api", "index.ts");

const SUPABASE_URL = "http://supabase.test";
const SERVICE_KEY = "service-role-test-key";
const SITE_KEY = "site-account-key";
const ACCOUNT_ID = 42;

// ---------------------------------------------------------------- in-memory PostgREST
const tables = {};
let idSeq = 0;
const nextId = (prefix) => `${prefix}-${++idSeq}`;

const FILTER_SKIP = new Set(["select", "order", "limit", "offset", "on_conflict"]);

function matchFilter(row, filter) {
  if (filter.or) {
    const inner = filter.or.replace(/^\(/, "").replace(/\)$/, "");
    return inner.split(",").some((clause) => {
      const m = clause.match(/^([^.]+)\.ilike\.\*(.*)\*$/);
      if (!m) return false;
      return String(row[m[1]] ?? "").toLowerCase().includes(m[2].toLowerCase());
    });
  }
  if (filter.op === "eq") return String(row[filter.key] ?? "") === filter.value;
  if (filter.op === "in") {
    const list = filter.value.replace(/^\(/, "").replace(/\)$/, "").split(",").map((x) => x.trim());
    return list.includes(String(row[filter.key] ?? ""));
  }
  return true;
}

function parseFilters(params) {
  const filters = [];
  for (const [key, value] of params.entries()) {
    if (FILTER_SKIP.has(key)) continue;
    if (key === "or") { filters.push({ or: value }); continue; }
    const m = value.match(/^(eq|in)\.(.*)$/s);
    if (m) filters.push({ key, op: m[1], value: m[2] });
  }
  return filters;
}

function applyQuery(tableName, params) {
  let rows = [...(tables[tableName] || [])];
  const filters = parseFilters(params);
  rows = rows.filter((row) => filters.every((f) => matchFilter(row, f)));
  const order = params.get("order");
  if (order) {
    const specs = order.split(",").map((part) => {
      const [col, ...dirs] = part.trim().split(".");
      return { col, desc: dirs.includes("desc"), nullsLast: dirs.includes("nullslast") };
    });
    rows.sort((a, b) => {
      for (const spec of specs) {
        const av = a[spec.col], bv = b[spec.col];
        if (av === null || av === undefined) {
          if (bv === null || bv === undefined) continue;
          return spec.nullsLast ? 1 : -1;
        }
        if (bv === null || bv === undefined) return spec.nullsLast ? -1 : 1;
        if (typeof av === "number" && typeof bv === "number") {
          if (av !== bv) return spec.desc ? bv - av : av - bv;
          continue;
        }
        const cmp = String(av).localeCompare(String(bv));
        if (cmp !== 0) return spec.desc ? -cmp : cmp;
      }
      return 0;
    });
  }
  const offset = Number(params.get("offset") || 0);
  if (offset) rows = rows.slice(offset);
  const limit = params.get("limit");
  if (limit !== null) rows = rows.slice(0, Number(limit));
  return rows;
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
}

async function handleRest(method, tableName, params, body, headers) {
  if (!(tableName in tables)) tables[tableName] = [];
  const store = tables[tableName];
  if (method === "GET") return jsonResponse(applyQuery(tableName, params));
  if (method === "POST") {
    const rows = Array.isArray(body) ? body : [body];
    const prefer = String(headers.get("prefer") || "");
    const ignoreDuplicates = prefer.includes("resolution=ignore-duplicates");
    const conflictCols = (params.get("on_conflict") || "id").split(",").map((x) => x.trim());
    const inserted = [];
    for (const raw of rows) {
      const row = { ...raw };
      if (row.id === undefined || row.id === null) row.id = nextId(tableName);
      if (ignoreDuplicates) {
        const exists = store.some((existing) => conflictCols.every((col) => String(existing[col] ?? "") === String(row[col] ?? "")));
        if (exists) continue;
      }
      store.push(row);
      inserted.push(row);
    }
    return jsonResponse(inserted, 201);
  }
  if (method === "PATCH") {
    const filters = parseFilters(params);
    const matched = [];
    for (const row of store) {
      if (filters.every((f) => matchFilter(row, f))) { Object.assign(row, body); matched.push(row); }
    }
    return jsonResponse(matched, 200);
  }
  if (method === "DELETE") {
    const filters = parseFilters(params);
    const removed = [];
    for (let i = store.length - 1; i >= 0; i -= 1) {
      if (filters.every((f) => matchFilter(store[i], f))) removed.push(store.splice(i, 1)[0]);
    }
    return jsonResponse(removed, 200);
  }
  return jsonResponse({ message: "unsupported" }, 405);
}

function fakeAiReply(prompt) {
  if (prompt.includes("候选标题")) {
    return JSON.stringify(["标题一：深度拆解", "标题二：三个关键变化", "标题三：普通人的机会", "标题四：别只看热闹", "标题五：一文看懂"]);
  }
  if (prompt.includes("开头段落")) {
    return JSON.stringify(["开头一：反常识切入。", "开头二：数据切入。", "开头三：痛点切入。"]);
  }
  return "改写后的正文第一段。\n\n## 小标题\n\n带链接的段落 [来源](https://example.com/a)。\n\n- 要点一\n- 要点二";
}

// ---------------------------------------------------------------- global fetch mock
const realFetch = globalThis.fetch;
globalThis.fetch = async (input, init = {}) => {
  const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
  const method = (init.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
  const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
  const bodyText = init.body ? String(init.body) : "";
  if (url.startsWith(SUPABASE_URL + "/rest/v1/rpc/get_mediaforge_token_encryption_key")) {
    return jsonResponse(Buffer.from("0123456789abcdef0123456789abcdef").toString("base64url"), 200);
  }
  if (url.startsWith(SUPABASE_URL + "/rest/v1/")) {
    const parsed = new URL(url);
    const tableName = parsed.pathname.replace("/rest/v1/", "").replace(/^\/+|\/+$/g, "");
    if (tableName.startsWith("rpc/")) return jsonResponse(null, 404);
    let body = null;
    if (bodyText) { try { body = JSON.parse(bodyText); } catch { body = null; } }
    return handleRest(method, tableName, parsed.searchParams, body, headers);
  }
  if (url.startsWith(SUPABASE_URL + "/functions/v1/ai-auth/ai/auth/me")) {
    const authorization = headers.get("authorization") || "";
    if (authorization === "Bearer " + SITE_KEY) return jsonResponse({ id: ACCOUNT_ID }, 200);
    return jsonResponse({ error: "unauthorized" }, 401);
  }
  if (url.includes("kilo.ai") || url.includes("text.pollinations.ai") || url.includes("ai-gateway")) {
    const payload = bodyText ? JSON.parse(bodyText) : {};
    const messages = Array.isArray(payload.messages) ? payload.messages : [];
    const promptText = messages.map((message) => String(message.content || "")).join("\n");
    const content = fakeAiReply(promptText);
    return jsonResponse({ choices: [{ message: { role: "assistant", content } }] }, 200);
  }
  throw new Error("unexpected fetch: " + method + " " + url);
};

// ---------------------------------------------------------------- Deno stub + import
let edgeHandler = null;
globalThis.Deno = {
  env: { get: (key) => ({ SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY: SERVICE_KEY }[key] ?? "") },
  serve: (handler) => { edgeHandler = handler; return { finished: Promise.resolve() }; },
};
await import(pathToFileURL(EDGE_ENTRY).href);
assert.equal(typeof edgeHandler, "function", "Edge handler was not registered via Deno.serve");

// ---------------------------------------------------------------- seed data
const now = new Date();
const iso = (offsetMs = 0) => new Date(now.getTime() + offsetMs).toISOString();
const dayKey = (offsetDays = 0) => new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + offsetDays)).toISOString().slice(0, 10);

const seed = (table, rows) => { tables[table] = rows.map((row) => ({ account_id: ACCOUNT_ID, ...row })); };
seed("mf_sources", [
  { id: "src-a", name: "源码之外", url: "https://example.com/a.xml", kind: "rss", enabled: true, created_at: iso(-86400000 * 3), last_fetched_at: iso(-3600000) },
  { id: "src-b", name: "产品周刊", url: "https://example.com/b.xml", kind: "rss", enabled: false, created_at: iso(-86400000 * 2), last_fetched_at: iso(-7200000) },
]);
seed("mf_content_items", [
  { id: "item-1", primary_source_id: "src-a", title: "AI 工具深度评测：本周三款新品", url: "https://example.com/1", summary: "效率提升实测与价格对比", author: "甲", published_at: iso(-3600000), fetched_at: iso(-1800000) },
  { id: "item-2", primary_source_id: "src-a", title: "效率工作流的五个习惯", url: "https://example.com/2", summary: "如何用 AI 省时间", author: "乙", published_at: iso(-86400000 - 3600000), fetched_at: iso(-86400000) },
  { id: "item-3", primary_source_id: "src-b", title: "新品发布会汇总", url: "https://example.com/3", summary: "产品与行业动态", author: "丙", published_at: null, fetched_at: iso(-86400000 * 3) },
  { id: "item-4", primary_source_id: "src-a", title: "明星八卦与隐私传闻", url: "https://example.com/4", summary: "八卦消息", author: "丁", published_at: iso(-600000), fetched_at: iso(-300000) },
]);
seed("mf_content_item_sources", [
  { id: "cis-1", content_item_id: "item-1", source_id: "src-a", title: "AI 工具深度评测：本周三款新品", url: "https://example.com/1", summary: "效率提升实测与价格对比", author: "甲", published_at: iso(-3600000), fetched_at: iso(-1800000) },
  { id: "cis-2", content_item_id: "item-1", source_id: "src-b", title: "AI 工具深度评测：本周三款新品", url: "https://example.com/1", summary: "转载", author: "甲", published_at: iso(-3600000), fetched_at: iso(-1800000) },
  { id: "cis-3", content_item_id: "item-2", source_id: "src-a", title: "效率工作流的五个习惯", url: "https://example.com/2", summary: "如何用 AI 省时间", author: "乙", published_at: iso(-86400000 - 3600000), fetched_at: iso(-86400000) },
  { id: "cis-4", content_item_id: "item-3", source_id: "src-b", title: "新品发布会汇总", url: "https://example.com/3", summary: "产品与行业动态", author: "丙", published_at: null, fetched_at: iso(-86400000 * 3) },
  { id: "cis-5", content_item_id: "item-4", source_id: "src-a", title: "明星八卦与隐私传闻", url: "https://example.com/4", summary: "八卦消息", author: "丁", published_at: iso(-600000), fetched_at: iso(-300000) },
]);
seed("mf_creator_profiles", [
  { account_id: ACCOUNT_ID, niche: "AI 工具,效率", audience: "职场人", tone: "务实", keywords: ["AI", "效率"], excluded_keywords: ["八卦"], updated_at: iso(-86400000) },
]);
seed("mf_topic_candidates", [
  { id: "topic-1", content_item_id: "item-1", title: "AI 工具深度评测：本周三款新品", suggested_angle: "面向职场人，从 AI 工具视角解读", score: 82, score_breakdown: { relevance: 90, freshness: 30, source_evidence: 10, source_count: 1, evidence_count: 1 }, rationale: "测试数据", status: "suggested", created_at: iso(-1800000) },
]);
seed("mf_topic_evidence", [
  { id: "ev-1", topic_candidate_id: "topic-1", content_item_id: "item-1" },
]);
seed("mf_drafts", [
  { id: "draft-1", topic_id: "topic-1", title: "AI 工具怎么选", body_markdown: "# AI 工具怎么选\n\n第一段内容，含 **重点** 与 [链接](https://example.com/x)。\n\n<script>alert(1)</script>\n\n[危险](javascript:alert(1))\n\n## 小标题\n\n- 要点一\n- 要点二\n\n> 引用一句\n\n```js\nconst a = 1;\n```\n", model: "test-model", status: "draft", created_at: iso(-3600000), updated_at: iso(-3600000) },
]);
seed("mf_draft_variants", [
  { id: "var-1", draft_id: "draft-1", platform: "wechat", body_markdown: "# 微信版本\n\n正文内容。", model: "test-model", created_at: iso(-1800000) },
  { id: "var-2", draft_id: "draft-1", platform: "xiaohongshu", body_markdown: "小红书版本", model: "test-model", created_at: iso(-1800000) },
]);
seed("mf_creator_articles", [{ id: "art-1", title: "我的旧文章", content_text: "内容", imported_at: iso(-86400000) }]);
seed("mf_draft_revisions", []);
seed("mf_creator_analytics", []);
seed("mf_research_analyses", [{ id: "ana-1", topic_id: "topic-1", model: "m", result: {} }]);
seed("mf_calendar_entries", [
  { id: "cal-1", title: "即将发布 1", platform: "wechat", scheduled_at: iso(3600000), timezone: "Asia/Shanghai", status: "planned", notes: "" },
  { id: "cal-2", title: "三天后发布", platform: "zhihu", scheduled_at: iso(86400000 * 3), timezone: "Asia/Shanghai", status: "ready", notes: "" },
  { id: "cal-3", title: "已完成", platform: "weibo", scheduled_at: iso(-86400000), timezone: "Asia/Shanghai", status: "published", notes: "" },
  { id: "cal-4", title: "很久以后", platform: "weibo", scheduled_at: iso(86400000 * 30), timezone: "Asia/Shanghai", status: "planned", notes: "" },
]);

// ---------------------------------------------------------------- request helper
let passed = 0;
async function call(method, pathWithQuery, { token = SITE_KEY, body = null } = {}) {
  const headers = { origin: "https://site.test" };
  if (token) headers.authorization = "Bearer " + token;
  if (body !== null) headers["content-type"] = "application/json";
  const target = new URL("https://edge.test/");
  const [pathname, query = ""] = pathWithQuery.split("?");
  target.searchParams.set("route", pathname);
  for (const [key, value] of new URLSearchParams(query)) target.searchParams.set(key, value);
  const request = new Request(target.toString(), {
    method,
    headers,
    body: body === null ? undefined : JSON.stringify(body),
  });
  return edgeHandler(request);
}
async function readJson(response) { return await response.json(); }
function check(name, condition, detail = "") {
  if (!condition) { console.error("FAIL", name, detail); process.exitCode = 1; throw new Error("assertion failed: " + name + " " + detail); }
  passed += 1;
  console.log("ok -", name);
}

// ---------------------------------------------------------------- tests
// health + auth gate
{
  const res = await call("GET", "/api/health", { token: null });
  const data = await readJson(res);
  check("health ok", res.status === 200 && data.ok === true && data.version === "0.5.1" && Array.isArray(data.capabilities) && data.capabilities.includes("overview_dashboard"), JSON.stringify(data));
  const unauth = await call("GET", "/api/overview", { token: null });
  check("unauthenticated rejected", unauth.status === 401);
  const overview = await call("GET", "/api/overview");
  const ov = await readJson(overview);
  check("overview status", overview.status === 200);
  check("overview counts", ov.sources_total === 2 && ov.sources_enabled === 1 && ov.items_total === 4 && ov.drafts_saved === 1 && ov.variants_total === 2 && ov.research_analyses_total === 1 && ov.articles_imported === 1, JSON.stringify(ov));
  check("overview trend", Array.isArray(ov.trend) && ov.trend.length === 14 && ov.trend[ov.trend.length - 1].date === dayKey(0) && ov.trend[ov.trend.length - 1].count >= 1, JSON.stringify(ov.trend));
  check("overview recent_items enriched", ov.recent_items.length === 4 && ov.recent_items[0].source_name && ov.recent_items[0].source_count >= 1, JSON.stringify(ov.recent_items[0]));
  const item1 = ov.recent_items.find((x) => x.id === "item-1");
  check("overview item multi-source", item1 && item1.source_count === 2 && item1.source_ids.length === 2 && item1.source_name === "源码之外", JSON.stringify(item1));
  check("overview recent_topics enriched", ov.recent_topics.length === 1 && ov.recent_topics[0].evidence_count === 1 && ov.recent_topics[0].score === 82, JSON.stringify(ov.recent_topics[0]));
  check("overview upcoming", ov.upcoming_calendar.length === 3 && ov.upcoming_calendar[0].id === "cal-1" && ov.upcoming_calendar[2].id === "cal-4" && ov.calendar_pending === 3, JSON.stringify(ov.upcoming_calendar));
  check("overview top_sources", ov.top_sources.length === 2 && ov.top_sources[0].item_count === 3, JSON.stringify(ov.top_sources));
  check("overview topic statuses", ov.topics_by_status.suggested === 1);
}

// templates
{
  const res = await call("GET", "/api/sources/templates");
  const data = await readJson(res);
  check("templates count", res.status === 200 && data.count === 51 && data.categories.length === 9, JSON.stringify({ c: data.count, g: (data.categories || []).length }));
  const urls = data.categories.flatMap((group) => group.items.map((item) => item.url));
  check("templates unique urls", new Set(urls).size === 51);
  check("templates include sspai", urls.includes("https://sspai.com/feed"));
  check("templates include education & health", (data.categories || []).some(c => c.name === "教育与健康" && c.items.length >= 5));
}

// items: pagination / filter / search
{
  const page = await readJson(await call("GET", "/api/items?limit=2&offset=1"));
  check("items page", page.items.length === 2 && page.count === 4 && page.limit === 2 && page.offset === 1, JSON.stringify(page));
  const bySource = await readJson(await call("GET", "/api/items?source_id=src-b"));
  check("items source filter", bySource.count === 1 && bySource.items[0].id === "item-3" && bySource.items[0].source_name === "产品周刊", JSON.stringify(bySource));
  const search = await readJson(await call("GET", "/api/items?q=" + encodeURIComponent("效率")));
  check("items search", search.count === 2 && search.items.some((x) => x.id === "item-2"), JSON.stringify(search.items.map((x) => x.id)));
  const bad = await call("GET", "/api/items?source_id=" + encodeURIComponent("x&drop=1"));
  check("items rejects weird source id", bad.status === 400);
}

// topics listing + detail
{
  const list = await readJson(await call("GET", "/api/topics"));
  check("topics enriched", list.topics.length === 1 && list.topics[0].evidence_count === 1 && list.topics[0].source_url === "https://example.com/1" && list.topics[0].evidence_source_count === 2, JSON.stringify(list.topics[0]));
  const detail = await readJson(await call("GET", "/api/topics/topic-1"));
  check("topic detail", detail.topic && detail.topic.id === "topic-1" && detail.topic.evidence.length === 2 && detail.topic.evidence.every((e) => e.source_name && e.url), JSON.stringify(detail.topic && detail.topic.evidence));
  const missing = await call("GET", "/api/topics/no-such");
  check("topic detail 404", missing.status === 404);
}

// item -> topic
{
  const res = await call("POST", "/api/items/item-2/topic");
  const data = await readJson(res);
  check("item to topic created", res.status === 201 && data.topic && data.topic.content_item_id === "item-2" && data.topic.evidence_count === 1 && data.topic.score > 0 && data.topic.score_breakdown && Array.isArray(data.topic.score_breakdown.matched_keywords), JSON.stringify(data));
  check("item to topic evidence linked", data.topic.evidence.length >= 1 && data.topic.evidence[0].id === "item-2");
  const again = await call("POST", "/api/items/item-2/topic");
  const againData = await readJson(again);
  check("item to topic idempotent", again.status === 200 && againData.topic.id === data.topic.id, JSON.stringify(againData));
  const excluded = await call("POST", "/api/items/item-4/topic");
  const excludedData = await readJson(excluded);
  check("item excluded keyword", excluded.status === 400 && String(excludedData.error).includes("排除关键词"), JSON.stringify(excludedData));
  const missing = await call("POST", "/api/items/no-item/topic");
  check("item to topic 404", missing.status === 404);
  const listAfter = await readJson(await call("GET", "/api/topics"));
  check("topics listing includes new topic", listAfter.topics.length === 2 && listAfter.topics.some((t) => t.content_item_id === "item-2"));
}

// compose
{
  const titles = await readJson(await call("POST", "/api/drafts/draft-1/compose", { body: { action: "titles", count: 3 } }));
  check("compose titles", titles.action === "titles" && titles.titles.length === 3 && titles.titles[0].includes("标题一"), JSON.stringify(titles));
  const polish = await readJson(await call("POST", "/api/drafts/draft-1/compose", { body: { action: "polish" } }));
  check("compose polish", polish.action === "polish" && polish.result.includes("改写后的正文"), JSON.stringify(polish));
  const hook = await readJson(await call("POST", "/api/drafts/draft-1/compose", { body: { action: "hook" } }));
  check("compose hook", hook.result.includes("开头"), JSON.stringify(hook));
  const bad = await call("POST", "/api/drafts/draft-1/compose", { body: { action: "dance" } });
  check("compose invalid action 400", bad.status === 400);
  const missing = await call("POST", "/api/drafts/none/compose", { body: { action: "polish" } });
  check("compose 404", missing.status === 404);
  const draftAfter = await readJson(await call("GET", "/api/drafts/draft-1"));
  check("compose never overwrites draft", draftAfter.draft.body_markdown.includes("第一段内容"), JSON.stringify(draftAfter.draft.body_markdown));
}

// calendar upcoming
{
  const data = await readJson(await call("GET", "/api/calendar/upcoming?days=7"));
  check("calendar upcoming", data.count === 2 && data.days === 7 && data.entries[0].id === "cal-1" && data.entries[1].id === "cal-2", JSON.stringify(data));
  const bad = await call("GET", "/api/calendar/upcoming?days=abc");
  check("calendar upcoming invalid days 400", bad.status === 400);
  const created = await call("POST", "/api/calendar", { body: { title: "新排期", scheduled_at: "not-a-date", platform: "wechat" } });
  check("calendar invalid date 400", created.status === 400);
  const ok = await call("POST", "/api/calendar", { body: { title: "新排期", scheduled_at: "2026-12-30T10:00:00+08:00", platform: "wechat", status: "planned" } });
  check("calendar create ok", ok.status === 201);
}

// exports and checklists
{
  const draftHtml = await call("GET", "/api/drafts/draft-1/export?format=html");
  const html = await draftHtml.text();
  check("draft html export", draftHtml.status === 200 && String(draftHtml.headers.get("content-type")).includes("text/html") && html.includes("<article") && html.includes("<strong>重点</strong>") && html.includes('href="https://example.com/x"') && html.includes("<h2") && html.includes("<li") && html.includes("<blockquote") && html.includes("<pre") && !html.includes("<script") && html.includes("&lt;script&gt;alert(1)&lt;/script&gt;") && !html.includes('href="javascript'), html.slice(0, 400));
  const draftMd = await call("GET", "/api/drafts/draft-1/export");
  const md = await draftMd.text();
  check("draft markdown export", draftMd.status === 200 && md.startsWith("# AI 工具怎么选") && String(draftMd.headers.get("content-disposition")).includes(".md"));
  const varHtml = await call("GET", "/api/draft-variants/var-1/export?format=html");
  const vhtml = await varHtml.text();
  check("wechat variant html export", varHtml.status === 200 && vhtml.includes("微信版本") && vhtml.includes("<article"));
  const varBad = await call("GET", "/api/draft-variants/var-2/export?format=html");
  check("non-wechat variant html rejected", varBad.status === 400);
  const varMd = await call("GET", "/api/draft-variants/var-2/export");
  check("variant markdown export", varMd.status === 200 && (await varMd.text()) === "小红书版本");
  const checklist = await call("GET", "/api/publishing/checklist?platform=wechat");
  const checklistText = await checklist.text();
  check("checklist markdown", checklist.status === 200 && String(checklist.headers.get("content-type")).includes("text/markdown") && checklistText.includes("# 微信公众号发布前检查清单") && checklistText.includes("- [ ] "), checklistText.slice(0, 120));
  const badPlatform = await call("GET", "/api/publishing/checklist?platform=nope");
  check("checklist unknown platform 400", badPlatform.status === 400);
  const missingPlatform = await call("GET", "/api/publishing/checklist");
  check("checklist missing platform 400", missingPlatform.status === 400);
}

// ai status + backup
{
  const ai = await readJson(await call("GET", "/api/ai/status"));
  check("ai status model", ai.configured === true && typeof ai.model === "string" && ai.model.length > 0, JSON.stringify(ai));
  const backupRes = await call("GET", "/api/backup");
  const backup = await readJson(backupRes);
  check("backup payload", backupRes.status === 200 && backup.app === "MediaForge" && backup.format_version === 1 && backup.data.sources.length === 2 && backup.counts.content_items === 4 && backup.data.drafts.length === 1 && !("provider_credentials" in backup.data) && !("connected_accounts" in backup.data), JSON.stringify(backup.counts));
  check("backup attachment header", String(backupRes.headers.get("content-disposition")).includes("mediaforge-backup-"));
}

console.log(`\nAll ${passed} hosted Edge contract checks passed.`);
if (process.exitCode) process.exit(process.exitCode);