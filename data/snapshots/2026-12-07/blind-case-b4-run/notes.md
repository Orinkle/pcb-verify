# case-b4 盲测核验记录（notes.md）

- 案例目录：`case-b4/`（skill/ + package/ + run/）
- 核验依据：`skill/SKILL.md`；L0 内核对 `skill/kernel/`，零 LLM、纯标准库。
- 记录时间：2026-12-07（Asia/Shanghai）。

## 0. 环境、输入与边界

### 0.1 运行环境（来自 run-manifest.json）
- host: Linux x86_64（WSL Ubuntu）；python 3.14.4；kernel.stdlib_only=true；`llm: null`。
- 策略：`policy/verify-policy.yml`，schema_version 1.1.3，mode=observe，policy sha256 `bea4aae2fb4284344cffee246d98efb2273589f37e5ce53376723a0677fa9f8d`。
- 工具：pcb-verify 0.1.0（manifest 记录 commit `0328df9`）。

### 0.2 输入盘点
- `package/` 内含 15 个 Gerber（L01–L15）+ `manifest.json`；`manifest.netlist = null`。
- 包内无 `*.net` 网表、无 `pad-truth.json`（已按目录清单核对，未发现隐藏真值文件）。
- 因此内核输入模式为 **Mode B**（只有生产包，缺网表与焊盘级真值）。

### 0.3 边界遵守
- 全程仅读写 `case-b4/` 之内；未访问 `out/blind/_key`、其他 case 目录；未联网；未修改 `package/` 内任何文件。
- 未替内核补造缺失的网表 / pad-truth；结论只来自内核 JSON 产物。

## 1. 流程步骤：命令、耗时、报错与判断

### 步骤 ① 探测客户端（detect-lceda.sh，只读）
- 命令：`bash <skill>/scripts/detect-lceda.sh`
- 耗时：236 ms；退出码 **3**。
- 输出要点：`LCEDA_CLI= ok=false reason=cli-not-found`；stderr 为未安装指引（见 `run/step1-detect.log`）。
- 判断：本机探测不到 LCEDA/EasyEDA CLI。本步为只读探测，不阻塞后续 L0；本案例也无 `.eprj3` 工程，不进入导出路径。

### 步骤 ② 打开工程并导出生产包（export，Mode A）——本案例不适用
- 未执行。理由：生产包已随案例提供；包内无 `.eprj3`；detect 未发现可用 CLI。
- 未自行安装客户端、未手写 Gerber/钻孔、未补造真值文件。

### 步骤 ③ 解析 / 重建 / 五项判定（L0 kernel.cli）
- 命令（cwd = `case-b4/skill/`）：
  `python3 -m kernel.cli --package <case-b4>/package --out <case-b4>/run`
- 未传 `--truth` / `--pad-truth`（包内不存在，参数缺省内核按空真值处理）。
- 退出码 **3**；内核 `duration_ms=9554.525`，峰值内存 `peak_rss_mb=31.719`；runner 墙钟约 9646 ms（16:01:02 → 16:01:11）。
- stdout 摘要：
  - `verdict: unsupported  (mode=observe, exit_code=3, blockers=6)`
  - 跳过非铜层 11 个：L01, L02, L03, L05, L06, L07, L08, L10, L11, L14, L15。
  - checks 与 findings 见第 2、3 节；完整 stdout 落 `run/step3-kernel.log`，计时留痕落 `run/timing.txt`。
- 报错：本次内核未抛 `KernelError`/兜底异常；stdout/stderr 无 traceback。

### 步骤 ④ 读取 findings / verdict
- 产物：`run/findings.json`、`run/verdict.json`、`run/run-manifest.json`。
- 内核在落盘前已做 schema 自校验（finding / verdict / run-manifest 三套 schema）；产物成功落盘即表示自校验通过。
- 独立复核：三个 JSON 均可被解析；`findings.json` 条数 532，与 `verdict.findings.total=532` 一致。

### 步骤 ⑤ L1 归因分级 / 步骤 ⑥ L2 报告与修法建议——未执行
- 按本次硬约束：结论只能来自内核 JSON 产物。未向 findings 追加 `severity` / `pre_existing` / `rationale` / `attribution` / `suggested_fix`，未生成 `report.md`。

### 步骤 ⑦ 退出码处置
- exit 3：未支持特性 / 无法判定 / 内部错误。处置：交人工复核并记录未支持项；不假装通过；不得据此放行投产。

## 2. 最终 verdict（取自 verdict.json）

| 项 | 值 |
|---|---|
| verdict | `unsupported` |
| mode | `observe` |
| input_mode | `B` |
| exit_code | `3` |
| blockers | 6 |
| findings.total | 532 |
| unsupported 特性 | `parse-error` × 2 |
| no_net.pads_excluded | 0 |

### Findings 按 code 计数（verdict.findings.by_code）

| code | 条数 | 级别分布 |
|---|---:|---|
| AMBIGUOUS_NET_MAPPING | 1 | blocker 1 |
| INTERNAL_ERROR | 2 | blocker 2 |
| MISSING_VIA | 526 | 无 severity 字段（汇总按 important 526） |
| MULTI_PIN_NET_COUNT_MISMATCH | 1 | blocker 1 |
| NET_SIZE_DISTRIBUTION_MISMATCH | 1 | blocker 1 |
| PAD_COUNT_MISMATCH | 1 | blocker 1 |

by_severity：blocker 6，important 526，nit 0，pre_existing 0。

## 3. 五项 checks 状态（verdict.checks）

| # | check id | status | 细节 |
|---|---|---|---|
| 1 | pad_count | **fail** | expected 0, rebuilt 1052 |
| 2 | multi_pin_net_count | **fail** | expected 0, rebuilt 77 |
| 3 | net_size_distribution | **fail** | expected [], rebuilt 874 个分组（规模分布头部 48, 46, 4, 4, 3…） |
| 4 | net_name_unique_mapping | **unverified** | Mode B: no pad-level truth; group-to-net mapping unverified |
| 5 | pad_net_assignment | **unverified** | Mode B: per-pad assignment unverified |

## 4. Findings 明细要点

- `F000001` AMBIGUOUS_NET_MAPPING（blocker，kernel.equivalence，multi）：Mode B 缺 pad-truth，分组到网络名的映射不可核验。
- `F000002` INTERNAL_ERROR（blocker，kernel.package）：`Gerber_L04.gbr` 第 7 行，`parse-error`：`malformed macro definition: '%AMRoundRect*'`。
- `F000003` INTERNAL_ERROR（blocker，kernel.package）：`Gerber_L12.gbr` 第 7 行，同上宏定义解析错误。
- `F000004`–`F000529` MISSING_VIA 共 526 条：多层闪片堆叠但无钻孔命中形态（坐标见 findings.json 证据段；源文件列 L09/L13）。
- `F000530` MULTI_PIN_NET_COUNT_MISMATCH：expected 0, rebuilt 77。
- `F000531` NET_SIZE_DISTRIBUTION_MISMATCH：expected [], rebuilt 874 组。
- `F000532` PAD_COUNT_MISMATCH：expected 0, rebuilt 1052。

## 5. 工具不可信 / 不好用之处（操作员判断，不属于内核结论）

1. **多行 `%AM` 光圈宏未按参数块累积，整层被丢弃。** 解析器逐行处理；第 7 行 `%AMRoundRect*` 单行匹配不上要求行尾 `*%` 的正则（`_RE_AM`），直接抛 ParseError。后果：`Gerber_L04.gbr`（Bottom L4）与 `Gerber_L12.gbr`（Top L1）整张铜层未进入重建。独立内省确认：`layers` 仅含 L09、L13；`drills=0, slots=0`。策略把“异形焊盘 / polygon 宏”列为未支持特性，但本场景落到 `INTERNAL_ERROR` / `parse-error`，而非专门的未支持特性码；层丢失虽有 finding 留痕，但重建侧已不完整。
2. **钻孔层未被内核消费，导致 MISSING_VIA 系统性误报。** manifest 把 L10（NPTH）、L11（PTH）标为 `role=gerber`；`discover` 归入 gerber 组后，`classify_copper` 按 `%TF.FileFunction` 不含 `Copper` 判为非铜层跳过；`drill` 组为空，内核 `drills=0`。于是“多层闪片无钻孔命中”形态二被对每个跨层对齐闪片触发，526 条 MISSING_VIA 在钻孔输入缺失背景下属误报，**不能当作真实丢孔证据**。旁证：L11 内含 529 处钻孔闪片。
3. **Mode B 下计数检查降级不彻底。** 缺真值时，映射与归属两项标 `unverified`；但 pad_count / multi_pin_net_count / net_size_distribution 仍按 `expected=0` 对比 rebuilt N 并判 `fail`，产出 3 条 blocker 级 MISMATCH。这些失配是“缺真值”的产物，不等于板子存在等价性缺陷；检查级 fail 语义容易被误读为板子不合格。
4. **severity 下限对部分检测器未生效。** 策略 `severity_floor` 把 MISSING_VIA 列为 blocker 下限，但由 `_detect_missing_via_refs` 直接追加的 MISSING_VIA 未走 `_add_finding` 的下限填充，526 条均无 severity 字段，汇总时按 important 处理（与 `_add_finding` 路径口径不一致）。
5. **误报量级淹没真实 blocker。** 532 条中 526 条为 MISSING_VIA；两条解析层 INTERNAL_ERROR 与三条计数 MISMATCH 被淹没。复核时建议加 `--diagnostic` 查看按 code 计数表与未支持清单（本次运行 `diagnostic: false`）。
6. **包装脚本输出目录在案例之外。** `scripts/run-case.sh` 默认把产物写到 `$PCB_VERIFY_OUT` 或 `/tmp/pcb-verify/<时间戳>`，位于本案例目录之外；为遵守“只写 case-b4”约束，本次直接调用 `kernel.cli` 并显式 `--out` 到 `run/`，未走该包装脚本。
7. 其他：内核在非 git 环境会回退 commit `0000000`（本次记录为 `0328df9`）；本次运行未产生任何网络访问。

## 6. 复现命令

```bash
# 步骤①（可选，只读探测；本机 rc=3, cli-not-found）
bash <case-b4>/skill/scripts/detect-lceda.sh

# 步骤③（L0 核验；产物落到 case-b4/run）
cd <case-b4>/skill
python3 -m kernel.cli --package <case-b4>/package --out <case-b4>/run
```

## 7. 诚实边界（照 SKILL.md，不得删改）

**核验通过不等于可投产。** 本案例 verdict=`unsupported`、exit_code=3，不得据此放行。本工具能证明的仅限生产文件与原理图网表等价、焊盘归属与连通性等；回流路径连续性、平面分割与回流密度、铺铜实际填充 / 孤岛 / 间距、真实客户端 DRC（阻抗、差分、生产公差）、叠层与阻抗、SI/PI、EMC、3D 干涉、装配空间与结构禁布，仍须人工或客户端复核。

## 8. run/ 产物清单

- `run/findings.json` — 532 条 L0 finding。
- `run/verdict.json` — verdict / checks / blockers / exit_code / unsupported 汇总。
- `run/run-manifest.json` — 命令、输入哈希、耗时、峰值内存、策略版本、主机信息。
- `run/step1-detect.log`、`run/step3-kernel.log`、`run/timing.txt` — 探测与核验的原始 stdout/stderr 与计时留痕（辅助复现）。