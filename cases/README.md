# cases/ —— 六步流水线的验收案例

三个 case 覆盖三种**应当得出的**结论，不是"三个都必须全绿"：

| case | 期望状态 | 说明 |
|---|---|---|
| `baseline.yaml` | `equivalent` | 合法 blink 工程，五项 PASS、findings 为空 |
| `M3_missing_via.yaml` | `defect` | 变异体：多层过孔闪片在、钻孔被删 → 命中 `MISSING_VIA` |
| `294_blocked_by_truth.yaml` | `blocked_by_truth` | 官方 294 板 pad-truth 719 声明 / 8 实际，板级结论不成立 |

一条命令跑完并出表：

```bash
bash scripts/run-cases.sh
```

单跑一个（产物含 `report.md` / `run.json` / `l0/` / `l1.json` / `l2.json`）：

```bash
bash scripts/run-pipeline.sh --case cases/M3_missing_via.yaml --out out/pipeline/M3
```

导出与核验分属两个系统：Windows 原生只能跑 `--export-only`（真实导出，`kernel/` 依赖
POSIX 跑不了）；核验在 WSL 侧用 `--package` 指向导出目录。`baseline.yaml` 同时给了
`project`（给 ①）和 `package`（给 ② 或 WSL 内回落用）。

## 字段

| 字段 | 含义 |
|---|---|
| `id` | 报告与产物目录名 |
| `project` | `.eprj3` 工程目录；只读解析，不给则该步 skipped |
| `export` | `true` 时走真实 CLI 导出；失败回落 `package` 并在步骤里记 `skipped` |
| `package` | L0 生产包目录（可含 `${ENV}`） |
| `truth` / `pad_truth` | Protel2 网表 / 焊盘真值 |
| `expect_status` | `equivalent` / `defect` / `blocked_by_truth` / `blocked` |
| `expect_codes` | 必须命中的 finding code |
| `allowed_extra` | 允许同时出现的其他 code；未列出的 code 视为断言失败 |
| `requires_env` | 依赖的环境变量；未设置时该 case 输出 `SKIP`，不猜本机路径 |

## 状态口径

`gate_status()` 按优先级把 L0 verdict 翻成流水线状态：

1. `verdict ∈ {blocked, unsupported}` → `blocked`
2. `pad_truth_coverage == fail` → `blocked_by_truth`（真值不足优先于"缺陷"）
3. `verdict == not_equivalent` → `defect`
4. `verdict == equivalent` → `equivalent`

真值不足排在缺陷之前，是因为 294 这类样本既有解析差异、又只有 11‰ 的真值覆盖：
此时任何"板级缺陷"结论都不能外推，先要说清结论受限于真值。

## 与 `eval/cases/` 的区别

`eval/cases/` 只断言 L0 内核的 code / verdict，用于回归；本目录跑**完整六步**，
断言的是流水线结论（含导出降级、解释与越权校验是否通过）。两者不互相替代。

294 的生产包在仓库外，先设环境变量：

```bash
export PCB_VERIFY_OFFICIAL=/path/to/rev3-4layer-out
```
