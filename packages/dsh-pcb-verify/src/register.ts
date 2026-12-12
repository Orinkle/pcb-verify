/**
 * register.ts — DSH 工具注册适配层。
 *
 * 未真机验证：本机没有 dsh 二进制，本层依据 DSH 0.2.x 公开文档写成
 * （dshai.org/quickstart、@deepseek-ai/dsh-tools readme）：
 *   ctx.tools.register(defineTool({ name, description, parameters, output, execute }))
 * definition 在此集中组装；真机加载后若 ctx.tools.register 签名或
 * defineTool 入参结构变化，只改本文件。
 */
import type { Context } from "@deepseek-ai/dsh";
import type { CatalogToolDef } from "./catalog.js";
import { runEngine, type EngineResult } from "./tools.js";

export interface DshToolResult {
  ok: boolean;
  exitCode: number;
  result?: unknown;
  error?: string;
  stderr: string;
}

function toResult(r: EngineResult): DshToolResult {
  return r.ok
    ? { ok: true, exitCode: r.exitCode, result: r.stdout, stderr: r.stderr }
    : { ok: false, exitCode: r.exitCode, error: r.error, stderr: r.stderr };
}

/** 注册一个工具，返回卸载时的 disposer。 */
export function registerDshTool(ctx: Context, tool: CatalogToolDef): () => void {
  const execute = async (args: Record<string, unknown>): Promise<DshToolResult> => {
    const result = await runEngine(tool.subcommand, args);
    return toResult(result);
  };
  const definition = {
    name: tool.name,
    description: tool.description,
    parameters: tool.params,
    execute,
  };
  const registry = ctx.tools as unknown as {
    register(def: unknown): () => void;
  };
  return registry.register(definition);
}
