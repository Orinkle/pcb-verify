/**
 * 编译期最小类型桩：typebox 由 Pi 宿主提供，仓库内不安装。
 * 只覆盖本壳用到的构造器，运行时行为以真实 typebox 1.3.7 为准。
 */
declare module "typebox" {
  export type TSchema = unknown;
  export type Static<T> = unknown;

  export const Type: {
    Object<T extends Record<string, TSchema>>(shape: T, opts?: Record<string, unknown>): TSchema;
    String(opts?: Record<string, unknown>): TSchema;
    Integer(opts?: Record<string, unknown>): TSchema;
    Number(opts?: Record<string, unknown>): TSchema;
    Array(item: TSchema, opts?: Record<string, unknown>): TSchema;
    Enum(values: string[], opts?: Record<string, unknown>): TSchema;
    Any(opts?: Record<string, unknown>): TSchema;
  };
}
