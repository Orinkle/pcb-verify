#!/usr/bin/env node
/**
 * check-packages.mjs — 校验两个壳的 package.json 合法，且声明的入口文件真实存在。
 */
import { readFileSync, existsSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..", "..");

const shells = [
  { name: "pi-pcb-verify", field: "pi", key: "extensions", index: 0 },
  { name: "dsh-pcb-verify", field: "dsh", key: "bundle" },
];

let failed = false;
for (const s of shells) {
  const pkgPath = join(repoRoot, "packages", s.name, "package.json");
  const pkg = JSON.parse(readFileSync(pkgPath, "utf8"));
  const ref =
    s.name === "pi-pcb-verify"
      ? pkg.pi.extensions[s.index]
      : pkg.dsh.bundle;
  const abs = join(repoRoot, "packages", s.name, ref);
  const exists = existsSync(abs);
  console.log(`[${s.name}] ${s.field}.${s.key} = ${ref}  exists=${exists}`);
  if (!exists) failed = true;
}

if (failed) {
  console.error("PACKAGES_FAIL");
  process.exit(1);
}
console.log("PACKAGES_OK");
