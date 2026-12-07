# 数据集清单（PCB 核验 fixture 底座）

> 角色：fixture。登记盲测与标定所用样本的来源、许可、结构、真值可得性与本地哈希。
> 大文件（zip / tarball / Gerber / 工程）一律在仓库外缓存，**不进 git**；本文件只登记摘要字段。
> 缓存目录由脚本 `--cache <dir>` 或环境变量 `PCB_VERIFY_DATASET_CACHE` 指定；下表 `$CACHE` 即该缓存根。
> 取数脚本：`scripts/fetch-dataset.sh`；清单本体（url/bytes/sha256/fetched_at）落在缓存目录 `manifest.json`。

## 一、用途分层（先看这里）

- **可做等价性真值核验**：须同时有生产包（Gerber/钻孔）与网表真值，最好有 pad-truth。当前仅 `official-294-rev3-4layer` 满足 Mode A；其余样本无网表或只有图形文件。
- **只能做解析 / 性能 / 格式覆盖**：只有 Gerber、钻孔或光绘，无网表真值。用于压解析器兼容性、层叠与文件规模，**不得**据此输出等价 / 不等价结论。
- **AI 生成样本**：`ai-debugger`、`gamebox` 的原理图 / 工程由 AI 经 skill 辅助生成，**网表本身可能就有错**；即便取得真值，等价性结论也必须人工复核。
- **取不到 / 受限样本**：`ai-debugger`（需登录）、`jetson-tk1`（登录 + 出口合规）只写手动步骤，不代下载、不存凭据、不镜像；未取到的哈希与结构记「—」，不伪造。

## 二、样本总表

| id | 名称 | 层数 | 器件数 | 网表 / pad-truth | 可得性 | 用途分层 | 哈希摘（前 12） |
|---|---|---:|---:|---|---|---|---|
| official-294-rev3-4layer | 294 器件四层板（官方教程仓库） | 4 | 294 | 有 `netlist.net` + `pad-truth.json` | 本地缓存（`PCB_VERIFY_OFFICIAL`） | 等价性（Mode A）+ 规模/性能 | e1a4ff023ac3 |
| ai-debugger | AI 智能调试器（AI 远程调试器） | 未知 | 未知 | 无（待平台内导出） | 需登录 | 不可判；取得后最多 Mode B | — |
| gamebox | EDA-AI-GameBox 掌上游戏机 | 2 | BOM 10 行物料 | 无随包网表、无 PnP | 可直链 | 解析 / Mode B 规模分布 | dfdfb8259123 |
| ucamco-coldfire | Ucamco X3 套件 Coldfire Xilinx | 4 | 未逐条清点 | 无 | 可直链 | 解析 / 格式覆盖 | fe5f65612c5d |
| ucamco-stickhub | Ucamco X3 套件 StickHub | 2 | 未逐条清点 | 无 | 可直链 | 解析 / 格式覆盖 | 8affab9e3164 |
| ucamco-liion | Ucamco X3 套件 Li-ion Charger | 3 | 未逐条清点 | 无 | 可直链 | 解析 / 格式覆盖 | 8230075136b9 |
| beaglebone-black | BeagleBone Black 开发板 | 待核对 | 未清点 | 无（仅原理图 PDF） | 可直链（codeload tarball） | 真实板格式参照；v1 不可直接跑 | 64cdd8a58725 |
| jetson-tk1 | NVIDIA Jetson TK1 开发平台 | 6 | 未知 | 无公开扁平网表 | blocked（登录 + 出口合规） | 大型商用参照；不可判 | — |

## 三、样本明细

### 1. official-294-rev3-4layer — 294 器件四层板（规模 / 性能主 fixture）

- **来源 URL**：https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai ，工程 `board/rev3-4layer`，上游 commit `84560a02a06ae3804fc7fb548f816f890463e947`。
- **许可证**：仓库无 LICENSE，GitHub `license.spdx_id = null`（未声明开源许可）；仅限本次核验实测，再发布前须复核。
- **层数 / 器件数**：4 层（Top / Inner1 GND / Inner2 5V / Bottom）；原理图网表器件段 **294**（PCB 侧去重 296，多出的 U6 为二维码标记）。
- **文件清单**：Gerber 11 张（铜 4、丝印 2、阻焊 2、钢网 2、轮廓 / 文档等）；钻孔 3（NPTH / PTH / Via）；有 Protel2 网表 `netlist.net`（74 网络）、`pad-truth.json`（padCount 719）、BOM、PnP、PCB 侧 JSON 网表。
- **真值来源**：原理图 Protel2 网表 + 焊盘级 pad-truth。**是否 AI 生成**：是（官方教程示例，AI 辅助；上游 README 提示网表需人工核对）。
- **预期 verdict**：历史端到端 `unsupported`（G85 槽孔未支持，17 条 findings）；作为规模 / 性能 fixture 不要求全绿，只要求跑通、< 60 s、内存 < 1 GB。
- **可得性 / 本地路径**：本地缓存，`$PCB_VERIFY_OFFICIAL`（仓库外 `official/rev3-4layer-out/`）；上游 clone 偶发 TLS 中断，可用 codeload tarball 兜底。
- **sha256（缓存包内文件）**：`netlist.net`（489,483 B）`e1a4ff023ac30884d1d4e127cf62aa7955b3f6730bd431b8c421ae5050e9253a`；`gerber.zip`（513,011 B）`24cd46e25035e1de271646aa4bb812edd437d0830ec8740aa0dfbfdc9a8334cd`；`pad-truth.json`（1,042 B）`881ea27df8df9c71b325cb1c46778ea70a59a053b3bfd6f331e03e17430145bb`。
- 其余：`pnp.csv`（64,115 B）`09d06beeb760e708c22749c9e12d47f842a548d153138959718357edfc337de6`；`bom.csv`（3,360 B）`d0c0a634a2806e7104728c2d6f188fb6f0b833bf1a2216beb3cb57109894b744`；`pcb_netlist.txt`（741,590 B）`0a32c505144e1f82a6eb1bccf902497119bf80548e64221be08ef098a118c995`；`pcb.png`（323,865 B）`62df3085f19f5fe2c74a4ef3eb829c6b8874c5a903a37fbe50452289cba0f9b2`。
- **备注**：DRC 未清零（`pcbDrcPassed=false`）；槽孔 G85 触发 `DRILL_FEATURE_UNSUPPORTED`。findings 是结果不是已确认缺陷，逐条复核见 `docs/official-board.md`。

### 2. ai-debugger — AI 智能调试器（【AI设计】AI 远程调试器）

- **来源 URL**：工程页 https://oshwhub.com/course-examples/project_ddnrazxm ；文档 https://wiki.lceda.cn/zh-hans/course-projects/smart-internet/ai-wireless-debugger/ai-wireless-debugger-hardware.html
- **许可证**：平台工程条款以 oshwhub 项目页为准；页面内未见独立 LICENSE。**层数 / 器件数**：未知（未取到，不臆造）。
- **文件清单 / 真值来源**：未下载；需在 EDA 内导出 BOM、网表（`.enet` / `.net`）、Gerber、坐标。当前无网表 / pad-truth，取得生产包后缺焊盘真值只能走 Mode B 降级。
- **是否 AI 生成**：是。原理图由 AI 经 `easyeda-api-skill`、`easyeda-enhanced-schematic-skill` 辅助生成；**网表可能本身有错**，等价性结论必须人工复核。
- **预期 verdict**：不可判（缺真值）。**可得性**：**需登录**——工程页公开可见，工程 / 附件导出走平台登录态，脚本不代取。
- **本地路径 / sha256**：—（未取到，禁止伪造）。**手动步骤**：打开工程页 → 按提示登录本人账号（不在脚本 / 命令行 / 提交记录填凭据）→ EDA 内导出 BOM、网表、Gerber、坐标 → 放入自建夹具目录再跑 kernel CLI。

### 3. gamebox — EDA-AI-GameBox 掌上游戏机（中等规模 AI 样本）

- **来源 URL**：https://image.lceda.cn/oshwhub/project/attachments/7d3e83c0336d4578828ed050308c2140.zip
- **许可证**：课程示例资源包；包内未见 LICENSE，以平台 / 作者条款为准。**层数 / 器件数**：2 层（Top / Bottom，未见内层）；BOM 10 行物料（不含表头，未逐焊盘清点）。
- **文件清单**：外层 zip 21 项——3D STL×4、BOM xlsx、板级配置 YAML / C、固件 bin×7、嵌套 `Gerber文件/Gerber_PCB1_1_2026-06-24.zip`、硬件工程 `.epro2`。内层 Gerber 11 张（Top/Bottom 铜、丝印×2、阻焊×2、钢网×2、轮廓、文档、钻孔图）+ 钻孔 3（PTH / NPTH / Via）+ `FlyingProbeTesting.json`。**包内无独立网表、无坐标 PnP**。
- **真值来源**：无随包网表；工程内网表需在 EDA 另行导出。**是否 AI 生成**：是（AI 生成式游戏机）。
- **预期 verdict**：只能做解析 / Mode B 网络规模分布；**不能做等价性真值核验**，无网表时不得声称等价。
- **可得性 / 本地路径**：可直链，`$CACHE/gamebox/7d3e83c0336d4578828ed050308c2140.zip`。
- **sha256**：`dfdfb82591231a463df54041abb4620e06de31d0464a6a51073f00458c7e92de`（7,781,526 B）。

### 4. ucamco-coldfire — Ucamco X3 套件 Coldfire Xilinx 开发板

- **来源 URL**：https://www.ucamco.com/files/downloads/file_en/513/gerber-layer-format-x3-kit-dev-coldfire-xilinx_en.zip
- **许可证**：Ucamco 官方 Gerber X3 测试文件，供实现验证使用。**层数 / 器件数**：4 层（Top / GND / VDD / Bottom）；器件未逐条清点（贴片坐标在 `pnp_top` / `pnp_bottom` Gerber 中）。
- **文件清单**：15 张 `.gbr`（铜 4、阻焊 2、钢网 2、丝印 2、轮廓 1、Gerber 格式钻孔 NPTH/PTH 2、贴片 2）+ 1 个 `.gbrjob`；**无网表、无 pad-truth**。
- **真值来源**：无（测试文件仅含生产图形）。**是否 AI 生成**：否（KiCad 8.99 导出参考板）。
- **预期 verdict**：不适用；解析 / X3 属性与格式覆盖样本，不做等价性判定。**可得性**：可直链。
- **本地路径**：`$CACHE/ucamco-coldfire/gerber-layer-format-x3-kit-dev-coldfire-xilinx_en.zip`。
- **sha256**：`fe5f65612c5d75a9841b5bb355eb257c1893983a643445bf3d6d1fa79c5306a0`（437,830 B）。

### 5. ucamco-stickhub — Ucamco X3 套件 StickHub

- **来源 URL**：https://www.ucamco.com/files/downloads/file_en/514/gerber-layer-format-x3-stickhub_en.zip
- **许可证**：Ucamco 官方 Gerber X3 测试文件，供实现验证使用。**层数 / 器件数**：2 层（F_Cu / B_Cu）；器件未逐条清点。
- **文件清单**：13 张 `.gbr`（铜 2、阻焊 2、钢网 2、丝印 2、轮廓 1、Gerber 格式钻孔 2、贴片 2）+ `.gbrjob`；**无网表、无 pad-truth**。
- **真值来源**：无。**是否 AI 生成**：否。**预期 verdict**：不适用；解析 / 格式覆盖样本。**可得性**：可直链。
- **本地路径**：`$CACHE/ucamco-stickhub/gerber-layer-format-x3-stickhub_en.zip`。
- **sha256**：`8affab9e31644ae2e094e4225d1f4ce52ecac0c1aaa0e32a9af11fae2f97486d`（124,241 B）。

### 6. ucamco-liion — Ucamco X3 套件 Li-ion Charger

- **来源 URL**：https://www.ucamco.com/files/downloads/file_en/515/gerber-layer-format-x3-li-ion-charger_en.zip
- **许可证**：Ucamco 官方 Gerber X3 测试文件，供实现验证使用。**层数 / 器件数**：3 层（Cuivre / Inner2 / Inner3）；器件未逐条清点。
- **文件清单**：15 张 `.gbr`（铜 3、阻焊 2、钢网 2、丝印 2、轮廓 1、Gerber 格式钻孔 2、贴片 2、Composant 1）+ `.gbrjob`；**无网表、无 pad-truth**。
- **真值来源**：无。**是否 AI 生成**：否。**预期 verdict**：不适用；解析 / 格式覆盖样本。**可得性**：可直链。
- **本地路径**：`$CACHE/ucamco-liion/gerber-layer-format-x3-li-ion-charger_en.zip`。
- **sha256**：`8230075136b9a14b94d3bcdcb00beb25a043671e2f7b0da8f174c27b8d567de1`（323,132 B）。

### 7. beaglebone-black — BeagleBone Black 开源开发板（真实板格式参照）

- **来源 URL**：https://github.com/beagleboard/BeagleBone-Black （codeload tarball，分支 `master`）。
- **许可证**：仓库无 LICENSE；系统参考手册标注设计材料 CC-BY-SA 4.0，商用 / 再发布前须复核 BeagleBoard 官方条款（BeagleBoard 标识另有单独许可要求）。
- **层数 / 器件数**：层叠待人工核对（MFG 内 `lyr1`–`lyr6` 及 `fab/bslk/smc/sms/spc/sps/tslk` 等 13 个 Allegro `.art`）；器件未清点（`BBB_BOM.xls` 为旧版二进制表格，本机无解析库）。
- **文件清单**：Allegro `.art` 光绘 13、钻孔 / 路由 `.drl` / `.rou` 2、BOM xls、贴片坐标 2、原理图 PDF、Allegro 源文件 `.brd` / `.DSN`；**无标准 RS-274X Gerber、无网表文件**。
- **真值来源**：无随包网表；原理图 PDF 仅供人工对照。**是否 AI 生成**：否。
- **预期 verdict**：v1 不能直接跑（`.art` 非 RS-274X，钻孔为 Allegro 格式）；仅作真实板文件格式参照。**可得性**：可直链（codeload tarball，约 74 MiB，含图片 / PDF）。
- **本地路径**：`$CACHE/beaglebone-black/master`。**sha256**：`64cdd8a58725f7790847f58e073c27819869a84c7913caf1f53bb70dc7011759`（77,771,440 B）。

### 8. jetson-tk1 — NVIDIA Jetson TK1 开发平台（受限大型参照）

- **来源 URL**：https://developer.nvidia.com/embedded/downloads （产品选择 Jetson TK1）。**许可证**：NVIDIA 条款；资料受登录与出口合规约束。
- **层数 / 器件数**：6 层（DevKit Specification 标称 6-layer）；器件数未知（未取到）。**是否 AI 生成**：否。
- **文件清单**：未下载；门户内可选原理图 PDF、BOM、RS274x Gerber、Allegro、ODB++、DXF、PADS ASCII 等。**真值来源**：仅原理图 PDF / BOM，无公开扁平网表。
- **预期 verdict**：不可判；仅作大型商用参考设计的规模 / 格式参照。**可得性**：**blocked**（需 NVIDIA 注册登录 + 出口合规审核）。
- **本地路径 / sha256**：—（未取到，禁止伪造）。**备注**：不代下载、不存凭据、不镜像、不绕过登录；手动步骤见脚本 `--only jetson-tk1`。

## 四、许可与合规

- **Ucamco 测试文件**：随官网免费发布，用于 Gerber 实现验证与调试；本仓库只缓存副本做解析比对，不二次分发。
- **TI / NVIDIA 类厂商资料**：需注册登录，部分受出口管制；本项目不镜像、不转存、不绕过登录，凭据不写入任何文件或提交记录。
- **第三方包与附件**：不入库、不入提交；缓存目录在仓库外，`.dataset-cache/` 已在 `.gitignore` 排除。
- **AI 生成样本**：网表可能本身有错，工具 findings 不得直接等同于板级缺陷；对外结论须保留人工复核环节。
- **未声明许可的上游**（如 294 教程仓库）：仅限内部核验实测，再发布前必须补查授权。

## 五、取数脚本用法

```bash
bash scripts/fetch-dataset.sh --list                         # 列出样本与可得性（不下载）
bash scripts/fetch-dataset.sh --cache /path/to/datasets      # 默认只下载可直链样本
bash scripts/fetch-dataset.sh --only gamebox                  # 只取某个样本
bash scripts/fetch-dataset.sh --verify                        # 校验 sha256 与 manifest 一致（不一致退出 1）
```

- 已存在且哈希匹配的文件自动跳过；网络失败重试 2 次（共 3 次尝试）后如实报错。
- 需登录 / blocked 样本打印手动步骤后退出码 0，不计为失败；脚本不读取、不保存任何凭据。
- `manifest.json` 记录每个文件的 url、bytes、sha256、fetched_at 与许可备注；本体留在缓存目录，不进 git。

## 六、诚实边界

- 结构统计基于 2026-12-07 实际解包；未取到的样本不推测层数 / 器件数 / 网表。
- 「可直链」只表示本次会话可匿名下载，不代表平台条款允许再发布。
- 解析通过 ≠ 可投产；核验结论的适用范围以 README「诚实边界」表为准。
