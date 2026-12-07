---
name: pcb-verify-v4
description: >-
  V4 极简 CI 变体：只跑 L0 内核 + schema 校验 + 退出码透传，不做 L1/L2 归因
  分级，不写 attribution / suggested_fix，不出人读长报告；适合在 CI 流水线
  里当 gate。L0 判定不可否决、不可降级。
---

# pcb-verify V4（极简 CI）使用说明（宿主 Agent 入口 / CI gate）

> 与根 `SKILL.md` 同一套铁律：**L0 是唯一真值**。本变体是最窄路径：只保证
> L0 产物可解析、过 schema、退出码可信；不做任何 L1/L2 解释性工作。

## 定位

- 适用：CI 流水线门禁、提交级快速回归、只需要「等价 / 不等价 / 无法判定」
  结论的场合；
- 不做：L1 归因分级、L2 根因与修法建议、人读长报告、多模型交叉解释。

## 步骤

### 1. 跑 L0 内核

```bash
python3 -m kernel.cli \
  --package <生产包目录> \
  [--truth netlist.net] [--pad-truth pad-truth.json] \
  --out <run 目录>
```

内核完成解析 / 连通重建 / 五项等价判定，产出 `verdict.json` /
`findings.json` / `run-manifest.json`。

### 2. schema 校验

三件产物必须分别过对应 schema（`schemas/verdict.schema.json` /
`schemas/finding.schema.json` / `schemas/run-manifest.schema.json`）；任一
不过即按失败处理，不继续往下游传递。

### 3. 退出码透传

退出码由内核 `verdict.exit_code` 给出，原样透传给 CI：

| 退出码 | 含义 | CI 处置 |
|---|---|---|
| 0 | 等价；或 observe 下有发现但不阻塞 | 门禁放行观察；**不等于可投产** |
| 2 | enforce 下存在 blocker | 阻塞，不得自动改板或放行 |
| 3 | 未支持特性 / 无法判定 / 内部错误 | 失败并记录未支持项；不假装通过 |

## 边界与禁止项

1. 本变体不产出 `attribution` / `suggested_fix` / 人读报告；需要归因与修法
   方向时走其他变体或人工复核。
2. 不改工程文件 / 生产文件；不否决 L0 判定；不把 blocker 降级。
3. 不输出或改写 `verdict` 字段；不把「核验通过」说成「可投产」。
4. 不把 API Key、本机绝对路径写进产物或提交。

## 诚实边界（写进交付说明，不得删改）

**核验通过不等于可投产。** 回流路径、铺铜填充、阻抗 / SI/PI / EMC、3D 干涉、
装配空间与结构禁布仍须人工 / 客户端复核；CI gate 只证明本次 L0 跑通且产物
过契约，不证明板子可投产。
