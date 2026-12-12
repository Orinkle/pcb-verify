/**
 * dsh-pcb-verify — PCB 核验 DeepSeek Harness 适配壳。
 *
 * 适配版本/日期：DSH 0.2.x（Developer Preview），2026-12-12。
 * 兼容策略：DSH 仍是预览版，注册面（ctx.tools / defineTool）后续可能调整；
 * 不确定部分集中在 ./register.ts 适配层，宿主 API 变更时只改那里。
 * 本机未安装 dsh 二进制，本壳未经真机加载验证。
 */
import type { Context } from "@deepseek-ai/dsh";
import { tools } from "./catalog.js";
import { registerDshTool } from "./register.js";

export const name = "pcb-verify";
export const inject = ["tools"];

export function apply(ctx: Context): void {
  ctx.effect(() => {
    const disposers = tools.map((tool) => registerDshTool(ctx, tool));
    return () => {
      for (const dispose of disposers) dispose();
    };
  });
}
