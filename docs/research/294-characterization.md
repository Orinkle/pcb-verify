# 294 工程定性收口（解析 / 性能基线）

> 294 只作解析路径与性能基线，**不作为核验通过/失败证据**。实测 2026-12-09；worktree `wt-294` @ `0c60bee`；Python 3.14.4 / Linux x86_64；policy 1.1.3（observe）。包在仓库外只读：`/home/user/WorkBuddy/JLC/official/rev3-4layer-out`。

## 1. 实测指标（命令见 §4）

| 指标 | 实测值 | 取数产物 |
|---|---:|---|
| 铜层 | 4：TopLayer(GTL) pads 1099 / tracks 3505 / regions 19；InnerLayer1(G1) 388 / 752 / 1；InnerLayer2(G2) 388 / 789 / 1；BottomLayer(GBL) 388 / 1828 / 8 | `parse-info.json` |
| 钻孔 / 非铜层 | 766 命中（PTH 764 / NPTH 2）；槽孔 4；跳过非铜层 8；未支持特性 0 | `parse-info.json` |
| 网表 / pad-truth | 74 nets / 687 pins；pad-truth 声明 719 / 实际 8，ratio 0.011127 | `netlist.net`；`coverage` 命令 |
| L0 verdict | `not_equivalent`（闸门 `blocked_by_truth`）；findings 8（blocker 4 / important 4） | `l0/verdict.json`、`l0/findings.json` |
| findings by code | DANGLING_TRACK 4；MULTI_PIN_NET_COUNT_MISMATCH 1；NET_SIZE_DISTRIBUTION_MISMATCH 1；PAD_COUNT_MISMATCH 1；PAD_TRUTH_COVERAGE 1 | `l0/findings.json` |
| 耗时 / 内存 | time -v Elapsed 0:18.77，Max RSS 53,832 KB（52.57 MB）；manifest 18722.641 ms / 52.57 MB；同进程 rusage 61,944 KB（60.492 MB） | `time-v.txt`、`timev.stdout.txt`、`metrics.json` |

## 2. 用途边界

**可用**：四层板解析 / 内层识别 / PTH-NPTH-G85 槽孔 / 非铜层跳过的回归样本；整板解析+连通+判定+落盘的耗时与内存基线（预算 <60s / <1GB，实测约 18.8s / 52.6–60.5MB）。

**不可用作证据**：包内无 `.eprj3` 工程层表（`inspect-eprj3` 返回 `index=null`，告警 no-eprj3-index / sch/pcb/panel-dir-missing），无工程侧叠层 / 器件表可对照；pad-truth 仅 8/719（0.0111 < 0.99）且缺 `ref` 字段，覆盖率不足触发 blocker，闸门判 `blocked_by_truth`，结论不能外推到未覆盖焊盘。8 条 findings 一律不表述为「核验通过 / 失败」；L0 是确定性真值不参与投票，投票只用于 severity 升级与规则命中，不加 confidence 字段。

## 3. 对照 blink（`runs/2026-12-09/D03-cli/blink`，L0 equivalent / findings 0）

| 维度 | 294 | blink |
|---|---|---|
| 铜层 / 钻孔 | 4 层（含 2 内层）；766 命中 + 4 槽孔 | 2 层；4 命中 |
| 网表 / pad-truth | 74 nets / 687 pins；719 / 8（0.0111，缺 ref） | 3 nets / 6 pins；6 / 6（1.0，带 ref） |
| L0 verdict / findings | not_equivalent（闸门 blocked_by_truth）；8 | equivalent；0 |

## 4. 取数命令原文

```bash
export PCB_VERIFY_OFFICIAL=/home/user/WorkBuddy/JLC/official/rev3-4layer-out
python3 runs/2026-12-09/294-baseline/measure.py          # 解析结构 + 同进程 L0
/usr/bin/time -v python3 -m kernel.cli --package "$PCB_VERIFY_OFFICIAL" \
  --truth "$PCB_VERIFY_OFFICIAL/netlist.net" --pad-truth "$PCB_VERIFY_OFFICIAL/pad-truth.json" \
  --out runs/2026-12-09/294-baseline/l0-timev
python3 -m tools.jlc.cli coverage --pad-truth "$PCB_VERIFY_OFFICIAL/pad-truth.json"
python3 -m tools.jlc.cli inspect-eprj3 --project "$PCB_VERIFY_OFFICIAL"
python3 -m cli.pcb_verify run --case cases/294_blocked_by_truth.yaml --out out/pipeline/294_blocked_by_truth
```

## 5. 未验证项

1. **未用 CLI / 真实客户端重导 294 pad-truth**：未跑 lceda-pro 真实导出；包内无 `.eprj3`，`export/open` 需工程路径在客户端打开，无工程可指；8 条与 719 的缺口在无工程下无法回填。可重导性：未验证。
2. 未做工程侧叠层 / 器件表核对；未复核 4 条 DANGLING_TRACK 真伪；未反算板框 bbox；未核验 G85 槽孔是否进入连通重建；未跑 L1/L2 解释。
