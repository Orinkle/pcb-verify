#!/usr/bin/env node
/**
 * e2e-stub.mjs — 用 stub 二进制跑通两个壳的 execute 路径（真二进制尚未装好）。
 *
 * 覆盖：
 *  - stdin 传参正确（stub 原样回显参数）
 *  - stdout 被解析、findings 原样透传
 *  - 超时生效（sleep stub + 短 deadline）
 *  - 非零退出 / 非法 JSON / 启动失败都收敛成结构化错误
 *  - 二进制解析顺序：env 覆盖 → PATH cli → fallback argv
 *
 * 流程：先把两个壳编译到 /tmp/tsc/pcb-build（CJS），再通过 emitted 模块调用。
 */
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync, chmodSync, rmSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..");
const TSC = "/tmp/tsc/node_modules/.bin/tsc";
const buildRoot = "/tmp/tsc/pcb-build";
rmSync(buildRoot, { recursive: true, force: true });
mkdirSync(buildRoot, { recursive: true });
writeFileSync(join(buildRoot, "package.json"), JSON.stringify({ type: "module" }, null, 2));

// ---------------------------------------------------------------------------
// stub 二进制：按子命令回一段符合契约的假 JSON，并把收到的参数原样回显
// ---------------------------------------------------------------------------

const STUB = {
  ok: `#!/usr/bin/env node
let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (c) => { raw += c; });
process.stdin.on("end", () => {
  let params = {};
  try { params = JSON.parse(raw || "{}"); } catch { params = {}; }
  process.stdout.write(JSON.stringify({
    ok: true,
    subcommand: process.argv[2],
    echo: params,
    verdict: "equivalent",
    input_mode: "B",
    findings_summary: { total: 1, by_severity: { error: 1 } },
    blockers: 0,
    findings: [{ finding_id: "F1", code: "PAD_COUNT", severity: "error" }],
    count: 1,
    mode: "rules",
  }));
});
`,
  sleep: `#!/usr/bin/env node
setTimeout(() => process.exit(0), 5000);
`,
  exit2: `#!/usr/bin/env node
let raw = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (c) => { raw += c; });
process.stdin.on("end", () => {
  process.stdout.write(JSON.stringify({ error: { code: "E1", message: "boom" } }));
  process.exit(2);
});
`,
  badjson: `#!/usr/bin/env node
process.stdout.write("this is not json");
`,
  exit1: `#!/usr/bin/env node
process.exit(1);
`,
};

const stubDir = mkdtempSync(join(tmpdir(), "pcb-stub-"));
for (const [name, body] of Object.entries(STUB)) {
  const p = join(stubDir, `pcb-verify-api-${name}`);
  writeFileSync(p, body);
  chmodSync(p, 0o755);
}
const stub = Object.fromEntries(
  Object.keys(STUB).map((k) => [k, join(stubDir, `pcb-verify-api-${k}`)]),
);

// execute 入口闭包不带 opts.env，统一走进程环境变量指向 stub
process.env.PCB_VERIFY_BIN = stub.ok;

// ---------------------------------------------------------------------------
// 编译两个壳到 CJS
// ---------------------------------------------------------------------------

function emit(shell) {
  const pkgDir = join(repoRoot, "packages", shell);
  const outDir = join(buildRoot, shell);
  const r = spawnSync(TSC, [
    "-p", join(pkgDir, "tsconfig.json"),
    "--outDir", outDir,
    "--noEmit", "false",
    "--module", "Node16",
    "--moduleResolution", "node16",
  ], { encoding: "utf8" });
  if (r.status !== 0) {
    console.error(r.stdout);
    console.error(r.stderr);
    throw new Error(`tsc 编译失败：${shell}`);
  }
  return outDir;
}

async function loadEsm(outDir, file) {
  return import(pathToFileURL(join(outDir, file)).href);
}

const piOut = emit("pi-pcb-verify");
const dshOut = emit("dsh-pcb-verify");

const piMod = await loadEsm(piOut, "index.js");
const piRunner = await loadEsm(piOut, "tools.js");
const dshMod = await loadEsm(dshOut, "index.js");
const dshRunner = await loadEsm(dshOut, "tools.js");

let failures = 0;
function check(label, cond, detail) {
  if (cond) {
    console.log(`  ok  ${label}`);
  } else {
    failures++;
    console.error(`  FAIL ${label} — ${detail}`);
  }
}

// ---------------------------------------------------------------------------
// 注册面：两个壳都从同一份 catalog 注册 3 个工具
// ---------------------------------------------------------------------------

const piRegistered = [];
piMod.default({ registerTool: (def) => piRegistered.push(def) });

const dshRegistered = [];
dshMod.apply({
  tools: { register: (def) => dshRegistered.push(def) },
  effect: (fn) => fn(),
});

check("Pi 注册 3 个工具", piRegistered.length === 3, `实际 ${piRegistered.length}`);
check("DSH 注册 3 个工具", dshRegistered.length === 3, `实际 ${dshRegistered.length}`);
check(
  "Pi/DSH 工具名一致",
  JSON.stringify(piRegistered.map((t) => t.name)) ===
    JSON.stringify(dshRegistered.map((t) => t.name)),
  "工具名集合不同",
);

// ---------------------------------------------------------------------------
// 子进程矩阵：成功 / 超时 / 退出2 / 非法JSON / 退出1 / fallback
// ---------------------------------------------------------------------------

const baseArgs = { package_dir: "/tmp/pkg", mode: "enforce" };

console.log("\n[Pi runner]");
const ok = await piRunner.runEngine(["analyze"], baseArgs, { env: { PCB_VERIFY_BIN: stub.ok } });
check("analyze 成功返回", ok.ok === true, `ok=${ok.ok} error=${ok.error}`);
check("stdin 参数原样回显", ok.stdout?.echo?.package_dir === "/tmp/pkg", JSON.stringify(ok.stdout?.echo));
check("enum 参数透传", ok.stdout?.echo?.mode === "enforce", JSON.stringify(ok.stdout?.echo));
check("findings 原样透传", Array.isArray(ok.stdout?.findings) && ok.stdout.findings.length === 1, JSON.stringify(ok.stdout?.findings));
check("timeout_s 不转发给引擎", ok.stdout?.echo?.timeout_s === undefined, "timeout_s 出现在 stdin");

const timed = await piRunner.runEngine(["analyze"], baseArgs, {
  env: { PCB_VERIFY_BIN: stub.sleep },
  timeoutMs: 800,
});
check("超时判定 timedOut", timed.timedOut === true, `timedOut=${timed.timedOut}`);
check("超时收敛为结构化错误", timed.ok === false, `ok=${timed.ok}`);

const exit2 = await piRunner.runEngine(["analyze"], baseArgs, { env: { PCB_VERIFY_BIN: stub.exit2 } });
check("退出码 2 结构化错误", exit2.ok === false && exit2.exitCode === 2, `exitCode=${exit2.exitCode}`);
check("错误载荷保留", /boom/.test(exit2.stdout?.error?.message ?? ""), JSON.stringify(exit2.stdout));

const badjson = await piRunner.runEngine(["analyze"], baseArgs, { env: { PCB_VERIFY_BIN: stub.badjson } });
check("非法 JSON 结构化错误", badjson.ok === false && /不是合法 JSON/.test(badjson.error), badjson.error);

const exit1 = await piRunner.runEngine(["analyze"], baseArgs, { env: { PCB_VERIFY_BIN: stub.exit1 } });
check("退出码 1 结构化错误", exit1.ok === false && exit1.exitCode === 1, `exitCode=${exit1.exitCode}`);

const fallback = await piRunner.runEngine(["analyze"], baseArgs, { env: {} });
check(
  "fallback argv 解析为 python3 -m cli.api",
  JSON.stringify(fallback.argv) === JSON.stringify(["-m", "cli.api", "analyze"]),
  JSON.stringify(fallback.argv),
);

console.log("\n[DSH runner]");
const dshOk = await dshRunner.runEngine(["doctor"], { package_dir: "/tmp/pkg" }, { env: { PCB_VERIFY_BIN: stub.ok } });
check("doctor 成功返回", dshOk.ok === true, `ok=${dshOk.ok} error=${dshOk.error}`);
check("doctor stdout 解析", dshOk.stdout?.ok === true && dshOk.stdout?.count === 1, JSON.stringify(dshOk.stdout));

// ---------------------------------------------------------------------------
// 走壳的 execute 入口（Pi registerTool / DSH apply 注册的定义）
// ---------------------------------------------------------------------------

console.log("\n[Pi execute 入口]");
for (const def of piRegistered) {
  const res = await def.execute("call-1", { package_dir: "/tmp/pkg" }, undefined, undefined, {});
  const text = res.content?.[0]?.text ?? "";
  check(`${def.name} 文本层含结论`, /equivalent/.test(text), text.slice(0, 80));
  check(`${def.name} details 原样透传`, res.details?.result?.verdict === "equivalent", JSON.stringify(res.details?.result));
}

console.log("\n[DSH execute 入口]");
for (const def of dshRegistered) {
  const out = await def.execute({ package_dir: "/tmp/pkg" });
  check(`${def.name} 返回 ok`, out.ok === true, JSON.stringify(out));
  check(`${def.name} 结果透传`, out.result?.verdict === "equivalent", JSON.stringify(out.result));
}

rmSync(stubDir, { recursive: true, force: true });

if (failures > 0) {
  console.error(`\nE2E_FAIL: ${failures} 项失败`);
  process.exit(1);
}
console.log("\nE2E_OK: 两个壳 execute 路径均通过 stub 验证");
