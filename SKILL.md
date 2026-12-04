---
name: pcb-verify
description: >-
  面向 AI 生成 PCB 的生产包等价核验与多智能体评审入口。从发给板厂的生产文件
  （Gerber / 钻孔 / 网表 / 焊盘真值）反向重建物理网表，逐焊盘核验与原理图是否
  100% 等价；L0 出 findings / verdict，L1/L2 宿主模型只读归因、给修法建议。
  适用场景：核验 .eprj3 工程或生产包等价性、导出生产包、解读缺陷清单、复现案例。
  触发条件："PCB 核验"、"生产包等价"、"Gerber 网表核对"、"反向核验"、"跑 pcb-verify"、
  "导出嘉立创生产文件"、"pad-truth 真值"。范围：编排 L0 内核 + CLI 取数脚本；
  不替模型做等价性判定，不改工程文件。
---

# pcb-verify 使用说明（宿主 Agent 入口）

> 口径与 `docs/architecture.md`、`docs/v1-plan.md` 一致。命令一律在 **bash**
> （WSL / Git Bash）下执行：PowerShell 抓不到该 CLI 的 stdout。
> `scripts/` 路径相对仓库根目录；不要把本机绝对路径写进产物或提交。

## 角色与边界

- **L0 内核 `kernel/`**：纯算法、零 LLM 依赖，解析生产文件、重建连通、出 findings / verdict。
- **L1 归因 / L2 报告**：宿主模型 + 只读白名单，补 `severity` / `pre_existing` /
  `rationale` / `attribution` / `suggested_fix`；不得否决 L0 判定、不得把 blocker
  降级，不得改铜皮 / 原理图 / BOM。

**等价性 = L0 单点确定性判定，不可投票、不可被模型否决。** 多模型交叉只用于
`pre_existing` / 归因这类解释性字段，不能改 `code` / `evidence` / 判定结果。

## 七步流程

### ① 探测客户端（detect）

只读探测 CLI；不安装、不启动、不关闭编辑器。

```bash
bash scripts/detect-lceda.sh
```

期望输出（版本号以本机探测为准）：

```text
LCEDA_CLI=/path/to/lceda ok=true version=4.1.123.e61f456f connected=false
```

`ok=true` 即 CLI 本体可用；`connected=false` 只表示当前无桥接会话，下一步 `open`
自建会话，不阻塞导出。安装不在 PATH 时，把安装目录写入 `LCEDA_PRO_HOME` 后重试。

### ② 打开工程并导出生产包（export，Mode A）

headless 打开 `.eprj3`，invoke 导出脚本落盘 Gerber 包、Protel2 网表、焊盘真值。

```bash
bash scripts/export-production.sh fixtures/blink/blink.eprj3 /tmp/blink-export
```

期望结果：

```text
invoke: export.js dir=/tmp/blink-export/
gerber zip entries: 13
export-production: OK -> /tmp/blink-export
```

产出核对：`netlist.net`（Protel2 真值）、`pad-truth.json`（mil 坐标）、
`gerber/`（由 `gerber.zip` 解包，含 `Gerber_TopLayer.GTL`、`Drill_PTH_Through.DRL`）。
会话由脚本 `trap` 兜底关闭；跑完 `lceda session list` 确认无自己开的残留会话。

### ③ 解析并重建（verify，L0）

一条命令完成解析 / 连通重建 / 五项等价判定 / schema 自校验，产物写到 `--out`。

```bash
python3 -m kernel.cli \
  --package /tmp/blink-export \
  --truth /tmp/blink-export/netlist.net \
  --pad-truth /tmp/blink-export/pad-truth.json \
  --out /tmp/blink-run
```

基线（blink）期望输出：

```text
verdict: equivalent  (mode=observe, exit_code=0, blockers=0)
checks:
  [pass      ] pad_count: OK
  [pass      ] multi_pin_net_count: OK
  [pass      ] net_size_distribution: OK
  [pass      ] net_name_unique_mapping: OK
  [pass      ] pad_net_assignment: OK
findings: none
```

五项判定：pad 总数 / 多 pin 网络数 / 网络规模分布 / 唯一映射 / 逐盘归属。
任一项失败即出对应 blocker；解析期未支持特性映射为 UNSUPPORTED 类 finding。

### ④ 读 findings / verdict

只读产物目录，不回写 L0 字段：`verdict.json`（verdict / checks / blockers / 退出码）、
`findings.json`（`code` / `evidence` / `detector` / 坐标）、`run-manifest.json`
（命令、输入哈希、耗时、峰值内存、策略版本）。

### ⑤ L1 归因分级（宿主模型，只读，只升不降）

1. 逐条读 findings，结合生产文件 / 工程只读内容判断真问题还是历史自带；
2. 追加 `severity` / `pre_existing` / `rationale`，**不改** L0 的
   `code` / `evidence` / `detector`；
3. `severity` 以策略 `severity_floor` 为硬下限：L0 级别只能升、不能降；
4. 无依据不给级别；不得把 blocker 标成 nit / pre_existing 规避阻塞。

> 校验器在 W7 落地：把 blocker 改成 nit 的 L1 输出会被拒绝并报错。

### ⑥ L2 报告与修法建议（宿主模型，只读）

1. 基于已定级 findings 写 `attribution`（根因）与 `suggested_fix`（修法方向）；
2. 汇总人类可读 `report.md`：五项检查、缺陷清单、坐标证据、未覆盖项；
3. 建议只给方向，**不代改**铜皮、走线、原理图、BOM；改板由人决策。

### ⑦ 按退出码处置

| 退出码 | 含义 | 处置 |
|---|---|---|
| 0 | 等价；或 observe 下有发现但不阻塞 | 进入人工复核；**不等于可投产** |
| 2 | enforce 下存在 blocker | 阻塞下单，不得自动改板或放行 |
| 3 | 未支持特性 / 无法判定 / 内部错误 | 交人工并记录未支持项；不假装通过 |

退出码由内核 `verdict.exit_code` 给出，`run-case.sh` 原样透传。当前策略
`mode: observe`，积累数据后再切 `enforce`；切换属策略变更，走契约流程。

## 两种输入模式

- **Mode A（主路径）**：有 `.eprj3` + 焊盘真值，导出生产包后逐焊盘核验，最可靠。
- **Mode B（实验）**：只有生产包 + 网表、缺 pad-truth。逐焊盘归属降级为
  `unverified` / `AMBIGUOUS_NET_MAPPING`，只做网络规模 / 分布级判断，**不得假装通过**。

## 禁止项（照架构铁律）

1. 不改工程文件 / 生产文件；L1/L2 工具白名单只有读操作；不代改铜皮、走线、原理图、BOM、封装。
2. 不否决 L0 等价性判定；不把 blocker 降级为 nit 或 pre_existing。
3. 不把「核验通过」说成「可投产」；不承诺阻抗 / SI/PI / EMC / 装配空间已复核。
4. 不自动关闭或 abort 用户 GUI 打开的会话；只关闭自己 `open` 出来的会话；一律 `--headless` 导出。
5. 不把 API Key、本机绝对路径写进工程、README、产物或提交；不手写 Gerber / 钻孔，生产文件只走 CLI 导出 API。

## 失败处理表

| 情形 | 判定 | 处置 |
|---|---|---|
| CLI 未安装 / 探测不到 | 不可用，exit 3 | 给下载指引（国内 lceda.cn / 国际 easyeda.com，桌面端 v4.1.70+；浏览器版无 CLI）；不自行安装 |
| `open` 未返回 sessionId / 无可用会话 | 会话建立失败 | 重试一次；`trap` 保证已开会话被关闭；核对无残留窗口 |
| 导出缺文件：Gerber / 网表 / pad-truth 为空或不落盘 | 导出失败，非零退出 | 先核对 `--args` 的 `dir` 是否带尾斜杠（缺斜杠会让文本文件静默不落盘），再看 invoke 信封 error 段；不产出空包 |
| `invoke` 顶层 `ok:true` 但业务缺产物 | 代码跑过 ≠ 操作成功 | `ok` 只代表脚本执行完；必须核对 `value` 与磁盘落盘文件，缺件按导出失败处理 |
| 解析不支持：槽孔 G85、异形焊盘宏、未知结构 | `verdict=unsupported`，exit 3 | 报对应 `*_UNSUPPORTED` / `INTERNAL_ERROR` finding，附文件、行号、坐标；不静默跳过 |
| 缺 pad-truth（Mode B） | 真值不足 | 逐焊盘归属标 `unverified` / `AMBIGUOUS_NET_MAPPING`；只给降级结论，不假装等价 |
| 桥接版本不一致 / 环境异常 | 不可继续核验 | 提示重启客户端；持续存在则升级到匹配版本；不带着版本错配出结论 |

## 已知口径（勿改弱）

- **负片**：整层极性以 X2 头属性 `%TF.FilePolarity,Negative*%` 为准；遗留
  `%IPNEG*%`（规范 §8.1 已废弃）只告警并标记，不作为极性来源。
- **铺铜可判定子集**：G36/G37 区域、LPC 挖孔、头属性连接 / 隔离判定；孤岛、
  热焊盘 relief、铜皮间距不在 v1 范围，命中即显式报 `POUR_GEOMETRY_UNSUPPORTED`。
- **非正交走线**：检测器保留，policy 默认关闭；G02/G03 圆弧不算斜线。

## 诚实边界（写进交付说明，不得删改）

**核验通过不等于可投产。**

| 本工具能证明 | 本工具不能证明（须人工 / 客户端复核） |
|---|---|
| 生产文件与原理图网表等价 | 回流路径连续性、平面分割与回流密度 |
| 焊盘归属、连通性、跨层连接 | 铺铜实际填充、孤岛、与走线间距 |
| 贴片旋转角是否偏置 | 真实客户端 DRC（阻抗、差分、生产公差） |
| 安规爬电距离数值 | 叠层与阻抗、SI/PI、EMC |
| — | 3D 干涉、装配空间、结构禁布 |

## 参考

架构与铁律 `docs/architecture.md`；v1 范围 / 数据流 / DoD `docs/v1-plan.md`；
内核参数 `kernel/cli.py`；取数脚本 `scripts/`（detect-lceda / export-production / run-case）。
