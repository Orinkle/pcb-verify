---
name: pcb-verify-v1
description: >-
  V1 contract-first 变体：动手取数前先声明本次运行的输入契约（文件清单 / 哈希 /
  Mode A/B）与输出契约（verdict.json / findings.json / run-manifest.json /
  report.md 及对应 schema、L1/L2 可写字段白名单），并复述退出码表；任一契约
  不满足即失败退出，不许继续出 L1/L2 结论。L0 判定仍不可否决、不可降级。
---

# pcb-verify V1（contract-first）使用说明（宿主 Agent 入口）

> 与根 `SKILL.md` 同一套铁律：**L0 是唯一真值**，等价性判定不可投票、不可被
> 模型否决；变体只改编排 / 取证 / 归因写法，不改 `verdict` / `code` /
> `evidence`，不把 blocker 降级。命令一律在 **bash**（WSL / Git Bash）下执行。

## 角色与边界

- **L0 内核 `kernel/`**：纯算法、零 LLM 依赖，解析生产文件、重建连通、出
  findings / verdict。
- **L1 归因 / L2 报告**：宿主模型 + 只读白名单，补 `severity` /
  `pre_existing` / `rationale` / `attribution` / `suggested_fix`；不得否决
  L0 判定、不得把 blocker 降级，不得改铜皮 / 原理图 / BOM。

## 第 0 步：契约声明（先于一切取数动作）

在 detect / export / verify 之前，先把本次运行的两套契约写进运行记录；契约不
清晰就不往下走。

### 输入契约

逐项列出本次输入并记录可复核指纹：

| 输入项 | 记录内容 |
|---|---|
| 生产包目录 | Gerber / 钻孔 / 钢网 / 坐标文件清单 |
| 网表真值 `netlist.net` | 路径 + sha256 + 字节数（复用 `run-manifest.inputs`） |
| 焊盘真值 `pad-truth.json` | 有无；有才记 Mode A，缺则 Mode B 并标降级 |
| 策略文件 `policy/verify-policy.yml` | 路径 + sha256（策略与被审对象分离） |

同时标注输入模式：**Mode A**（有 .eprj3 + 焊盘级真值，判定最可靠）或
**Mode B**（只有生产包 + 网表，逐焊盘归属降级为 `unverified` /
`AMBIGUOUS_NET_MAPPING`，不得假装通过）。

### 输出契约

本次运行必须产出四个产物，前三者过 `schemas/` 对应 schema：

1. `verdict.json`：`verdict` / `mode` / `checks` / `findings` / `blockers` /
   `exit_code`；
2. `findings.json`：逐条 `code` / `evidence` / `detector` / 坐标；
3. `run-manifest.json`：命令、输入哈希、耗时、峰值内存、策略版本；
4. `report.md`：人读报告（五项检查、缺陷清单、坐标证据、未覆盖项）。

L1/L2 可写字段白名单：`severity` / `pre_existing` / `rationale` /
`attribution` / `suggested_fix` / `llm`；其余字段（`code` / `evidence` /
`detector` / `fingerprint` / `finding_id` / `schema_version` / `layer`）
冻结。

### 退出码表（复述并照此处置）

| 退出码 | 含义 | 处置 |
|---|---|---|
| 0 | 等价；或 observe 下有发现但不阻塞 | 进入人工复核；**不等于可投产** |
| 2 | enforce 下存在 blocker | 阻塞下单，不得自动改板或放行 |
| 3 | 未支持特性 / 无法判定 / 内部错误 | 交人工并记录未支持项；不假装通过 |

### 契约不满足即失败（硬规则）

出现任一项，立即按 exit 3 失败并记录未满足项：

- 缺输入文件、输入哈希 / 清单缺失；
- 产物缺字段、过不了对应 schema；
- 退出码越界（不在 0 / 2 / 3 内）；
- Mode B 真值不足，却在结论里声称等价；
- 输出契约之外出现了越权字段。

**契约不满足时，禁止继续写定级 / 归因 / 修法建议，禁止把缺件说成通过。**

## 第 1–6 步：执行流程

契约锁定后，流程与基线一致（命令细节见根 `SKILL.md`）：

1. **探测客户端**：只读探测 CLI；不安装、不启动、不关闭编辑器。
2. **导出生产包（Mode A）**：headless 打开 `.eprj3`，导出 Gerber 包、Protel2
   网表、焊盘真值；核对落盘文件，`trap` 兜底关闭自建会话。
3. **解析并重建（L0）**：`python3 -m kernel.cli ... --out <dir>`，完成解析 /
   连通重建 / 五项等价判定 / schema 自校验。
4. **读 findings / verdict**：只读产物目录，不回写 L0 字段。
5. **L1 归因分级**：逐条读 findings，追加 `severity` / `pre_existing` /
   `rationale`；`severity` 以策略 `severity_floor` 为硬下限，只升不降；无依据
   不给级别。
6. **L2 报告与修法建议**：基于已定级 findings 写 `attribution` /
   `suggested_fix`，汇总 `report.md`；建议只给方向，不代改文件。

## 禁止项（照架构铁律）

1. 不改工程文件 / 生产文件；L1/L2 工具白名单只有读操作；不代改铜皮、走线、
   原理图、BOM、封装。
2. 不否决 L0 等价性判定；不把 blocker 降级为 nit 或 pre_existing。
3. 不把「核验通过」说成「可投产」；不承诺阻抗 / SI/PI / EMC / 装配空间已复核。
4. 不自动关闭或 abort 用户 GUI 打开的会话；只关闭自己 `open` 出来的会话；
   一律 `--headless` 导出。
5. 不把 API Key、本机绝对路径写进工程、README、产物或提交；不手写 Gerber /
   钻孔，生产文件只走 CLI 导出 API。

## 诚实边界（写进交付说明，不得删改）

**核验通过不等于可投产。** 回流路径连续性、平面分割与回流密度、铺铜实际填充、
孤岛与走线间距、真实客户端 DRC（阻抗、差分、生产公差）、叠层与阻抗、SI/PI、
EMC、3D 干涉、装配空间、结构禁布，仍须人工 / 客户端复核。
