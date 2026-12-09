# 缺口清单（2026-12-09）

## 1. 目标 vs 在库

| 类别 | 目标 | 在库 | 差额 | 在库性质 |
| --- | ---: | ---: | ---: | --- |
| good | 10 | 1 | 缺 9 | 现有 1 块为 `good-synthetic`（fixture 基线）；真实量产好板 0 块，按真实好板口径缺 10。 |
| bad | 10 | 4 | 缺 6 | 现有 4 块为 `bad-mutant`（人工变异）；真实已知坏板 0 块，按真实坏板口径缺 10。 |
| field-failure | 5 | 0 | 缺 5 | 无任何真实翻车板。 |
| real-unknown | — | 4 | 待标注 | 294 + Ucamco×3；标注后才可能转入 good / bad / field。 |

口径说明：

- 变异体 M1–M4 只能验证检测能力，不计入真实 bad，更不能当 field-failure。
- real-unknown 不算缺口填补量；必须先完成双人标注才能归类。
- 本轮未联网找新板；以上数字基于 2026-12-09 本地缓存盘点。

## 2. 在库但暂不可跑 / 格式受限的板

- **beaglebone-black**：`datasets/beaglebone-black/master` 为 gzip tarball，尚未解包；内为 Allegro `.art` 光绘与 `.drl/.rou`，非 RS-274X Gerber；无网表。v1 不可直接跑，仅作真实板格式参照（见 `docs/dataset.md` §7）。
- **gamebox**：`datasets/gamebox/<zip>` 仅外层压缩包未解包，内层嵌套 Gerber zip；包内无随包网表、无 PnP；BOM 为 xlsx。解包并确认格式兼容前不计入校准集。
- **jetson-tk1**：blocked（需 NVIDIA 登录 + 出口合规审核），未取到；不镜像、不绕过、不存凭据。
- **`.tmp/` 工作副本**：`blink-blind / m1-blind / ucamco-blind / probe1 / d02-probe / e03 / e05` 等由 blink / M1 派生，不是独立板源，不重复计数。
- **`/home/user/WorkBuddy/JLC/verify/out`**：fixtures/blink 与 mutants 的原型原件（netlist 与 blink 逐字节相同），不另计板。

## 3. 需要补充的来源

1. **真实量产好板**（优先级最高）：自有已投产项目、许可清晰的开源硬件设计；需带 Gerber / 钻孔、网表、坐标、BOM，并由人工确认无设计缺陷。
2. **真实已知坏板**：工厂返修板、打样后返工板、客户反馈缺陷板；保留缺陷现象与人工定位记录。
3. **实际翻车板（field-failure）**：真实打样 / 量产翻车批次，有失效现象、根因或返修记录，缺陷可在制造包 / 网表上复核。
4. **datasheet 与 stackup**：LDO / TVS / 晶振 / 功率器件的参数值与叠层资料，供 PWR / PROT / THM / CLK 规则闭环；缺 datasheet 时相关阈值记 unknown，不凭记忆填值。

## 4. 补板优先级

1. 先完成 4 块 real-unknown 的双人标注（294、coldfire、liion、stickhub），盘活其中可能的 good / bad 候选；标注前不归类。
2. 补 5 块 field-failure 翻车板（硬缺口，当前 0/5）。
3. 补真实 good 板至 10 块；现有合成 fixture 不计入真实口径。
4. 补真实 bad 板至 10 块；变异体仅保留作检测能力回归集。
5. 解包核对 BBB / gamebox 格式兼容性；不兼容则留作解析 / 格式参照，不占校准集名额。

## 5. 盘点方法与可复核性

- 盘点为只读列目录与文件匹配：gerber 匹配 `.gbr/.gtl/.gbl/.gts/.gbs/.gerber/.art`；netlist 匹配 `.net/netlist.net/*.netlist`；placement 匹配 `pnp.csv/*.pnp/*.pos/FlyingProbeTesting.json`；bom 匹配 `bom.csv/.xls/.xlsx`。
- `boards.csv` 中每块板的 path 均可在文件系统核对；不存在于磁盘的板不写入 `boards.csv` 已有部分，列入本文件第 2 节。
- 输入存在性以磁盘文件为准；引擎侧 BOM 输入尚未接参数（`has_bom` 当前恒 False），该限制在 `run-list.md` 标注，不改代码。
