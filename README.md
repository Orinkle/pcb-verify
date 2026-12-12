# pcb-verify

面向 AI 生成 PCB 的**生产包反向核验**：从发给板厂的生产文件（Gerber / 钻孔 / 钢网 / 坐标 / BOM）
重建真实物理网表，逐焊盘与原理图比对，在**可判定子集**内给出确定性等价结论，
再由解释层说明根因与修法。

**判定与阻断是两件事**。判定由 L0 内核给出，同一输入可复现，不依赖模型；是否阻断下单由
`policy/verify-policy.yml` 的 `mode` 决定。当前默认 `observe`——有 blocker 也只出报告、
不拦截（exit 0）；切到 `enforce` 才会以非零退出阻断。

已知边界：网表真值覆盖率不足时（如 294 板 8/719），结论是 `blocked_by_truth` 而非等价/不等价；
模型只解释、不投票、不改判定。

参赛项目：嘉立创EDA「AI驱动硬件开发工具生态热身赛」AI Agent 赛道。

#嘉立创EDA AI生态热身赛 #嘉立创EDA CLI API AI硬件开发工具生态热身赛

> `runs/` 为本地运行留痕（含真实生产包路径与逐次审核日志），**不入库**；文档里出现的 `runs/...` 路径是本地记录，仓库内并不存在。

## 当前状态

- **v1（2026-12-04）**：DoD 1–9 通过，验收口径见下方「v1 验收表（DoD）」。
- **2026-12-07 一轮**：只做测量尺——数据集登记与取数、294 板标定、盲测框架、
  内核诊断模式 / 槽孔解析 / Mode B 降级；不扩功能面。
- **2026-12-09**：取数与入口收口——`tools/jlc` 在客户端 **4.1.126** 上跑通真实导出
  （`blink.eprj3` 18 个产物、session 正常关闭）；新增六步薄 runner
  （`python3 -m cli.pcb_verify run`）与 3 个验收 case（等效 / 缺陷 / 真值不足）。
  证据：[`docs/research/pipeline-runner-2026-12-09.md`](docs/research/pipeline-runner-2026-12-09.md)、
  [`docs/research/ecosystem-alignment-2026-12-09.md`](docs/research/ecosystem-alignment-2026-12-09.md)。
- 294 板标定留痕：[`docs/official-board-findings.md`](docs/official-board-findings.md)；
  整体流程图：[`docs/diagrams/ai-pcb-flow.html`](docs/diagrams/ai-pcb-flow.html)。

## v1 模块状态

| 模块 | 路径 | v1 状态 |
|---|---|---|
| L0 确定性内核 | `kernel/` | W1–W4 完成：Gerber / 钻孔解析、几何与连通重建、五项等价判定、findings / verdict / manifest 产物、CLI 入口 |
| 取数 / 用例脚本 | `scripts/` | W6 完成：CLI 探测、生产包导出、用例一条命令入口 |
| 人类入口薄壳 | `cli/` | `verify` 透传内核、`report` 只读产物出 markdown、`run` 六步流水线（project → export → L0 → 解释 → 校验 → 报告）；解释层不参与判定 |
| 验收 case | `cases/` | 3 个：baseline（`equivalent`）、M3_missing_via（`defect`）、294_blocked_by_truth（`blocked_by_truth`）；`scripts/run-cases.sh` 一条命令出表 |
| 评审层 L1/L2 | `agents/` | W7 完成：薄提示 + 只读工具白名单 + 越权校验器（降级 / 改证据 / 输出 verdict 均拒绝） |
| 模型适配层 | `providers/` | W7 骨架：DeepSeek 优先，可插换厂商；无 Key 走 MockProvider |
| 案例与回归 | `fixtures/` `eval/` | W5 完成：1 基线 + 4 单点变异体 + `run_all.py` 一条命令出通过表 |
| 契约与策略 | `schemas/` `policy/` | finding / verdict / run-manifest 契约；阻塞级别、容差、判定开关 |

## 核心思路

板厂唯一认的是生产文件。当 Gerber 与原理图不一致时——漏件、错连、跨层断开、
贴片旋转偏置——DRC 依然全绿，板厂照样能生产，结果就是废板。

现有工具链全部从设计文件出发做**正向校验**，没有任何一环从生产文件**反向核验**。
本项目补的就是这个盲区。

分工原则：连通性、焊盘归属、网表等价有确定性真值，交给算法；
模型只负责解释为什么错、怎么改，**不负责是否错**。

## 六步流水线（一条命令）

`python3 -m cli.pcb_verify run` 把 project → export → L0 → 解释 → 校验 → 报告 串成一条链，
每一步只调既有入口，不重写判定：

```bash
# 三个 case 一起跑：equivalent / defect / blocked_by_truth 各一条
bash scripts/run-cases.sh

# 单跑一个
bash scripts/run-pipeline.sh --case cases/M3_missing_via.yaml --out out/pipeline/M3
```

产物：`report.md`（六步留痕 / 五项检查 / 缺陷与解释 / 边界）、`run.json`、`l0/`、`l1.json`、`l2.json`。
L0 出 verdict；L1 只追加 `severity` / `pre_existing` / `rationale`；L2 只追加
`attribution` / `suggested_fix`；两段都要过 `agents.validate`，越权或解释失败即该步 failed，
不会带着未校验的解释出报告。

**导出与核验分两段跑**：`lceda-pro` 只随 Windows 桌面客户端提供，而 `kernel/` 依赖 POSIX
（`resource` / `os.uname`；Windows 原生 Python 直接报 `No module named 'resource'`）。所以：

```powershell
# ① Windows 原生（仓库的 Windows 副本里）：真实导出
python -m cli.pcb_verify run --case cases/baseline.yaml --out runs/blink-export --export-only
```

```bash
# ② WSL：对 ① 的 package/ 核验（EXPORT 换成 ① 产物目录在本机的路径）
EXPORT=<①产物目录>/package
python3 -m cli.pcb_verify run \
  --package   "$EXPORT" \
  --truth     "$EXPORT/netlist.net" \
  --pad-truth "$EXPORT/pad-truth.json" \
  --out out/pipeline/blink
```

实测：① 导出 18 个产物、session 正常关闭；② 对这批产物判 `equivalent`、findings 为空。

## 一套能力，三个适配壳

引擎不变，外面套三层适配：同一份能力清单驱动 MCP / Pi / DSH 三种加载方式。
能力只在 `packages/capabilities.json` 定义一次，三个壳都从它派生——不允许哪个壳自己另写一套工具名和参数。

```
pcb-verify/
├── kernel/ cli/ tools/ eval/ tests/ schemas/ cases/ ...   引擎层（零改动）
├── pyproject.toml                可 pip install -e .，暴露 pcb-verify / pcb-verify-api
└── packages/
    ├── capabilities.json         唯一能力清单：工具名 / 参数 / 返回
    ├── mcp-pcb-verify/           通用层：Python MCP server（stdio）
    ├── pi-pcb-verify/            Pi 扩展（TypeScript）
    ├── dsh-pcb-verify/           DeepSeek Harness 插件（TypeScript）
    └── scripts/                  生成器 + 三条守卫（parity / isolation / e2e）
```

三个工具（完整参数与返回定义见 [`packages/capabilities.json`](packages/capabilities.json)）：

| 工具 | 入参 | 返回 |
|---|---|---|
| `pcb_verify_analyze` | `package_dir`（必填）、`truth_netlist`、`pad_truth`、`project_dir`、`out_dir`、`mode`、`policy`、`timeout_s` | L0 `verdict` + 6 项 checks + 四维度（anchor / net / geometry / engineering）分区状态 + `findings` |
| `pcb_verify_explain` | `findings`（finding 数组）、`policy` | `explanations`：逐条 `rationale` / `attribution` / `suggested_fix` |
| `pcb_verify_doctor` | `package_dir`（可选） | Python 版本、依赖、fixture 在场、策略文件 sha256、仓库根与 commit |

### 1. 作为 CLI

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
pcb-verify --help            # 既有入口，行为与帮助文本未变
pcb-verify-api doctor        # 新增结构化入口：stdin 收 JSON，stdout 出 JSON
```

`pcb-verify-api` 是独立入口，没有往 `pcb-verify` 的分发器里塞子命令——既有 CLI 一行不用改。
三个子命令 `analyze` / `explain` / `doctor` 都按 stdin-json-v1 传参：

```bash
printf '%s' '{"package_dir":"fixtures/blink/out","truth_netlist":"fixtures/blink/out/netlist.net","pad_truth":"fixtures/blink/pad-truth.json"}' \
  | pcb-verify-api analyze
```

### 2. 作为 MCP server

```bash
pip install -e packages/mcp-pcb-verify     # 或者直接 python3 -m pcb_verify_mcp
```

MCP 客户端配置（stdio，换行分隔 JSON-RPC 2.0）：

```json
{"mcpServers": {"pcb-verify": {"command": "pcb-verify-mcp"}}}
```

服务端支持 `initialize` / `tools/list` / `tools/call` / `ping`；工具名与 `inputSchema` 直接读
`capabilities.json`，服务端内没有第二份字面量。引擎调用优先进程内 `from cli.api import dispatch`，
import 失败回落子进程 `pcb-verify-api`。

### 3. 作为 Pi 扩展

```bash
cp -r packages/pi-pcb-verify ~/.pi/agent/extensions/
# 回到 pi 里执行 /reload 生效
```

仓库根不是 Pi 包，`pi install` 要指向子目录 `packages/pi-pcb-verify`，不要指向仓库根。

### 4. 作为 DSH 插件

```bash
dsh plugin --profile web add ./packages/dsh-pcb-verify
```

`package.json` 的 `dsh.bundle` 指向 `./src/index.ts`。DSH 仍是 Developer Preview，
注册面（`ctx.tools.register`）集中在 `src/register.ts` 这一层薄适配里，宿主 API 变动只改那一处。

### 已验证到什么程度

| 项 | 状态 |
|---|---|
| 五项 Python 基线（336 / 119 / 6-6 / 4-0-1 / 5-0-0） | 实跑 |
| `pip install -e .`、两条 console script、仓库外 cwd 调用 | 实跑 |
| MCP stdio 握手（initialize → tools/list → tools/call） | 实跑，工具数 3 |
| MCP 进程内调用 / 子进程回落两条路径 | 实跑 |
| 两壳 catalog 与 `capabilities.json` 一致性、隔离守卫、stub 端到端 | 实跑 |
| TypeScript 语法与类型（`--experimental-strip-types --check` + `tsc --noEmit`） | 实跑 |
| Pi / DSH 真机加载 | **未验证**——本机 `pi` / `dsh` 二进制不在 PATH |

隔离约束：`packages/pi-pcb-verify/**` 与 `packages/dsh-pcb-verify/**` 不得 import 引擎模块，
只能子进程调 `pcb-verify-api`。`packages/scripts/check-isolation.mjs` 是守卫，命中即失败。

已知局限：纯 wheel（非 editable）安装不自包含——引擎按模块位置向上找 `policy/` 与 `schemas/`，
而 wheel 会把这些数据装到 `.data/data/` 前缀，路径错位。当前受支持的部署方式是仓库内
`pip install -e .`。`pcb-verify-api doctor` 会报 `policy.exists` 与 `engine.repo_root`，
错位时一眼可见。

## 三条命令验收

> 命令在 bash（WSL / Git Bash）下执行；仓库内不写任何本机绝对路径。

### 1. 基线（合法 blink 工程，期望等价）

```bash
python3 -m kernel.cli \
  --package fixtures/blink/out \
  --truth fixtures/blink/out/netlist.net \
  --pad-truth fixtures/blink/pad-truth.json \
  --out /tmp/run-base
```

期望：`verdict: equivalent`、`exit_code=0`、五项检查全 PASS、`findings: none`。

### 2. 变异体（注入缺陷，按 code 断言）

```bash
bash scripts/run-case.sh fixtures/mutants/M1_open_circuit
```

四个变异体目录：`M1_open_circuit`、`M2_short`、`M3_missing_via`、`M4_missing_pad`；
期望命中 code 分别为 `OPEN_CIRCUIT`、`SHORT_CIRCUIT`、`MISSING_VIA`、`MISSING_PAD`。
断言按 code 比对，不按「任意 FAIL」比对；全量回归见 `python3 eval/run_all.py`。

### 3. 官方板（294 器件四层板，只要求跑通与性能达标）

官方板工程与产物在仓库外，目录通过环境变量 `PCB_VERIFY_OFFICIAL` 传入，
仓库与提交中不出现本机路径：

```bash
: "${PCB_VERIFY_OFFICIAL:?请先设置官方板生产包目录，例如 export PCB_VERIFY_OFFICIAL=/path/to/rev3-4layer-out}"

python3 -m kernel.cli \
  --package "$PCB_VERIFY_OFFICIAL" \
  --truth "$PCB_VERIFY_OFFICIAL/netlist.net" \
  --pad-truth "$PCB_VERIFY_OFFICIAL/pad-truth.json" \
  --out /tmp/run-official
```

期望：解析完成、产出 findings；单板 < 60 s、峰值内存 < 1 GB；**不要求五项全绿**
（官方参考板 DRC 未清零，历史问题如实留痕）。

## 数据集与复现

样本清单（来源、许可证、层数 / 器件数、文件清单、真值来源、可得性）：
[`docs/dataset.md`](docs/dataset.md)；取数脚本：
[`scripts/fetch-dataset.sh`](scripts/fetch-dataset.sh)（`--list` / `--only` / `--verify` / `--cache`）。

最短可用命令（列出全部样本与可得性，不下载）：

```bash
bash scripts/fetch-dataset.sh --list
```

## 盲测

盲测协议（盲包目录结构、盲键 schema、评分维度、隔离边界、反泄漏清单）：
[`docs/blind-test.md`](docs/blind-test.md)；去标识化工具：
[`eval/blind/sanitize.py`](eval/blind/sanitize.py)；评分器 `eval/blind/score.py`，
必须以模块方式调用（`python3 -m eval.blind.score`）。

最短可用命令：

```bash
# 生成盲包与盲键
python3 eval/blind/sanitize.py --source <包> --out <目录> --clean

# 对被测方产物评分
python3 -m eval.blind.score --findings <run> --key <key.json>
```

## 取数与适配

JLCEDA 客户端 CLI 的适配层在 [`tools/jlc/`](tools/jlc/)；命令族、JSON 信封契约、
`.eprj3` 目录结构与 Windows 侧调用写法见
[`docs/research/jlc-cli.md`](docs/research/jlc-cli.md)。真实 `lceda-pro` 需安装桌面客户端
v4.1.70+ 并暴露 CLI；已在 **4.1.126** 上跑通：`blink.eprj3` 导出 18 个产物
（netlist / BOM / Gerber 9 层 + 2 DRL / PNP / pad-truth），`session close --destroy` 正常，
产物落盘且非空。两次导出的 netlist / pad-truth / BOM / PNP 哈希稳定，Gerber 与钻孔只有
G04 时间戳与未使用光圈的差异（几何一致）。全链路证据见
[`docs/research/ecosystem-alignment-2026-12-09.md`](docs/research/ecosystem-alignment-2026-12-09.md)，
流水线与 case 实测见
[`docs/research/pipeline-runner-2026-12-09.md`](docs/research/pipeline-runner-2026-12-09.md)。

> 口径：WSL 内探测到的 `cli-not-found` 只是环境记录（CLI 是 Windows 桌面客户端），
> 不作链路结论；核验侧 `kernel/` 依赖 POSIX 标准库，Windows 原生跑不了 L0 ——
> 因此导出与核验按上节分两段跑，别把两段当成一条命令的失败。

## 命中编排变体

L1/L2 编排层提供 v0–v4 五个变体与确定性路由：[`skills/`](skills/)（router 见
`skills/router.py`）；离线契约评测器在 `eval/skill/`。变体隔离盲测对比报告见
[`docs/blind-variants-report.md`](docs/blind-variants-report.md)。注意：E04 / E05
为确定性模拟 agent 的契约符合性测试，不是模型评测；结论与口径声明见
[`docs/2026-12-07-optimization-dod.md`](docs/2026-12-07-optimization-dod.md) §5。

## v1 验收表（DoD）

| # | 验收条目 | 对应命令 / 文件 |
|---|---|---|
| 1 | 基线五项 PASS + `verdict: equivalent`，退出码 0 | 见「基线」命令；产物 `/tmp/run-base/verdict.json` |
| 2 | 4 个变异体各命中期望 code（M1 `OPEN_CIRCUIT`、M2 `SHORT_CIRCUIT`、M3 `MISSING_VIA`、M4 `MISSING_PAD`），不按「任意 FAIL」断言 | `python3 eval/run_all.py`；单例 `bash scripts/run-case.sh <case>` |
| 3 | 所有 finding 通过 `finding.schema.json`；缺 `evidence.coordinates_mm` 视为失败 | `kernel/findings.py` 自校验；`schemas/finding.schema.json` |
| 4 | 一条命令跑完所有案例并给出通过 / 失败表 | `python3 eval/run_all.py` |
| 5 | `SKILL.md` 七步流程可跑通 Mode A；`run-case.sh` 一条命令复现 | `SKILL.md`；`scripts/run-case.sh`；`scripts/export-production.sh` |
| 6 | 把 blocker 改成 nit 的 L1 输出被校验器拒绝并报错 | `agents/` 校验器（W7） |
| 7 | 294 器件官方板解析完成、出 findings、< 60 s、< 1 GB（不要求全绿） | 见「官方板」命令；耗时 / 内存见 `run-manifest.json` |
| 8 | 契约变更（新增 schema / policy 字段）各自独立 commit 并写明理由 | `schemas/`、`policy/` 提交记录 |
| 9 | 每个角色按 devlog 协议追加六栏日志；不 push | `docs/devlog/` |

## 判定口径

- **等价性 = L0 单点确定性判定**，不可投票、不可被模型否决；多模型交叉只用于
  `pre_existing` / 归因这类解释性字段，不能改 `code` / `evidence` / 判定结果。
- **负片**：整层极性以 X2 头属性 `%TF.FilePolarity,Negative*%` 为准；遗留
  `%IPNEG*%`（规范 §8.1 已废弃）只告警跳过，不作为极性来源。
- **铺铜可判定子集**：G36/G37 区域、LPC 挖孔、头属性连接 / 隔离判定；孤岛、
  热焊盘 relief、铜皮间距不在 v1 范围，命中即显式报 `POUR_GEOMETRY_UNSUPPORTED`，
  不静默跳过。
- **Mode B**（只有生产包 + 网表、缺 pad-truth）：逐焊盘归属降级 `unverified` /
  `AMBIGUOUS_NET_MAPPING`，只给网络规模 / 分布级结论，不假装等价。
- 非正交走线检测器保留，policy 默认关闭；G02/G03 圆弧不算斜线。

## 诚实边界

**核验通过不等于可投产。** 回流路径连续性、铺铜实际填充与孤岛、阻抗、SI/PI、EMC、
3D 干涉、装配空间、结构禁布仍须人工与客户端复核。

| 本工具 v1 能证明 | v1 不能证明（须人工 / 客户端复核，或属后续版本） |
|---|---|
| 生产文件与原理图网表等价 | 回流路径连续性、平面分割与回流密度 |
| 焊盘归属、连通性、跨层连接 | 铺铜实际填充、孤岛、与走线间距 |
| 钻孔/过孔与铜层闪片是否对应 | 真实客户端 DRC（阻抗、差分、生产公差） |
| 无网络焊盘单列数量（不计入等价性） | 叠层与阻抗、SI/PI、EMC |
| — | 贴片旋转角偏置、安规爬电距离（v1 未实现，见 `policy.unsupported`） |
| — | 3D 干涉、装配空间、结构禁布 |

> 注意：架构文档 §5 的能力矩阵是**目标态**；v1 实际只覆盖上表左列，
> 旋转角与爬电距离等仍在 `policy/verify-policy.yml` 的 `unsupported` 清单里，
> 命中即显式报未支持，不冒称已证明。

## 已知限制

- 294 板 precision 0.000，7 条全为待定，只能当回归基线。
- 294 板 pad-truth 仍是历史 719/8 截断样本，未用 CLI 重导；因此其结论只能到
  `blocked_by_truth`，不能当板级缺陷结论。
- Ucamco 等公开样本无网表，只能做解析/干净板误报测试。
- Gerber 形式的钻孔图（X2/X3 `%TF.FileFunction,Plated/NonPlated`）暂不支持，只认 `Drill_*.DRL`。
- `kernel/` 依赖 POSIX 标准库（`resource` / `os.uname`），Windows 原生 Python 只能跑导出
  （`--export-only`），核验须在 WSL 侧对导出的生产包复跑。
- 解释层默认走离线规则表；`--explain model` 接真实厂商**未联调**（无 Key），只过了
  `MockProvider` 单测。

## License

MIT，见 [LICENSE](LICENSE)。
