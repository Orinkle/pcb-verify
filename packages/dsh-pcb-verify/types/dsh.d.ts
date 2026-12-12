/**
 * 本机未安装 @deepseek-ai/dsh 包，这里只放编译所需的最小类型桩。
 * 真机插件运行时由 DSH 宿主提供真实类型；注册 API 未经真机验证（见 src/register.ts）。
 */
declare module "@deepseek-ai/dsh" {
  export interface Context {
    tools: {
      register(def: unknown): () => void;
    };
    effect(setup: () => () => void): void;
  }
}
