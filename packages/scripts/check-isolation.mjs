#!/usr/bin/env node
/**
 * check-isolation.mjs — 守卫：两个壳 src 内不得出现直连 Python 模块的写法。
 *
 * 允许的通路只有子进程调 `pcb-verify-api`（MCP stdio 是另一条允许路径，本任务未用）。
 * 命中任一模式即判失败。
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, dirname, relative } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..");
const roots = ["pi-pcb-verify", "dsh-pcb-verify"].map((s) =>
  join(repoRoot, "packages", s, "src"),
);

const patterns = [
  { name: "from kernel", re: /\bfrom\s+["']kernel/ },
  { name: "import kernel", re: /\bimport\s+kernel\b/ },
  { name: "sys.path", re: /sys\.path/ },
  { name: "require(kernel)", re: /require\(\s*["']kernel/ },
  { name: "python3 -c", re: /python3\s+-c/ },
];

function walk(dir) {
  const out = [];
  for (const entry of readdirSync(dir)) {
    const p = join(dir, entry);
    if (statSync(p).isDirectory()) out.push(...walk(p));
    else if (p.endsWith(".ts")) out.push(p);
  }
  return out;
}

let matches = 0;
for (const root of roots) {
  for (const file of walk(root)) {
    const text = readFileSync(file, "utf8");
    for (const { name, re } of patterns) {
      if (re.test(text)) {
        console.error(`${relative(repoRoot, file)}: 命中 ${name}`);
        matches++;
      }
    }
  }
}

if (matches > 0) {
  console.error(`ISOLATION_FAIL: ${matches} 处直连 Python 模块写法`);
  process.exit(1);
}
console.log("ISOLATION_OK: 两个壳 src 内无直连 Python 模块写法");
