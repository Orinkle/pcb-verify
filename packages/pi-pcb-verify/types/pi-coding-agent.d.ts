/**
 * 本机未安装 @earendil-works/pi-coding-agent 包，这里只放编译所需的最小类型桩。
 * 真机扩展运行时由 Pi 宿主提供真实类型；桩与真实 API 的偏差以 Pi 1.0.2 为准。
 */
declare module "@earendil-works/pi-coding-agent" {
  import type { TSchema } from "typebox";

  export interface ExtensionContext {
    cwd: string;
    signal?: AbortSignal;
  }

  export interface ExtensionToolResult<TDetails = unknown> {
    content: Array<{ type: "text"; text: string }>;
    details: TDetails;
  }

  export interface ExtensionAPI {
    on(event: string, handler: (event: unknown, ctx: ExtensionContext) => unknown): void;
    registerTool(tool: {
      name: string;
      label: string;
      description: string;
      parameters: TSchema;
      execute: (
        toolCallId: string,
        params: Record<string, unknown>,
        signal: AbortSignal | undefined,
        onUpdate: unknown,
        ctx: ExtensionContext,
      ) => Promise<ExtensionToolResult<unknown>>;
    }): void;
  }
}
