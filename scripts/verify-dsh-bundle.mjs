import { execFileSync } from "node:child_process";
import { platform } from "node:os";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = process.cwd();
const manifest = JSON.parse(readFileSync(resolve(root, "package.json"), "utf8"));
let failed = false;
const fail = (message) => {
  console.error("DSH bundle verification failed: " + message);
  failed = true;
};
const requireFile = (file) => {
  if (!existsSync(resolve(root, file))) fail("missing " + file);
};

if (!manifest.name || !manifest.dsh?.bundle?.patch) fail("package.json must declare name and dsh.bundle.patch");
if (manifest.name !== "@schvinkk/dsh-mediaforge") fail("unexpected package name " + manifest.name);
const patchPath = String(manifest.dsh?.bundle?.patch || "").replace(/^\.\//, "");
if (patchPath) requireFile(patchPath);
if (!manifest.main) fail("package.json main entry is missing");
else requireFile(manifest.main.replace(/^\.\//, ""));
for (const file of ["dsh-plugin/index.js", "cordis.patch.yml", "client.js", "icon.svg", "locale/zh.json", "locale/en.json", "mediaforge/__main__.py", "mediaforge/web/index.html", "README.md", "LICENSE"]) {
  requireFile(file);
}
const patch = readFileSync(resolve(root, patchPath), "utf8");
if (!patch.includes("name: '" + manifest.name + "'")) fail("bundle patch does not reference the root package name");
if (manifest.exports?.["."] !== "./dsh-plugin/index.js") fail("exports['.'] must point to the host plugin entry");
if (manifest.exports?.["./cordis.patch.yml"] !== "./cordis.patch.yml") fail("cordis.patch.yml export is missing");
if (manifest.exports?.["./locale/*.json"] !== "./locale/*.json" || manifest.exports?.["./package.json"] !== "./package.json") fail("locale and package.json exports must be declared");
if (manifest.exports?.["./client"] !== "./client.js") fail("client export is missing");
if (manifest.icon !== "./icon.svg") fail("icon must reference ./icon.svg");
if (!manifest.engines?.node || !manifest.engines?.dsh) fail("engines.node and engines.dsh compatibility ranges must be declared");
if (!manifest.dsh?.client || manifest.dsh.client.platform !== "web") fail("dsh.client.platform=web must be declared for the web panel");
for (const hook of ["prepare", "prepack", "preinstall", "install", "postinstall"]) {
  if (manifest.scripts?.[hook]) fail("package.json must not declare install-time script '" + hook + "' (GitHub installs must work without pnpm build approvals)");
}
const pluginSource = readFileSync(resolve(root, "dsh-plugin/index.js"), "utf8");
if (!pluginSource.includes('export const inject = ["tools"]')) fail("plugin entry must inject the DSH tools service");
for (const toolName of ["mediaforge_status", "mediaforge_quick_create", "mediaforge_diagnose", "mediaforge_checklist", "mediaforge_platforms", "mediaforge_list_drafts"]) {
  if (!pluginSource.includes('name: "' + toolName + '"')) fail("plugin entry is missing tool " + toolName);
}

try {
  const packed = JSON.parse(execFileSync(platform() === "win32" ? "npm.cmd" : "npm", ["pack", "--dry-run", "--json"], {
    cwd: root,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    shell: platform() === "win32",
  }));
  const included = new Set((packed[0]?.files ?? []).map((file) => file.path));
  for (const file of ["package.json", patchPath, "dsh-plugin/index.js", "client.js", "icon.svg", "locale/zh.json", "locale/en.json", "mediaforge/__main__.py", "mediaforge/web/index.html", "mediaforge/ai.py", "mediaforge/creator_kit.py"]) {
    if (!included.has(file)) fail("npm package would omit required runtime file " + file);
  }
  if ([...included].some((file) => file.includes("__pycache__") || file.endsWith(".pyc"))) {
    fail("npm package would include __pycache__/.pyc files");
  }
} catch (error) {
  fail("npm pack --dry-run failed: " + (error instanceof Error ? error.message : String(error)));
}

if (failed) process.exit(1);
console.log("DSH MediaForge bundle manifest, entrypoints, tools, locales and packed runtime files verified.");
