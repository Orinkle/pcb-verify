# 294 官方板 findings 标定报告（首版 precision）

> 角色：verify（测量尺标定）。日期：2026-12-07（Asia/Shanghai）。本文件只做缺陷真伪标定；
> 取数与导出实测见 `docs/official-board.md`（W8 记录，互相引用，不改写对方）。

## 1. 方法

- **标定对象**：`out/eval/official_rev3/findings.json` 归档的 17 条 findings（其
  run-manifest 记录产出 commit `7a36610`，旧内核）。本报告逐条回到 Gerber/DRL/网表原文取证。
- **复核命令**（当前 HEAD `acf8695`，Python 3.14.4，仅标准库）：

  ```bash
  python3 -m kernel.cli --package .../official/rev3-4layer-out \
      --truth .../rev3-4layer-out/netlist.net \
      --pad-truth .../rev3-4layer-out/pad-truth.json \
      --out out/calib-294
  ```

  复跑产出 13 条（4 DANGLING_TRACK / 2 DRILL_HIT_UNMATCHED / 4 MISSING_VIA /
  1 MULTI_PIN_NET_COUNT_MISMATCH / 1 NET_SIZE_DISTRIBUTION_MISMATCH / 1 PAD_COUNT_MISMATCH）。
- **diagnostic 参数**：`kernel/cli.py` 当前无 `--diagnostic`（grep 0 命中），T4 尚未加入，
  故未做第二次复跑；若后续加入需对齐计数并补记日志。
- **参与文件**：铜层 `Gerber_TopLayer.GTL` / `Gerber_BottomLayer.GBL` /
  `Gerber_InnerLayer1.G1` / `Gerber_InnerLayer2.G2`；钻孔 `Drill_PTH_Through.DRL` /
  `Drill_PTH_Through_Via.DRL` / `Drill_NPTH_Through.DRL`；`netlist.net`（Protel2，
  74 网络 / 687 引脚）；`pad-truth.json`（padCount 719，仅 8 条样本坐标）；`pnp.csv`
  （295 件 / 719 引脚）。
- **取证脚本**：`out/probe/probe_t2*.py`（`out/` 已 gitignore，不入库）。
- **判定口径**：TP=几何/网表事实支持「确实缺孔/缺盘/断网/悬空」；FP=证明这里本该如此
  （封装叠层、机械盘、无网络盘等）；待定=证据不足或需设计意图。坐标 mm、3 位小数；
  证据路径相对生产包根目录。

## 2. 逐条标定

| id | code | 坐标 (mm) | 判定 | 证据（文件:行 / 邻近图元） | 说明 |
|---|---|---|---|---|---|
| F000001 | DANGLING_TRACK | (46.010, -30.280) | 待定 | `Gerber_TopLayer.GTL:5638-5639` 短桩 w=0.254mm，(46.010,-30.280)→(46.010,-30.539)；邻近长圆盘 (46.010,-29.532) D30/O 0.27×1.5 `GTL:6428`，中心距 0.747mm；下方平行走线 `GTL:5284-5285` y=-30.572，垂距 0.033mm；0.02mm 内无盘/孔/走线相接 | 桩端既未确认落盘，也不能排除是相邻长圆盘边缘贴合未被吸附；缺网络归属定论 |
| F000002 | DANGLING_TRACK | (46.010, -30.539) | 待定 | 同 F000001 走线另一端（`GTL:5639` 终点） | 同 F000001 |
| F000003 | DANGLING_TRACK | (53.257, -31.532) | 待定 | `GTL:5674-5675` 短桩 w=0.254mm；左盘 (52.510,-31.532) D29/O 1.5×0.27 `GTL:6415`，中心距 0.747mm | 同 F000001：边缘贴合嫌疑与真实悬空均未能排除 |
| F000004 | DANGLING_TRACK | (53.516, -31.532) | 待定 | 同 F000003 走线另一端；右盘/孔 (54.510,-31.582) D37/C 0.521 `GTL:6598`，中心距 0.995mm，PTH DRL 同点 | 同 F000003 |
| F000005 | DRILL_FEATURE_UNSUPPORTED | (43.935, -43.215) | FP（能力留痕） | `Drill_PTH_Through.DRL:398` `X43.93507Y-43.21476G85X43.93507Y-43.91476`；J1（USB-C 16PIN 卧贴，`pnp.csv`）外壳固定槽，属连接器正常结构 | 旧内核遇 G85 抛 UnsupportedFeature 并中断整文件解析；该 finding 是解析能力留痕，不是板级缺陷。建议此类 code 单列、不计入缺陷 precision 分母 |
| F000006 | DRILL_HIT_UNMATCHED | (45.370, -44.085) | FP | `Drill_NPTH_Through.DRL:13`，文件头 `;TYPE=NON_PLATED`，T01 0.70002mm；四层铜层同点 0.35mm 内无任何闪片 | 非镀机械安装孔，设计上不镀铜、无铜皮，未匹配闪片属正常；检测器应把 NPTH 排除出该判定 |
| F000007 | DRILL_HIT_UNMATCHED | (51.150, -44.085) | FP | `Drill_NPTH_Through.DRL:14`，同上，T01 0.70002mm | 同 F000006 |
| F000008 | MISSING_VIA | (43.935, -43.565) | FP | 槽孔 `PTH DRL:398` 中点 (43.93507,-43.56476)；四层闪片 O 1.1×1.9：`GBL:6378` / `G1:11140` / `G2:11819` / `GTL:5785` | 槽孔在源钻孔文件中存在；旧内核解析中断未纳入 drill 集合，被形态二误判为「多层闪片无孔」。当前内核已解析直线槽，但槽闪片尚未参与钻孔对齐（见 §6） |
| F000009 | MISSING_VIA | (43.935, -47.765) | FP | 槽孔 `PTH DRL:400`；四层闪片 O 1.2×1.6：`GBL:6381` / `G1:11143` / `G2:11822` / `GTL:5788` | 同 F000008 |
| F000010 | MISSING_VIA | (52.585, -43.565) | FP | 槽孔 `PTH DRL:399`；四层闪片 O 1.1×1.9：`GBL:6379` / `G1:11141` / `G2:11820` / `GTL:5786` | 同 F000008 |
| F000011 | MISSING_VIA | (52.585, -47.765) | FP | 槽孔 `PTH DRL:401`；四层闪片 O 1.2×1.6：`GBL:6382` / `G1:11144` / `G2:11823` / `GTL:5789` | 同 F000008 |
| F000012 | MISSING_VIA | (93.726, -33.020) | FP | J2.1（网表 3V3）通孔引脚；`PTH DRL:403` T03 1.10002mm；四层盘 R1.7×1.7：`GBL:6384` / `G1:11146` / `G2:11825` / `GTL:5832` | 孔在源 PTH 文件中存在，旧内核被前序 G85 中断而漏解析；`pnp.csv` 记 J2 为 1×4P 2.54 排针通孔件 |
| F000013 | MISSING_VIA | (93.726, -35.560) | FP | J2.2（SWDIO）`PTH DRL:404`；四层盘：`GBL:6386` / `G1:11148` / `G2:11827` / `GTL:5834`（C1.7） | 同 F000012 |
| F000014 | MISSING_VIA | (93.726, -38.100) | FP | J2.3（SWCLK）`PTH DRL:405`；四层盘：`GBL:6387` / `G1:11149` / `G2:11828` / `GTL:5835` | 同 F000012 |
| F000015 | MISSING_VIA | (93.726, -40.640) | FP | J2.4（GND）`PTH DRL:406`；四层盘：`GBL:6388` / `G1:11150` / `G2:11829` / `GTL:5836` | 同 F000012 |
| F000016 | NET_SIZE_DISTRIBUTION_MISMATCH | — | 待定 | 真值 74 网络；归档重建 130 组 / 56 个单点组，当前内核 106 组；分布首尾不符（最大 38→36、次大 19→18，尾部多出 1 点组） | 聚合项，偏差可追溯到钻孔漏匹配、铺铜连通与长圆盘吸附等检测器侧缺口；缺逐盘网络真值，无法排除真实断网，也不能据此判板级缺陷 |
| F000017 | PAD_COUNT_MISMATCH | 687 / 743 | 待定 | 真值侧 687（网表引脚）；归档重建 743，当前内核 727；旁证口径：pnp 719 引脚、pad-truth padCount 719、GTS 闪片 719 | 重建侧把未匹配钻孔的 PTH 多层闪片重复计入；无完整焊盘坐标真值，不能判为板上缺盘。口径差（687 vs 719 的 32 个引脚）待对账 |

## 3. 首版 precision

- 计数：TP=0，FP=11，待定=6（待定不计入分母）。
- 全口径 precision = TP/(TP+FP) = 0/11 = **0.000**。
- 若把 `DRILL_FEATURE_UNSUPPORTED`（解析能力留痕，非缺陷信号）剔出缺陷分母：缺陷类 FP=10、TP=0，precision = 0/10 = **0.000**。
- 本轮 17 条中没有一条被几何/网表事实证实为真实板级缺陷；10 条 FP 源于检测器对机械孔、连接器槽/针孔的匹配缺口，6 条待定需补真值后复核。

## 4. 按 code 分布

| code | 条数 | TP | FP | 待定 |
|---|---:|---:|---:|---:|
| MISSING_VIA | 8 | 0 | 8 | 0 |
| DANGLING_TRACK | 4 | 0 | 0 | 4 |
| DRILL_HIT_UNMATCHED | 2 | 0 | 2 | 0 |
| DRILL_FEATURE_UNSUPPORTED | 1 | 0 | 1 | 0 |
| NET_SIZE_DISTRIBUTION_MISMATCH | 1 | 0 | 0 | 1 |
| PAD_COUNT_MISMATCH | 1 | 0 | 0 | 1 |
| **合计** | **17** | **0** | **11** | **6** |

## 5. 待定项要什么证据才能定

- **4 条 DANGLING_TRACK（F000001–000004）**：
  1. 相邻焊盘 / 走线所属网络的原理图归属（netlist 只有引脚-网络，无坐标）；
  2. PCB 工程内 padNet 坐标（`.epcb2`，不在生产包内）；
  3. 嘉立创导出 DRC 报告；
  4. 确认短桩端点应落到哪颗盘/孔，或本就是测试桩 / 余量铜。
- **NET_SIZE / PAD_COUNT（F000016 / 000017）**：
  1. 完整焊盘级坐标真值（当前 pad-truth.json 仅 8 条样本）；
  2. 逐盘网络归属对账；
  3. 网表 687 与 pnp 719 相差 32 个引脚的清单（无网络 / 机械盘口径）；
  4. 钻孔匹配缺口修复后重跑聚合项，再判是否存在真实断网 / 缺盘。

## 6. 检测器侧待修（记录给 T4，本次未改 kernel/ 与 fixtures/）

1. **NPTH 排除**：`DRILL_HIT_UNMATCHED` 不应考核非镀机械孔（设计无铜）。
2. **盘边接触判定**：端点吸附现用中心距 + 光圈外接半径/2；长圆 / 方形盘边缘贴合会漏接，建议改点到光圈轮廓距离。
3. **槽孔对齐**：直线 G85 已解析为 Slot，但槽位闪片尚未纳入钻孔-闪片对齐，4 条槽位 MISSING_VIA 仍误报。
4. **计数口径**：PTH 引脚的多层闪片只计一次；no-net / 机械盘排除口径需与网表、pnp 对账。
5. **聚合级联**：钻孔匹配率不足时，网络分布 / pad 总数类判定应降级标注，避免直接出 blocker。
6. **未支持保留项**：弧形槽（G85+G02/G03）、铣槽仍不在 v1 可判定子集，`DRILL_FEATURE_UNSUPPORTED` 保留给这类结构。

## 7. 与其他文档的关系

- `docs/official-board.md`：W8 取数、导出与解析实测记录；本报告只在其基础上做 findings 真伪标定，不回写该文件。
- 归档产物 `out/eval/official_rev3/` 为旧内核结果；本次复核产物在 `out/calib-294/`（均 gitignore，不入库）。
