/**
 * pi-pcb-verify — PCB 生产文件等价性核验 Pi 扩展（适配壳）。
 *
 * 能力清单唯一来源：packages/capabilities.json（生成物 catalog.ts 从它派生）。
 * 本壳只做适配：把工具调用转成 `pcb-verify-api` 子进程，stdin 传 JSON，
 * stdout 取回引擎结果，原样透传，不二次加工 findings。
 *
 * 放置：~/.pi/agent/extensions/ 自动加载，pi 内 /reload 即时生效。
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { engine, tools } from "./catalog.js";
import { buildParameters } from "./schema.js";
import { runEngine, type EngineResult } from "./tools.js";

// ---------------------------------------------------------------------------
// 结果摘要（纯函数，可单测）
// ---------------------------------------------------------------------------

function summarize(r: EngineResult): string {
  if (!r.ok) return `核验失败：${r.error}`;
  const out = (r.stdout ?? {}) as Record<string, unknown>;
  switch (r.argv[argvSubcommandIndex(r.argv)]) {
    case "analyze": {
      const verdict = out.verdict ?? "?";
      const summary = (out.findings_summary ?? {}) as { total?: number };
      const total = typeof summary.total === "number" ? summary.total : 0;
      const blockers = typeof out.blockers === "number" ? out.blockers : 0;
      return `L0 结论：${String(verdict)}；findings ${total} 条；blockers ${blockers}。`;
    }
    case "explain": {
      const count = typeof out.count === "number" ? out.count : 0;
      return `已生成 ${count} 条 finding 解释。`;
    }
    case "doctor": {
      const ok = out.ok === true;
      return `环境自检：${ok ? "可用" : "不可用"}。`;
    }
    default:
      return "核验完成。";
  }
}

/** argv = [fallback args..., subcommand]；子命令固定在末尾。 */
function argvSubcommandIndex(argv: string[]): number {
  return argv.length - 1;
}

// ---------------------------------------------------------------------------
// 扩展入口
// ---------------------------------------------------------------------------

export default function (pi: ExtensionAPI): void {
  for (const tool of tools) {
    pi.registerTool({
      name: tool.name,
      label: tool.label,
      description: tool.description,
      parameters: buildParameters(tool),
      async execute(_toolCallId, params, _signal, _onUpdate, _ctx) {
        const result = await runEngine(tool.subcommand, params);
        const details = result.ok
          ? { engine: engine.cli, exitCode: result.exitCode, result: result.stdout }
          : {
              engine: engine.cli,
              exitCode: result.exitCode,
              error: result.error,
              stderr: result.stderr,
              argv: result.argv,
              timedOut: result.timedOut,
            };
        const text = result.ok
          ? `${summarize(result)}\n\n${JSON.stringify(result.stdout, null, 2)}`
          : `[pcb-verify] ${result.error}\nstderr: ${result.stderr.trim()}`;
        return {
          content: [{ type: "text", text }],
          details,
        };
      },
    });
  }
}
