/**
 * schema.ts — 把 catalog 的 JSON-Schema 参数描述转成 TypeBox schema。
 * 参数名、required、enum、默认值全部来自生成物，不在此手写第二份定义。
 */
import { Type } from "typebox";
import type { TSchema } from "typebox";
import type { CatalogParam, CatalogToolDef } from "./catalog.js";

function buildParam(p: CatalogParam): TSchema {
  switch (p.type) {
    case "string": {
      if (p.enum && p.enum.length > 0) {
        return Type.Enum(p.enum as [string, ...string[]], { description: p.description });
      }
      return Type.String({ description: p.description, default: p.default });
    }
    case "integer":
      return Type.Integer({ description: p.description, minimum: p.minimum, default: p.default });
    case "number":
      return Type.Number({ description: p.description, default: p.default });
    case "array":
      return Type.Array(buildParam(p.items ?? { type: "object" }), {
        description: p.description,
        minItems: p.minItems,
      });
    case "object":
      return Type.Object({}, { description: p.description, additionalProperties: true });
    default:
      return Type.Any({ description: p.description });
  }
}

export function buildParameters(tool: CatalogToolDef): TSchema {
  const shape: Record<string, TSchema> = {};
  for (const [key, p] of Object.entries(tool.params)) {
    shape[key] = buildParam(p);
  }
  return Type.Object(shape, { additionalProperties: false });
}
