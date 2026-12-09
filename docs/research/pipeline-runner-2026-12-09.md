# 六步薄 runner 与三 case 收口（2026-12-09）

> 仓库 `pcb-verify`，基线 HEAD `2a4cdf7`（本轮改动只在本地 commit 之前的工作区，未 push）。
> 本文只记录**实跑过的命令与输出**；没跑过的写「未验证」，不把推断当实测。

## 1. 交付物

| 文件 | 作用 |
|---|---|
| `cli/pipeline.py` | 六步编排：project → export → L0 → 解释 → 校验 → 报告；每步只调既有入口 |
| `cli/explain.py` | 解释层：L1 定级（severity / pre_existing / rationale / llm）+ L2 归因（attribution / suggested_fix），默认离线规则表 |
| `cli/pcb_verify.py` | 新增 `run` 子命令；顺带修掉 `verify` / `run` 参数被 argparse 判成 unrecognized 的老问题 |
| `cases/{baseline,M3_missing_via,294_blocked_by_truth}.yaml` | 三个验收 case：等效 / 缺陷 / 真值不足 |
| `scripts/run-pipeline.sh`、`scripts/run-cases.sh` | 一条命令跑单个 case / 跑完三个并出表 |
| `tests/test_pipeline.py` | 19 例：状态口径、case 断言、解释层不越权、模型输出校验、端到端两条 case |

## 2. 为什么是"薄"的

每一步都是对既有命令的调用，没有第二套判定：

- project：`python3 -m tools.jlc.cli inspect-eprj3`（只读）
- export：`python3 -m tools.jlc.cli export`（真实 CLI；失败回落预置包并如实记 skipped）
- L0：`python3 -m kernel.cli`（verdict / findings / run-manifest）
- 解释：`cli.explain` 只追加字段，不动 `code` / `evidence` / `detector` / `fingerprint`
- 校验：`python3 -m agents.validate` 两道（L1 对 L0、L2 对 L1），越权即整步 failed
- 报告：`report.md` + `run.json`，口径与 `cli/pcb_verify.py report` 一致

解释层不参与判定：默认 `rules` 模式完全离线；`model` 模式只把**归因措辞**交给厂商模型，
定级仍由 `policy.severity_floor` 给出，模型输出必须过 `agents.validate` 才算数。

## 3. 状态口径（`gate_status`）

按优先级把 L0 verdict 翻成流水线状态，真值不足优先于缺陷：

1. `verdict ∈ {blocked, unsupported}` → `blocked`
2. `pad_truth_coverage == fail` → `blocked_by_truth`
3. `verdict == not_equivalent` → `defect`
4. `verdict == equivalent` → `equivalent`

理由：294 这类样本既有解析差异、pad-truth 又只有 8/719 覆盖；先要说清"结论受限于真值"，
再谈具体缺陷，否则等于拿 11‰ 的样本给整板下结论。

## 4. 实测（2026-12-09 12:47–13:05）

### 4.1 三个 case（WSL）

```text
$ PCB_VERIFY_OFFICIAL=/home/.../rev3-4layer-out bash scripts/run-cases.sh
case                     pipeline status    result
----------------------------------------------------------
294_blocked_by_truth     blocked_by_truth   PASS
M3_missing_via           defect             PASS
baseline                 equivalent         PASS

PASS 3  FAIL 0  SKIP 0
```

未设 `PCB_VERIFY_OFFICIAL` 时 294 记 `SKIP`（`PASS 2 FAIL 0 SKIP 1`），不猜本机路径、不伪造通过。

### 4.2 真实导出（Windows 原生，4.1.126）

```powershell
python -m cli.pcb_verify run --case cases/baseline.yaml --out D:\...\baseline-win --export-only
```

```text
  [ok     ] project   blink.eprj3：1 图 / 1 页 / 1 PCB，1 条警告
  [ok     ] export    真实导出 18 个文件；session 已关闭
  [skipped] l0/explain/validate  export-only：本阶段不核验，交 WSL 侧复跑
status: exported
```

### 4.3 跨段复跑（WSL，对 4.2 的产物）

```text
$ python3 -m cli.pcb_verify run --package /mnt/d/.../baseline-win/package \
    --truth .../netlist.net --pad-truth .../pad-truth.json --out /tmp/pl-win
  [ok     ] l0        verdict=equivalent blockers=0 findings=0 input_mode=A
status: equivalent
```

即：真实导出的生产包原样过 L0 仍判等价——导出链路与内核口径对得上，不是靠仓库内预置包凑的。

### 4.4 回归

| 命令 | 结果 |
|---|---|
| `python3 -m unittest discover -s tests` | 275 OK（256 + 新增 19） |
| `python3 -m unittest discover -s tools/jlc/tests -t .` | 26 OK |
| `python3 eval/run_all.py` | PASS 5/5 |

## 5. 两段式的由来（不是设计选择，是环境事实）

- `lceda-pro` 只随 **Windows 桌面客户端**（≥ V4.1.70）提供，浏览器 / 在线版无 session / bridge；
- `kernel/cli.py` 依赖 POSIX 标准库 `resource` 与 `os.uname`，Windows 原生 Python 直接
  `ModuleNotFoundError: No module named 'resource'`（本轮实测）。

所以：导出在 Windows 原生跑（`--export-only`），核验在 WSL 跑（`--package`）。runner 不假装
跨系统一把梭；两个阶段的产物都留 `run.json`，可拼成一条链。

## 6. 未验证 / 保留限制

| 项 | 状态 | 说明 |
|---|---|---|
| `--explain model` 接真实厂商 | **未验证** | 代码路径与 `MockProvider` 单测已过（含"编造 finding_id 被拒"），本机无 Key，未联调真实 DeepSeek / OpenAI |
| 294 用 CLI 重导 | 未做 | 仍用历史 719/8 的 pad-truth 样本；所以 294 的结论只能到 `blocked_by_truth` |
| Windows 侧整链一把跑 | 不可行 | 见 §5；`--export-only` 是明确分工，不是降级 |
| 多轮 L1/L2（round 2/3） | 未接 | runner 只跑 round 1；diff-only 复审仍走 `agents.validate --diff-only` 手工调用 |
| 解释质量评测 | 未做 | rules 模板是确定性措辞，没有人工评分；不作为"模型归因质量"证据 |

## 7. 口径约束（照铁律）

- 不改 L0 verdict：runner 只读 `verdict.json`，不改写、不投票；
- 模型只解释：`code` / `evidence` / `detector` / `fingerprint` / `finding_id` 逐字段比对，改一个即拒；
- 不扩 L1 规则：解释层只引用 `knowledge/rules/` 已有的 DFM-01 / DFM-04 作线索，不新增规则；
- 不 push：本轮全部改动留在本地，推送前另行确认。
