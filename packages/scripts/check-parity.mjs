#!/usr/bin/env node
/**
 * check-parity.mjs — 校验两份生成物 catalog.ts 与 capabilities.json 一致。
 *
 * 比对维度：工具名集合、每个工具的参数属性名集合、required 集合、enum。
 * 解析生成物文本中的 JSON 数组（不是对比字符串常量）。
 * 任一不符 → 非零退出。
 */
import { readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..");
const contractPath = join(repoRoot, "packages", "capabilities.json");
const contract = JSON.parse(readFileSync(contractPath, "utf8"));

const shells = ["pi-pcb-verify", "dsh-pcb-verify"];

function loadTools(shell) {
  const text = readFileSync(join(repoRoot, "packages", shell, "src", "catalog.ts"), "utf8");
  const m = text.match(/export const tools[^\n]*=\s*([\s\S]*?);\s*$/);
  if (!m) throw new Error(`catalog.ts 无法解析 tools：${shell}`);
  return JSON.parse(m[1]);
}

function sorted(arr) {
  return [...arr].sort();
}

let failed = false;
const contractByName = new Map(contract.tools.map((t) => [t.name, t]));

for (const shell of shells) {
  const tools = loadTools(shell);
  const names = sorted(tools.map((t) => t.name));
  const expectNames = sorted(contractByName.keys());

  if (JSON.stringify(names) !== JSON.stringify(expectNames)) {
    console.error(`[${shell}] 工具名集合不一致：${names.join(", ")} vs ${expectNames.join(", ")}`);
    failed = true;
    continue;
  }

  for (const t of tools) {
    const c = contractByName.get(t.name);

    const props = sorted(Object.keys(t.params));
    const expectProps = sorted(Object.keys(c.params.properties));
    if (JSON.stringify(props) !== JSON.stringify(expectProps)) {
      console.error(`[${shell}] ${t.name} 参数名不一致：${props.join(", ")} vs ${expectProps.join(", ")}`);
      failed = true;
    }

    const req = sorted(t.required);
    const expectReq = sorted(c.params.required);
    if (JSON.stringify(req) !== JSON.stringify(expectReq)) {
      console.error(`[${shell}] ${t.name} required 不一致：${req.join(", ")} vs ${expectReq.join(", ")}`);
      failed = true;
    }

    for (const [pname, p] of Object.entries(t.params)) {
      const cp = c.params.properties[pname];
      const a = JSON.stringify(p.enum ?? null);
      const b = JSON.stringify(cp.enum ?? null);
      if (a !== b) {
        console.error(`[${shell}] ${t.name}.${pname} enum 不一致：${a} vs ${b}`);
        failed = true;
      }
    }
  }
  console.log(`[${shell}] ${tools.length} 个工具与 capabilities.json 一致`);
}

if (failed) {
  console.error("PARITY_FAIL");
  process.exit(1);
}
console.log("PARITY_OK");
