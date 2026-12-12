/**
 * tools.ts — 引擎子进程调用实现。
 *
 * 唯一通路：spawn `pcb-verify-api`（或 fallback argv），参数 JSON 写 stdin，
 * 结果 JSON 读 stdout，stderr 单独收集。不直连任何 Python 模块。
 */
import { spawn } from "node:child_process";
import { accessSync, constants } from "node:fs";
import { join } from "node:path";
import { engine } from "./catalog.js";

export type EnvMap = Record<string, string | undefined>;

export interface EngineResultOk {
  ok: true;
  exitCode: number;
  stdout: unknown;
  stderr: string;
  argv: string[];
  timedOut: false;
}

export interface EngineResultErr {
  ok: false;
  exitCode: number;
  stdout: unknown;
  stderr: string;
  argv: string[];
  timedOut: boolean;
  error: string;
}

export type EngineResult = EngineResultOk | EngineResultErr;

export interface RunOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  cwd?: string;
  env?: EnvMap;
}

const DEFAULT_TIMEOUT_S = 120;

interface Entry {
  file: string;
  args: string[];
}

/** 在 PATH 中定位可执行文件（纯实现，不依赖 which）。 */
function whichOnPath(bin: string, env: EnvMap): string | null {
  if (bin.includes("/")) {
    try {
      accessSync(bin, constants.X_OK);
      return bin;
    } catch {
      return null;
    }
  }
  const path = env.PATH ?? "";
  for (const dir of path.split(":")) {
    if (!dir) continue;
    const candidate = join(dir, bin);
    try {
      accessSync(candidate, constants.X_OK);
      return candidate;
    } catch {
      // 候选不可执行，继续下一个
    }
  }
  return null;
}

/**
 * 二进制解析顺序：
 *   1. $PCB_VERIFY_BIN（env 覆盖）
 *   2. PATH 里的 `pcb-verify-api`
 *   3. engine.fallbackArgv（`python3 -m cli.api`）
 */
function resolveEntry(env: EnvMap): Entry {
  const override = env[engine.binEnv];
  if (override && override.trim() !== "") {
    return { file: override.trim(), args: [] };
  }
  const found = whichOnPath(engine.cli, env);
  if (found) {
    return { file: found, args: [] };
  }
  const fallback = engine.fallbackArgv;
  return { file: fallback[0], args: fallback.slice(1) };
}

function parseTimeoutS(raw: unknown): number {
  if (typeof raw !== "number" || !Number.isFinite(raw) || raw < 1) return DEFAULT_TIMEOUT_S;
  return Math.floor(raw);
}

/**
 * 跑一次引擎子命令。
 * 非零退出、stdout 非法 JSON、启动失败、超时都收敛成结构化 EngineResult，
 * 不向外抛未捕获异常。
 */
export function runEngine(
  subcommand: string[],
  params: Record<string, unknown>,
  opts: RunOptions = {},
): Promise<EngineResult> {
  const env = opts.env ?? process.env;
  const timeoutS = parseTimeoutS(params.timeout_s);
  const timeoutMs = opts.timeoutMs ?? timeoutS * 1000;

  // timeout_s 是适配器侧超时，不转发给引擎
  const payload: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(params)) {
    if (k !== "timeout_s") payload[k] = v;
  }

  const entry = resolveEntry(env);
  const argv = [...entry.args, ...subcommand];

  return new Promise((resolve) => {
    let stdout = "";
    let stderr = "";
    let timedOut = false;

    let child;
    try {
      child = spawn(entry.file, argv, {
        stdio: ["pipe", "pipe", "pipe"],
        env: { ...process.env, ...env },
        cwd: opts.cwd,
        signal: opts.signal,
      });
    } catch (err) {
      resolve({
        ok: false,
        exitCode: -1,
        stdout: null,
        stderr: "",
        argv,
        timedOut: false,
        error: `子进程启动失败：${err instanceof Error ? err.message : String(err)}`,
      });
      return;
    }

    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => {
      stdout += chunk;
    });
    child.stderr.on("data", (chunk: string) => {
      stderr += chunk;
    });

    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGKILL");
    }, timeoutMs);

    const fail = (exitCode: number, error: string): EngineResultErr => ({
      ok: false,
      exitCode,
      stdout: tryParse(stdout).value,
      stderr,
      argv,
      timedOut,
      error,
    });

    child.on("error", (err) => {
      clearTimeout(timer);
      resolve(fail(-1, `子进程错误：${err instanceof Error ? err.message : String(err)}`));
    });

    child.on("close", (code, signal) => {
      clearTimeout(timer);
      const exitCode = code ?? -1;
      if (exitCode === 0) {
        const parsed = tryParse(stdout);
        if (parsed.badJson) {
          resolve(fail(0, `stdout 不是合法 JSON：${parsed.error ?? "解析失败"}`));
          return;
        }
        resolve({
          ok: true,
          exitCode: 0,
          stdout: parsed.value,
          stderr,
          argv,
          timedOut: false,
        });
        return;
      }
      const reason = signal ? `被信号 ${signal} 终止` : `退出码 ${exitCode}`;
      resolve(fail(exitCode, `${reason}${stderr.trim() ? `；stderr: ${stderr.trim()}` : ""}`));
    });

    child.stdin.end(JSON.stringify(payload));
  });
}

function tryParse(stdout: string): { value: unknown; badJson: boolean; error?: string } {
  const text = stdout.trim();
  if (text === "") return { value: null, badJson: false };
  try {
    return { value: JSON.parse(text), badJson: false };
  } catch (err) {
    return { value: null, badJson: true, error: err instanceof Error ? err.message : String(err) };
  }
}
