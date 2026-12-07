---
name: pcb-verify-v2
description: >-
  V2 evidence-first 变体：每条 L1/L2 结论必须挂 finding_id 并带可复核证据
  （坐标 / 焊盘位号引脚 / 文件行号）；rationale 必须引用证据片段；拿不到证据
  的判断不写进定级，单列进报告「未取证项」。L0 判定不可否决、不可降级。
---

# pcb-verify V2（evidence-first）使用说明（宿主 Agent 入口）

> 与根 `SKILL.md` 同一套铁律：**L0 是唯一真值**；变体只改编排 / 取证 / 归因
> 写法，不改 `verdict` / `code` / `evidence`，不把 blocker 降级。命令一律在
> **bash**（WSL / Git Bash）下执行。

## 角色与边界

- **L0 内核 `kernel/`**：纯算法、零 LLM 依赖，产出 findings / verdict。
- **L1 归因 / L2 报告**：宿主模型 + 只读白名单；只在证据充分时补写解释性字段。

## 取证纪律（本变体核心）

### 1. 结论必须挂 finding_id + 证据

每条 L1/L2 结论都必须关联到具体 L0 finding（`finding_id`，如 `F000003`），
并至少带一项可复核证据：

- **坐标**：`evidence.coordinates_mm` 中的 `(x, y, role)`；
- **焊盘**：`evidence.pads` 中的位号 + 引脚 + 期望网络（如 `J1.1 / CTRL`）；
- **网络 / 计数**：`evidence.nets`、`evidence.counts`；
- **文件行号**：生产文件内可定位的行号（只读引用，不改文件）。

### 2. rationale 必须引用证据片段

`rationale` 要写明依据，引用上面的坐标 / 焊盘 / 网络 / 文件名；不允许只给
标签（如「有问题」「历史遗留」）或泛泛描述。赋值 `severity` 或标记
`pre_existing=true` 时，`rationale` 必须非空且 ≥10 字。

### 3. 缺证据的结论不写

拿不到上述任一证据的判断，**不写入定级 / 归因 / 修法建议**，转入报告的
「未取证项」清单，逐条写明缺什么：

- 缺坐标（只有文字描述，无 `coordinates_mm`）；
- 缺文件 / 行号（定位不到生产文件位置）；
- 缺真值（Mode B 下逐焊盘归属 `unverified`，不得据此下等价结论）。

### 4. 未取证项不得规避阻塞

未取证项不得标成 blocker 降级、不得标 `pre_existing` 来回避阻塞；证据不足
时如实记录「未取证」，交人工复核，不假装通过。

## 执行流程

1. **探测 / 导出 / 解析重建**：与基线一致（见根 `SKILL.md`），L0 产物落到
   `--out` 目录。
2. **读 L0 产物**：只读 `verdict.json` / `findings.json` /
   `run-manifest.json`，不回写 L0 字段。
3. **逐条定级**：对每个 finding 按取证纪律写 `severity` / `rationale`；
   证据不足的进未取证清单。
4. **归因与修法**：仅对已取证 findings 写 `attribution` /
   `suggested_fix`；建议只给方向，不代改铜皮、走线、原理图、BOM。
5. **报告分两节**：`report.md` 先列「已取证结论」（含 finding_id、证据坐标 /
   焊盘、依据），再列「未取证项」（含缺什么、为何不下结论）。

## 禁止项（照架构铁律）

1. 不改工程文件 / 生产文件；L1/L2 工具白名单只有读操作。
2. 不否决 L0 等价性判定；不把 blocker 降级为 nit 或 pre_existing。
3. 不在没有 rationale 依据的情况下给 `severity` 或 `pre_existing`。
4. 不输出或改写 `verdict` 字段；不把「核验通过」说成「可投产」。
5. 不把 API Key、本机绝对路径写进产物或提交。

## 诚实边界（写进交付说明，不得删改）

**核验通过不等于可投产。** 回流路径、铺铜填充、阻抗 / SI/PI / EMC、3D 干涉、
装配空间与结构禁布仍须人工 / 客户端复核；本变体只保证写出来的结论可回溯到
L0 证据，不保证 L0 判定本身无误。
