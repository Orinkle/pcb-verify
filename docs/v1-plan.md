# v1 制作计划（模块拆分与验收）

> 状态：v1 范围已定，等待按任务包实施。
> 依据：`docs/architecture.md` 三层架构与五条铁律；`schemas/finding.schema.json`；
> `policy/verify-policy.yml`；原型 `../verify/gerber_netlist.py`（已实跑复核）。

## 0. v1 目标

把"能跑的原型"变成"能装、能跑、能复现、能看懂"的 Agent Skill：

- 输入一个 `.eprj3` 工程（或别人给的生产包），输出 `findings.json` + `report.md`；
- L0 全确定性、零 LLM 依赖，输出严格过 schema；
- L1/L2 由宿主 Agent 扮演，只读，只许升不许降，校验器机器强制；
- 至少 3 个可运行案例（1 合法 + 2 注入缺陷），一条命令复现；
- 兼容嘉立创生态：`.eprj3` 文件夹工程 + `lceda-pro` CLI 取数。

**不在 v1**：铺铜孤岛全几何、盲埋孔、异形焊盘宏、钢网匹配、爬电距离、多厂商矩阵全量。

## 1. 三项决策（含依据）

### 决策一：等价性单点判定，投票只用于归因降噪

- 对外口径统一为：**等价性 = L0 单点确定性判定，不可投票、不可否决**；多模型交叉只用于
  `pre_existing` / `attribution` 这类"解释性"字段，且不能改 `code` / `evidence` / 判定结果。
- 依据：Anthropic 用"多个 agent 并行找 + 另一组投票"，投票过滤的是 CI 等可运行检查之外
  没有确定性裁判的意图契合、根因、回归判断（降噪手段）；我们的连通性/焊盘归属有网表与
  几何真值，投票只会把确定性换成概率。
  但 Anthropic 的 "Pre-existing" 标签与"轮次上限 + diff-only + 不重复上报"值得照搬。
- 落地：`README`、申报材料、`SKILL.md` 统一这套措辞；`agents/` 里写死"不得输出 verdict 字段"。

### 决策二：铺铜/负片做"可判定子集"，其余显式不支持

- v1 支持：`G36/G37` 区域填充、`%LPD/%LPC` 对象极性、X2 头属性
  `%TF.FilePolarity,Negative*%` 整层负片、区域内的连接/隔离判定
  （焊盘是否落在铜区内、anti-pad 是否挖开）。
- 遗留 `%IPNEG*%`：规范 §8.1 已废弃（2013），只告警跳过；命中即交上层报
  `POUR_GEOMETRY_UNSUPPORTED`，不作为可靠负片输入。整层极性来源以 `.FilePolarity` 头属性为准。
- v1 不做：孤岛识别、热焊盘几何、铜皮与走线间距、网格填充。
- 命中不支持特性时**必须报 `POUR_GEOMETRY_UNSUPPORTED` 并阻塞**，禁止静默跳过。
- 依据：Gerber 规范（Rev 2024.05）区域就是 `G36/G37` 轮廓 + `LPC` 挖孔（§4.10 / §4.9.2），
  解析可行；整层负片现行机制为 X2 `.FilePolarity`（§5.6），`%IPNEG*%` 属废弃命令（§8.1）。
  孤岛/热 relief 需要布尔几何运算，stdlib 实现成本高、收益低。先把"能不能连通"判对，比"画得像"重要。
  复核来源：`docs/research/2026-12-04-三项决策复核.md` [S3][S5]。

> **复核修订（2026-12-04）**：依联网复核（备忘 `docs/research/2026-12-04-三项决策复核.md`）：
> ① 决策二负片口径由 `%IPNEG` 改为 X2 `.FilePolarity,Negative`，遗留 IPNEG 告警并报
> `POUR_GEOMETRY_UNSUPPORTED`（规范 §8.1 废弃、§5.6 现行，[S3][S5]）；② 决策一依据句改为
> "意图契合/根因/回归无确定性裁判"的准确表述，判定结论不变；决策三维持，60 s / 1 GB 待 W8 实测。

### 决策三：294 器件官方板列为 v1 必跑项（只要求跑通与性能达标）

- 必跑：官方 `rev3-4layer`（294 器件）能完整解析、出 findings、单板 < 60 s、内存 < 1 GB。
- 不要求：该板五项判定必须全绿（它可能真有历史问题），只要求"不崩、不超时、findings 可解释"。
- 依据：提交要求"≥3 个可运行案例 + 复现命令"，6 焊盘的小板说服力不足；且规模问题越晚暴露越贵。

### 附加决策：非正交走线默认关闭

- 现实 PCB 大量使用 45° 走线与圆弧，`NON_ORTHOGONAL_TRACK` 若默认开启会把正常板全标成问题。
- 处理：保留检测器，policy 增加 `geometry.non_orthogonal.enabled`（默认 `false`），仅在显式
  开启时生效；同时新增 `ARC_TRACK` 解析（G02/G03），圆弧不按斜线处理。
- 这属于契约变更，单独 commit 并写明理由。

## 2. 模块拆分（v1）

```
pcb-verify/
  SKILL.md                 # 宿主 Agent 入口：触发条件、七步流程、禁止项、失败处理
  README.md                # 中文说明 + 目标验收表 + 3 个案例命令
  kernel/                  # L0，零 LLM，纯标准库
    __init__.py
    model.py               # Pad/Track/Via/Region/Package 数据类（唯一共享类型）
    gerber.py              # RS-274X：FS/MO/AD/AM(基础)/G36-37/LPD-LPC/IP/D01-03/G02-03
    drill.py               # Excellon：刀具 + 命中点
    geometry.py            # 点到线段/线段相交/空间网格索引/圆弧离散
    connectivity.py        # 并查集、跨层 via、区域铜判定、dangling/open/short
    equivalence.py         # 五项判定 + 逐焊盘归属 + 唯一映射
    findings.py            # finding 构造、fingerprint、ID 分配、schema 自校验
    package.py             # 生产包发现、单位换算（mm / mil / 0.01in）
    cli.py                 # python -m kernel.cli --package ... --truth ... --out ...
  schemas/
    finding.schema.json    # 已存在，不改
    verdict.schema.json    # 新增：判定结果契约
    run-manifest.schema.json # 新增：运行清单（版本/模型/命令/哈希）
  policy/verify-policy.yml # 增加 geometry.non_orthogonal.enabled
  agents/
    ranker.md  attributor.md  fixer.md
    whitelist.yaml         # 只读工具白名单 + 禁止项（机器可读）
  providers/               # 批量多厂商（v1 只做 DeepSeek + OpenAI 兼容）
    base.py  deepseek.py  openai_compat.py
  cli/pcb_verify.py        # 人类入口：verify / export / report / matrix
  eval/
    cases/*.yaml           # 变异体 → 期望 code（按 code 断言，不按"FAIL"断言）
    run_all.py             # 回归总入口
  fixtures/
    blink/                 # 从 ../verify 拷入（合法基线）
    mutants/M1..M4
  scripts/
    detect-lceda.sh  export-production.sh  run-case.sh
```

### 接口冻结（并行开发的前提）

- `model.py` 的 dataclass 字段一旦定稿，其他模块只读不改；需要变更走 PR 说明。
- `findings.py` 输出单条 dict 必须 `==` 通过 `finding.schema.json` 校验（stdlib 自实现校验器）。
- `equivalence.py` 只吃 `BuildResult`，不直接读文件；`connectivity.py` 只吃 `Package`。
- 文件所有权按任务包划分，避免多人改同一文件。

## 3. 数据流

```
.eprj3 ──lceda-pro open --headless──> session
      ──invoke export.js──> out/{Gerber_*.G*, Drill_*.DRL, pnp.csv, bom.csv, netlist.net, pad-truth.json}
      ──kernel.package.load──> Package
      ──connectivity.build──> BuildResult
      ──equivalence.check──> verdict + raw findings
      ──findings.emit──> findings.json（过 schema）
      ──L1(宿主模型)──> severity/pre_existing/rationale（过校验：不许降级）
      ──L2(宿主模型)──> attribution/suggested_fix + report.md
      ──cli exit──> enforce: blocker>0 → 2；observe → 0
```

**两种输入模式**：

- Mode A（v1 主路径）：有 `.eprj3`，用 CLI 导出生产包 + 焊盘级真值，判定最可靠。
- Mode B（实验）：只有生产包 + 网表 + 坐标文件。缺焊盘级真值时降级为"网络规模/分布"判定，
  逐焊盘归属报 `AMBIGUOUS_NET_MAPPING` 或标记 `unverified`，不得假装通过。

## 4. 兼容嘉立创生态的硬要求

| 项 | 要求 |
|---|---|
| 工程格式 | `.eprj3` 是**文件夹 + 多文件**（JSON，V3 日志格式），不是单文件；禁止假设单文件 |
| 坐标单位 | `.eprj3` 原生坐标默认 **0.01 inch**；Gerber 是 mm；客户端焊盘 API 给 mil。三套单位必须显式换算，禁止混用 |
| 旋转角 | 逆时针为正、角度制；与 pnp 的旋转角判定要按此口径 |
| CLI | `doctor` / `open --path --headless` / `session list|close --destroy` / `invoke --session --ext-uuid eda --code-file --args` / `doc api` / `doc format` / `format validate`；命令一律以本机 `--help` 为准 |
| 导出 | 生产包走 `invoke` 调 `pcb_ManufactureData.getGerberFile` 等 API；不要手写 Gerber |
| 会话 | 自己开的 session 用完必须 `session close --destroy`，避免窗口堆积 |
| 安全 | 不把 API Key 写进工程/README/commit；只读探测，不自动启动/关闭用户编辑器 |

## 5. v1 验收标准（DoD）

1. `python3 -m kernel.cli --package fixtures/blink/out --truth fixtures/blink/netlist.net --pad-truth fixtures/blink/pad-truth.json` 输出 5 项 PASS + `verdict: equivalent`，退出码 0。
2. 4 个变异体各自产出**期望 code**（M1→`OPEN_CIRCUIT`、M2→`SHORT_CIRCUIT`、M3→`MISSING_VIA`、M4→`MISSING_PAD`），不是"任意 FAIL"；M1 需重做为正交断开。
3. 所有 finding 通过 `schemas/finding.schema.json`；无 `evidence.coordinates_mm` 的记录视为失败。
4. `eval/run_all.py` 一条命令跑完所有案例并给出通过/失败表。
5. `SKILL.md` 能在新会话里按七步流程跑通 Mode A；`scripts/run-case.sh` 一条命令复现。
6. `agents/` 校验器：把 blocker 改成 nit 的 L1 输出被拒绝并报错。
7. 294 器件官方板：解析完成、出 findings、< 60 s、< 1 GB（不要求全绿）。
8. 契约变更（新增 2 个 schema + policy 字段）各自独立 commit 并写理由。
9. 每个角色按 `docs/devlog/` 协议追加六栏日志；不 push。

## 6. 任务包（给 Organizer 的拆法）

| 包 | 内容 | 依赖 | 主要文件 |
|---|---|---|---|
| W1 | 模型与解析：`model.py` + `gerber.py` + `drill.py`（含 G36/G37、LPC/FilePolarity、G02/03；遗留 IPNEG 告警标记） | 无 | kernel/model.py, gerber.py, drill.py |
| W2 | 几何与连通：`geometry.py` + `connectivity.py`（并查集、跨层、区域铜、dangling） | W1 接口 | kernel/geometry.py, connectivity.py |
| W3 | 判定与缺陷：`equivalence.py` + `findings.py` + schema 自校验 | W2 | kernel/equivalence.py, findings.py |
| W4 | 打包与入口：`package.py` + `kernel/cli.py` + `cli/pcb_verify.py` + 退出码 | W3 | kernel/package.py, cli.py；cli/ |
| W5 | 案例与回归：fixtures 迁入、M1 重做、`eval/cases` + `run_all.py` | W4 | fixtures/, eval/ |
| W6 | Skill 与脚本：`SKILL.md`、detect/export/run-case、README 验收表 | W4 | SKILL.md, scripts/, README.md |
| W7 | 评审层：`agents/*.md` + whitelist + 校验器 + providers 骨架 | W3 | agents/, providers/ |
| W8 | 规模与文档：294 板跑通、性能记录、契约变更 commit、devlog | W5 | docs/, schemas/ |

并行建议：W1 先单独跑通（其余都依赖它的接口）；W1 完成即开 W2；W2 完成开 W3 与 W7；
W3 完成开 W4；W4 完成并行开 W5、W6；W5 完成开 W8。

## 7. 风险

| 风险 | 应对 |
|---|---|
| Gerber 变体（X2 属性、宏 aperture、圆弧） | 先支持嘉立创导出格式；未知结构显式报错，不静默 |
| 焊盘与器件映射（无 pad-truth 时） | Mode B 标记 unverified，不假装 |
| 五项判定对真实板过严（机械焊盘、无网络焊盘） | 增加 `no_net` 分类并单列，不计入等价性失败 |
| 294 板性能 | 空间网格索引；按层分片；必要时降级采样并如实标注 |
| 单位换算错误 | 三套单位集中到 `package.py`，单测覆盖 mm/mil/0.01in |

## 8. 协作

- 日志：`docs/devlog/2026-12-04-<role>.md`，只追加，六栏；角色按任务包取 `kernel` / `verify` / `docs` / `provider` / `review`。
- 不 push，本地 commit；契约变更单独 commit。
- 争议以 `docs/architecture.md` 为准；本文与架构冲突时，先改架构再改代码。