import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { apply, createTools, MediaForgeClient, PLATFORMS } from "../dsh-plugin/index.js";

test("apply registers six MediaForge tools and a cleanup effect", () => {
  const tools = new Map();
  const disposers = [];
  const ctx = {
    logger: { info() {}, warn() {}, error() {} },
    tools: { register(tool) { tools.set(tool.name, tool); return () => tools.delete(tool.name); } },
    effect(fn) { disposers.push(fn()); },
  };
  const previousDisable = process.env.MEDIAFORGE_DISABLE_AUTOSTART;
  process.env.MEDIAFORGE_DISABLE_AUTOSTART = "1";
  apply(ctx);
  if (previousDisable === undefined) delete process.env.MEDIAFORGE_DISABLE_AUTOSTART;
  else process.env.MEDIAFORGE_DISABLE_AUTOSTART = previousDisable;
  assert.deepEqual([...tools.keys()].sort(), [
    "mediaforge_checklist",
    "mediaforge_diagnose",
    "mediaforge_list_drafts",
    "mediaforge_platforms",
    "mediaforge_quick_create",
    "mediaforge_status",
  ]);
  for (const tool of tools.values()) {
    assert.equal(tool.parameters.type, "object");
    assert.equal(tool.output.schema.type, "string");
    assert.equal(tool.output.render({}, "ok")[0].text, "ok");
    assert.equal(typeof tool.execute, "function");
  }
  assert.equal(disposers.length, 1);
  assert.equal(typeof disposers[0], "function");
  disposers[0]();
});

test("plugin tools auto-start bundled Python service and complete real quick-create flow", async () => {
  const dir = mkdtempSync(join(tmpdir(), "mf-dsh-test-"));
  const port = 18765;
  const client = new MediaForgeClient({
    env: { ...process.env, MEDIAFORGE_DISABLE_AUTOSTART: "" },
    baseUrl: `http://127.0.0.1:${port}`,
    port,
    dbPath: join(dir, "mediaforge.sqlite3"),
  });
  const tools = Object.fromEntries(createTools(client).map((tool) => [tool.name, tool]));
  try {
    const status = await tools.mediaforge_status.execute({}, {});
    assert.match(status, /MediaForge 状态/);
    assert.match(status, /已连接/);
    assert.match(status, /由 DSH 插件自动启动/);
    assert.match(status, /mediaforge_quick_create/);
    assert.equal(client.autoStarted, true);

    const created = await tools.mediaforge_quick_create.execute({
      idea: "孩子背单词总记不住怎么办",
      notes: "每天背 20 个\n第二天只剩 3 个\n问题不在记忆力，而是没有复习节奏",
      platform: "xiaohongshu",
      goal: "tutorial",
      tone: "温和但直接",
      mode: "local",
    }, {});
    assert.match(created, /MediaForge 内容包已生成/);
    assert.match(created, /草稿 ID：\d+/);
    assert.match(created, /小红书/);
    assert.match(created, /本地规则/);
    assert.match(created, /标题备选/);
    assert.match(created, /图片素材包（ZIP/);

    const drafts = await tools.mediaforge_list_drafts.execute({ limit: 5 }, {});
    assert.match(drafts, /孩子背单词总记不住怎么办/);

    const diagnosed = await tools.mediaforge_diagnose.execute({
      title: "3 个方法",
      body: "第一段很短。第二段也很短。",
      platform: "xiaohongshu",
    }, {});
    assert.match(diagnosed, /内容发布前体检 · 小红书/);
    assert.match(diagnosed, /发现的问题/);
    assert.match(diagnosed, /检查边界/);

    const checklist = await tools.mediaforge_checklist.execute({ platform: "xiaohongshu" }, {});
    assert.match(checklist, /小红书发布前检查清单/);
    assert.match(checklist, /- \[ \]/);

    const platforms = await tools.mediaforge_platforms.execute({}, {});
    for (const id of PLATFORMS) assert.match(platforms, new RegExp(id));
    assert.match(platforms, /小红书/);

    await assert.rejects(
      () => tools.mediaforge_quick_create.execute({ idea: "   " }, {}),
      /idea 不能为空/,
    );
    await assert.rejects(
      () => tools.mediaforge_checklist.execute({ platform: "unknown" }, {}),
      /不支持的平台/,
    );
  } finally {
    client.disconnect();
    await new Promise((resolve) => setTimeout(resolve, 300));
    rmSync(dir, { recursive: true, force: true });
  }
});

test("tools return actionable guidance instead of crashing when service is offline and autostart is disabled", async () => {
  const client = new MediaForgeClient({
    env: { ...process.env, MEDIAFORGE_DISABLE_AUTOSTART: "1" },
    baseUrl: "http://127.0.0.1:18766",
    port: 18766,
    dbPath: join(tmpdir(), "mf-dsh-unused.sqlite3"),
    disableAutostart: "1",
  });
  const tools = Object.fromEntries(createTools(client).map((tool) => [tool.name, tool]));
  const status = await tools.mediaforge_status.execute({}, {});
  assert.match(status, /MediaForge 暂时不可用/);
  await assert.rejects(
    () => tools.mediaforge_quick_create.execute({ idea: "离线测试" }, {}),
    /MEDIAFORGE_DISABLE_AUTOSTART|快速创作失败/,
  );
  await assert.rejects(
    () => tools.mediaforge_platforms.execute({}, {}),
    /获取平台列表失败/,
  );
});

test("invalid MEDIAFORGE_API_URL does not break plugin registration and explains itself on call", async () => {
  const client = new MediaForgeClient({ env: { ...process.env, MEDIAFORGE_API_URL: "not a url" } });
  const tools = Object.fromEntries(createTools(client).map((tool) => [tool.name, tool]));
  const status = await tools.mediaforge_status.execute({}, {});
  assert.match(status, /MEDIAFORGE_API_URL 不是有效地址/);
});
