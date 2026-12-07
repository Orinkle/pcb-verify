# 294 官方板 findings 标定报告（历史 17 条 / 历史 13 条 / 当前 7 条）

> 角色：verify（测量尺标定）。日期：2026-12-07（Asia/Shanghai）。本文件只做缺陷真伪标定；
> 取数与导出实测见 `docs/official-board.md`（W8 记录，互相引用，不改写对方）。
> 三档口径并存：归档 17 条是旧内核历史结果，历史 13 条是 HEAD `9684e93` 复跑结果，
> 当前 7 条是 HEAD `c74a062` + `--diagnostic` 复跑结果；precision 分别计算，不混分母。

## 1. 方法与环境

- **生产包**（仓库外，只读）：`official/rev3-4layer-out/`。包内铜层 / 钻孔在 `gerber/`
  子目录；`netlist.net`、`pad-truth.json` 在包根。参与文件：铜层
  `Gerber_TopLayer.GTL` / `Gerber_BottomLayer.GBL` / `Gerber_InnerLayer1.G1` /
  `Gerber_InnerLayer2.G2`；钻孔 `Drill_PTH_Through.DRL` / `Drill_PTH_Through_Via.DRL` /
  `Drill_NPTH_Through.DRL`；`netlist.net`（Protel2，74 网络 / 687 引脚）；
  `pad-truth.json`（padCount 719，仅 8 条样本坐标）；`pnp.csv`（295 件 / 719 引脚）。
- **当前 7 条复跑命令**（HEAD `c74a062`，Python 3.14.4，仅标准库，Mode A / observe）：

  ```bash
  python3 -m kernel.cli --package .../rev3-4layer-out \
      --truth .../rev3-4layer-out/netlist.net \
      --pad-truth .../rev3-4layer-out/pad-truth.json \
      --out out/calib-294-7 --diagnostic
  ```

  manifest 实测：policy 1.1.3，exit 0，verdict `not_equivalent`，7 条 findings，
  blockers 3，`unsupported=[]`，耗时 18.17s / peak RSS 52.61MB；manifest notes 留痕
  `NPTH 机械孔 2 颗（无铜，不计未匹配钻孔）`。产物 `out/calib-294-7/`。
- **历史 13 条复跑命令**（HEAD `9684e93`，Python 3.14.4，仅标准库，Mode A / observe）：

  ```bash
  python3 -m kernel.cli --package .../rev3-4layer-out \
      --truth .../rev3-4layer-out/netlist.net \
      --pad-truth .../rev3-4layer-out/pad-truth.json \
      --out out/calib-294-final --diagnostic
  ```

  manifest 实测：policy 1.1.3，exit 0，verdict `not_equivalent`，13 条 findings，
  `unsupported=[]`，`DRILL_FEATURE_UNSUPPORTED=0`，耗时 17.82s / peak RSS 52.5MB。
- **归档 17 条**：`out/eval/official_rev3/findings.json`，manifest 记录产出 commit
  `7a36610`（旧内核，G85 遇错中断整文件解析）。
- **判定口径**：TP=几何/网表事实支持「确实缺孔/缺盘/断网/悬空」；FP=证明这里本该如此
  （封装叠层、机械盘、无网络盘等）；待定=证据不足或需设计意图。坐标 mm、3 位小数；
  证据路径相对生产包根目录。取证脚本在 `out/probe/`（gitignore，不入库）。

## 2. 末版 7 条逐条标定（当前口径，HEAD `c74a062`）

| id | code | 位置 / 涉及网络 | 判定 | 依据（一句话 + 取证） |
|---|---|---|---|---|
| F000001 | DANGLING_TRACK | TopLayer (46.010, -30.280) | 待定 | `GTL:5639` 短桩 w=0.254mm，(46.010,-30.280)→(46.010,-30.539)；邻近长圆盘 (46.010,-29.532) D30/O 0.27×1.5 `GTL:6428`，中心距 0.747mm；下方平行走线 `GTL:5284-5285` y=-30.572，垂距 0.033mm；0.02mm 内无盘/孔/走线相接。桩端既未确认落盘，也不能排除长圆盘边缘贴合未被吸附；缺网络归属定论 |
| F000002 | DANGLING_TRACK | TopLayer (46.010, -30.539) | 待定 | 同 F000001 走线另一端（`GTL:5639` 终点）；边缘贴合嫌疑与真实悬空均未能排除，同 F000001 |
| F000003 | DANGLING_TRACK | TopLayer (53.257, -31.532) | 待定 | `GTL:5675` 短桩 w=0.254mm；左盘 (52.510,-31.532) D29/O 1.5×0.27 `GTL:6415`，中心距 0.747mm；边缘贴合嫌疑与真实悬空均未能排除 |
| F000004 | DANGLING_TRACK | TopLayer (53.516, -31.532) | 待定 | 同 F000003 走线另一端；右盘/孔 (54.510,-31.582) D37/C 0.521 `GTL:6598`，中心距 0.995mm，PTH DRL 同点；同 F000003 |
| F000005 | MULTI_PIN_NET_COUNT_MISMATCH | 多引脚网络 74 / 重建 76 | 待定 | 真值 74 个多引脚网络，重建 76 个多引脚组；单层小组成员存在跨盘远距配对：G17 `(45.860,-43.015)`–`(54.181,-45.720)`、G24 `(49.009,-39.318)`–`(49.010,-38.032)`、G39 `(52.510,-35.532)`–`(53.475,-38.569)`、G76 `(52.510,-36.532)`–`(55.237,-38.307)`、G78/G79 三颗 Top 盘分组。多出的 2 组更像连通/分组假象；缺逐盘网络真值，无法排除真实拆网，也不能据此判板级缺陷 |
| F000006 | NET_SIZE_DISTRIBUTION_MISMATCH | 网络 74 / 重建 106 组 | 待定 | 分布首尾不符（最大 38→36、次大 19→18），尾部多出 1 点组与 1 个 0 点组；聚合偏差可追溯到铺铜连通、长圆盘吸附等检测器侧缺口；缺逐盘网络真值，无法排除真实断网 |
| F000007 | PAD_COUNT_MISMATCH | 焊盘 687 / 重建 727 | 待定 | 真值侧 687（网表引脚）；重建 727；旁证口径：pnp 719 引脚、pad-truth padCount 719、GTS 闪片 719。重建侧把未匹配钻孔的 PTH 多层闪片重复计入；无完整焊盘坐标真值，不能判为板上缺盘。687 vs 719 的 32 个引脚口径差待对账 |

### 当前 precision（7 条口径）

- 计数：**TP=0，FP=0，待定=7**（待定不计入分母）。
- precision = TP/(TP+FP) = 0/0，可判定样本（TP+FP）为空；按回归基线口径记 **0.000**。
- 本轮 7 条中没有一条被几何/网表事实证实为真实板级缺陷；4 条悬空与 3 条聚合项
  均需补焊盘级 / 逐盘网络真值后复核。
- **当前 precision 仍为 0.000，不能当卖点，只作回归基线。**

### 按 code 分布（当前 7 条）

| code | 条数 | TP | FP | 待定 |
|---|---:|---:|---:|---:|
| DANGLING_TRACK | 4 | 0 | 0 | 4 |
| MULTI_PIN_NET_COUNT_MISMATCH | 1 | 0 | 0 | 1 |
| NET_SIZE_DISTRIBUTION_MISMATCH | 1 | 0 | 0 | 1 |
| PAD_COUNT_MISMATCH | 1 | 0 | 0 | 1 |
| **合计** | **7** | **0** | **0** | **7** |

## 3. 历史 13 条逐条标定（HEAD `9684e93`，保留备查）

| id | code | 坐标 (mm) | 判定 | 证据（文件:行 / 邻近图元） | 说明 |
|---|---|---|---|---|---|
| F000001 | DANGLING_TRACK | (46.010, -30.280) | 待定 | `GTL:5639` 短桩 w=0.254mm，(46.010,-30.280)→(46.010,-30.539)；邻近长圆盘 (46.010,-29.532) D30/O 0.27×1.5 `GTL:6428`，中心距 0.747mm；下方平行走线 `GTL:5284-5285` y=-30.572，垂距 0.033mm；0.02mm 内无盘/孔/走线相接 | 桩端既未确认落盘，也不能排除长圆盘边缘贴合未被吸附；缺网络归属定论 |
| F000002 | DANGLING_TRACK | (46.010, -30.539) | 待定 | 同 F000001 走线另一端（`GTL:5639` 终点） | 同 F000001 |
| F000003 | DANGLING_TRACK | (53.257, -31.532) | 待定 | `GTL:5675` 短桩 w=0.254mm；左盘 (52.510,-31.532) D29/O 1.5×0.27 `GTL:6415`，中心距 0.747mm | 边缘贴合嫌疑与真实悬空均未能排除 |
| F000004 | DANGLING_TRACK | (53.516, -31.532) | 待定 | 同 F000003 走线另一端；右盘/孔 (54.510,-31.582) D37/C 0.521 `GTL:6598`，中心距 0.995mm，PTH DRL 同点 | 同 F000003 |
| F000005 | DRILL_HIT_UNMATCHED | (45.370, -44.085) | FP | `Drill_NPTH_Through.DRL:13`，文件头 `;TYPE=NON_PLATED`，T01 0.70002mm；四层铜层同点 0.35mm 内无任何闪片 | 非镀机械安装孔，设计上不镀铜、无铜皮，未匹配闪片属正常；检测器应把 NPTH 排除出该判定 |
| F000006 | DRILL_HIT_UNMATCHED | (51.150, -44.085) | FP | `Drill_NPTH_Through.DRL:14`，同上，T01 0.70002mm | 同 F000005 |
| F000007 | MISSING_VIA | (43.935, -43.565) | FP | 槽孔 `PTH DRL:398` (43.935,-43.215)→(43.935,-43.915)，dia 0.6；四层闪片 O 1.1×1.9：`GBL:6378` / `G1:11140` / `G2:11819` / `GTL:5785`；闪片到槽段距离 0.000mm | J1（USB-C 16PIN 卧贴，`pnp.csv`）外壳固定槽，属连接器正常结构。检测器缺口：形态二只比对圆孔命中，Slot 对象未纳入钻-盘对齐，故仍误报 |
| F000008 | MISSING_VIA | (43.935, -47.765) | FP | 槽孔 `PTH DRL:400`；四层闪片 O 1.2×1.6：`GBL:6381` / `G1:11143` / `G2:11822` / `GTL:5788`；到槽段距离 0.000mm | 同 F000007 |
| F000009 | MISSING_VIA | (52.585, -43.565) | FP | 槽孔 `PTH DRL:399`；四层闪片 O 1.1×1.9：`GBL:6379` / `G1:11141` / `G2:11820` / `GTL:5786`；到槽段距离 0.000mm | 同 F000007 |
| F000010 | MISSING_VIA | (52.585, -47.765) | FP | 槽孔 `PTH DRL:401`；四层闪片 O 1.2×1.6：`GBL:6382` / `G1:11144` / `G2:11823` / `GTL:5789`；到槽段距离 0.000mm | 同 F000007 |
| F000011 | MULTI_PIN_NET_COUNT_MISMATCH | 74 / 76 | 待定 | 真值 74 个多引脚网络，重建 76 个多引脚组；单层小组成员存在跨盘远距配对：G17 `(45.860,-43.015)`–`(54.181,-45.720)`、G24 `(49.009,-39.318)`–`(49.010,-38.032)`、G39 `(52.510,-35.532)`–`(53.475,-38.569)`、G76 `(52.510,-36.532)`–`(55.237,-38.307)`、G78/G79 三颗 Top 盘分组 | 多出的 2 组更像连通/分组假象（与悬空、铺铜连通缺口同源）；缺逐盘网络真值，无法排除真实拆网，也不能据此判板级缺陷 |
| F000012 | NET_SIZE_DISTRIBUTION_MISMATCH | — | 待定 | 真值 74 网络；当前重建 106 组，分布首尾不符（最大 38→36、次大 19→18），尾部多出 1 点组与 1 个 0 点组 | 聚合项，偏差可追溯到钻孔/槽孔匹配、铺铜连通与长圆盘吸附等检测器侧缺口；缺逐盘网络真值，无法排除真实断网 |
| F000013 | PAD_COUNT_MISMATCH | 687 / 727 | 待定 | 真值侧 687（网表引脚）；重建 727；旁证口径：pnp 719 引脚、pad-truth padCount 719、GTS 闪片 719 | 重建侧把未匹配钻孔的 PTH 多层闪片重复计入；无完整焊盘坐标真值，不能判为板上缺盘。687 vs 719 的 32 个引脚口径差待对账 |

### 历史 precision（13 条口径）

- 计数：**TP=0，FP=6，待定=7**（待定不计入分母）。
- precision = TP/(TP+FP) = 0/6 = **0.000**。
- 本轮 13 条中没有一条被几何/网表事实证实为真实板级缺陷；6 条 FP 是检测器对机械孔、
  连接器外壳槽的匹配缺口，7 条待定需补真值后复核。

### 按 code 分布（历史 13 条）

| code | 条数 | TP | FP | 待定 |
|---|---:|---:|---:|---:|
| DANGLING_TRACK | 4 | 0 | 0 | 4 |
| DRILL_HIT_UNMATCHED | 2 | 0 | 2 | 0 |
| MISSING_VIA | 4 | 0 | 4 | 0 |
| MULTI_PIN_NET_COUNT_MISMATCH | 1 | 0 | 0 | 1 |
| NET_SIZE_DISTRIBUTION_MISMATCH | 1 | 0 | 0 | 1 |
| PAD_COUNT_MISMATCH | 1 | 0 | 0 | 1 |
| **合计** | **13** | **0** | **6** | **7** |

## 4. 归档 17 条历史标定（历史口径，保留备查）

历史计数：TP=0，FP=11，待定=6；precision = 0/11 = **0.000**（若把
`DRILL_FEATURE_UNSUPPORTED` 能力留痕剔出缺陷分母：0/10 = **0.000**）。证据沿用 §3，
下表只给历史判定与历史去向。

| 归档 id | code | 坐标 (mm) | 历史判定 | 历史去向 |
|---|---|---|---|---|
| F000001 | DANGLING_TRACK | (46.010, -30.280) | 待定 | → 历史 13 条 F000001 |
| F000002 | DANGLING_TRACK | (46.010, -30.539) | 待定 | → 历史 13 条 F000002 |
| F000003 | DANGLING_TRACK | (53.257, -31.532) | 待定 | → 历史 13 条 F000003 |
| F000004 | DANGLING_TRACK | (53.516, -31.532) | 待定 | → 历史 13 条 F000004 |
| F000005 | DRILL_FEATURE_UNSUPPORTED | (43.935, -43.215) | FP（能力留痕） | **消失**（见 §5） |
| F000006 | DRILL_HIT_UNMATCHED | (45.370, -44.085) | FP | → 历史 13 条 F000005 |
| F000007 | DRILL_HIT_UNMATCHED | (51.150, -44.085) | FP | → 历史 13 条 F000006 |
| F000008 | MISSING_VIA | (43.935, -43.565) | FP | → 历史 13 条 F000007 |
| F000009 | MISSING_VIA | (43.935, -47.765) | FP | → 历史 13 条 F000008 |
| F000010 | MISSING_VIA | (52.585, -43.565) | FP | → 历史 13 条 F000009 |
| F000011 | MISSING_VIA | (52.585, -47.765) | FP | → 历史 13 条 F000010 |
| F000012 | MISSING_VIA | (93.726, -33.020) | FP | **消失**（见 §5） |
| F000013 | MISSING_VIA | (93.726, -35.560) | FP | **消失**（见 §5） |
| F000014 | MISSING_VIA | (93.726, -38.100) | FP | **消失**（见 §5） |
| F000015 | MISSING_VIA | (93.726, -40.640) | FP | **消失**（见 §5） |
| F000016 | NET_SIZE_DISTRIBUTION_MISMATCH | — | 待定 | → 历史 13 条 F000012 |
| F000017 | PAD_COUNT_MISMATCH | 687 / 743 | 待定 | → 历史 13 条 F000013 |

## 5. 17→13 映射与消失原因（保留原记录）

实测：归档 17 条中 **5 条消失**、**1 条新增**、12 条延续到历史 13 条（17 − 5 + 1 = 13）。

| 归档 id | 消失 / 新增 | 原因（提交链） |
|---|---|---|
| F000005 DRILL_FEATURE_UNSUPPORTED | 消失 | G85 直线槽已解析为 `Slot`（`b330c23`）；policy 1.1.3（`acf8695`）把直线槽移出 unsupported 清单；历史 13 条 `unsupported=[]`，诊断计数 `DRILL_FEATURE_UNSUPPORTED=0` |
| F000012–15 MISSING_VIA（J2.1–4） | 消失 | 槽孔解析不再中断整文件，`Drill_PTH_Through.DRL` 的 T03 四孔正常入表并与 J2 四层闪片匹配：`DRL:403`（3V3）、`:404`（SWDIO）、`:405`（SWCLK）、`:406`（GND） |
| 历史 13 条 F000011 MULTI_PIN_NET_COUNT_MISMATCH | 新增 | 聚合偏差在历史 13 条单独成码（旧版并入网络分布/计数提示）；真值 74、重建 76，判定待定 |

> 与任务提示「4 条消失」的口径差异：实测消失 5 条（1 条能力留痕 + 4 条 J2 通孔），
> 以本次复跑与源码证据为准。

## 6. 13→7 演变账（commit `8b2549e`：槽孔纳入缺孔对齐 + NPTH 不计未匹配钻孔）

### 6.1 三档总览

| 阶段 | 产出 HEAD | 条数 | 构成 |
|---|---|---:|---|
| 首版归档 | `7a36610` | 17 | DANGLING_TRACK 4 / MISSING_VIA 8 / DRILL_HIT_UNMATCHED 2 / DRILL_FEATURE_UNSUPPORTED 1 / NET_SIZE_DISTRIBUTION_MISMATCH 1 / PAD_COUNT_MISMATCH 1 |
| 历史 13 条 | `9684e93` | 13 | DANGLING_TRACK 4 / DRILL_HIT_UNMATCHED 2 / MISSING_VIA 4 / MULTI_PIN_NET_COUNT_MISMATCH 1 / NET_SIZE_DISTRIBUTION_MISMATCH 1 / PAD_COUNT_MISMATCH 1 |
| 当前 7 条 | `c74a062`（含 `8b2549e`） | 7 | DANGLING_TRACK 4 / MULTI_PIN_NET_COUNT_MISMATCH 1 / NET_SIZE_DISTRIBUTION_MISMATCH 1 / PAD_COUNT_MISMATCH 1 |

### 6.2 13→7 消失的 6 条及对应修复

历史 13 条中 **6 条消失**，全部由 commit `8b2549e` 的两项口径修复消除；其余 7 条
（4 条悬空 + 3 条聚合项）逐条延续到当前 7 条。

| 旧 13 条 id | code | 位置 (mm) | 消失原因（`8b2549e`） |
|---|---|---|---|
| F000007 | MISSING_VIA | (43.935, -43.565) | 修复项①槽孔纳入缺孔对齐：`_at_drill` 纳入 `Package.slots` 胶囊判定（点到槽段距离 ≤ snap 即算有孔）；J1 USB-C 外壳固定槽 `PTH DRL:398` 上的四层闪片命中槽段，不再误报缺孔 |
| F000008 | MISSING_VIA | (43.935, -47.765) | 同①，槽孔 `PTH DRL:400` 上四层闪片命中槽段 |
| F000009 | MISSING_VIA | (52.585, -43.565) | 同①，槽孔 `PTH DRL:399` 上四层闪片命中槽段 |
| F000010 | MISSING_VIA | (52.585, -47.765) | 同①，槽孔 `PTH DRL:401` 上四层闪片命中槽段 |
| F000005 | DRILL_HIT_UNMATCHED | (45.370, -44.085) | 修复项②NPTH 不计未匹配钻孔：drill 识别 `;TYPE=NON_PLATED/NPTH` 文件级标记，`Via.plated=False`，该判定跳过 NPTH；数量/文件写入 `Package.metadata`（`npth_drills`）并经 CLI 进 manifest notes，不静默丢弃 |
| F000006 | DRILL_HIT_UNMATCHED | (51.150, -44.085) | 同②，第二颗 NPTH 机械安装孔 |

### 6.3 延续映射（旧 13 条 → 当前 7 条）

| 旧 13 条 id | 当前 7 条 id | code | 判定 |
|---|---|---|---|
| F000001 | F000001 | DANGLING_TRACK | 待定 |
| F000002 | F000002 | DANGLING_TRACK | 待定 |
| F000003 | F000003 | DANGLING_TRACK | 待定 |
| F000004 | F000004 | DANGLING_TRACK | 待定 |
| F000011 | F000005 | MULTI_PIN_NET_COUNT_MISMATCH | 待定 |
| F000012 | F000006 | NET_SIZE_DISTRIBUTION_MISMATCH | 待定 |
| F000013 | F000007 | PAD_COUNT_MISMATCH | 待定 |

## 7. 待定项要什么证据才能定

- **4 条 DANGLING_TRACK（当前 F000001–000004，同历史 13 条 F000001–000004）**：
  1. 相邻焊盘 / 走线所属网络的原理图归属（netlist 只有引脚-网络，无坐标）；
  2. PCB 工程内 padNet 坐标（`.epcb2`，不在生产包内）；
  3. 嘉立创导出 DRC 报告；
  4. 确认短桩端点应落到哪颗盘/孔，或本就是测试桩 / 余量铜。
- **3 条聚合项（当前 F000005 / 000006 / 000007，同历史 13 条 F000011 / 000012 / 000013）**：
  1. 完整焊盘级坐标真值（当前 pad-truth.json 仅 8 条样本）；
  2. 逐盘网络归属对账；
  3. 网表 687 与 pnp 719 相差 32 个引脚的清单（无网络 / 机械盘口径）；
  4. 钻孔与槽孔匹配缺口修复后重跑聚合项，再判是否存在真实断网 / 缺盘 / 拆网。

## 8. 检测器侧待修（记录给后续迭代，本次未改 kernel/ 与 fixtures/）

1. ~~**槽孔对齐**~~ **已由 `8b2549e` 修复**：`_at_drill` 纳入 `Package.slots` 胶囊判定，
   槽上闪片不再误报 MISSING_VIA，4 条槽位误报已消除；保留观察弧形槽 / 铣槽是否回归。
2. ~~**NPTH 排除**~~ **已由 `8b2549e` 修复**：NPTH 标记 `plated=False`，
   `DRILL_HIT_UNMATCHED` 跳过 NPTH，数量/文件经 `metadata.npth_drills` 留痕进 manifest。
3. **盘边接触判定**：端点吸附现用中心距 + 光圈外接半径/2；长圆 / 方形盘边缘贴合会漏接，建议改点到光圈轮廓距离。
4. **计数口径**：PTH 引脚的多层闪片只计一次；no-net / 机械盘排除口径需与网表、pnp 对账。
5. **聚合级联**：钻孔匹配率不足时，网络数 / 分布 / pad 总数类判定应降级标注，避免直接出 blocker。
6. **未支持保留项**：弧形槽（G85+G02/G03）、铣槽/routed slot 仍不在 v1 可判定子集，`DRILL_FEATURE_UNSUPPORTED` 保留给这类结构。

## 9. 结论

- 当前 7 条口径：TP=0、FP=0、待定=7；precision 分母（TP+FP）为空，按回归基线记
  **0.000**。**当前 precision 仍为 0.000，不能当卖点，只作回归基线。** precision 低
  要么修检测器（盘边接触、分组假象），要么修口径（多层重复计数、no-net 对账）；在补齐
  焊盘级真值之前，不对外宣称缺陷检出能力，只把本报告的判定结果作为后续改动的回归对照。
- 本轮 13→7 消失的 6 条已证实是检测器口径缺口（连接器外壳槽未纳入对齐、NPTH 机械孔
  未排除），由 `8b2549e` 修复后归入历史；剩余 7 条待定需补真值后复核。
- 与其他文档：`docs/official-board.md` 是 W8 取数/导出实测记录，本报告不回写；归档产物
  `out/eval/official_rev3/`，历史 13 条复核产物 `out/calib-294-final/`，当前 7 条产物
  `out/calib-294-7/`（均 gitignore，不入库）。
