# CLI 适配器硬化记录（2026-12-09）

> 范围：`tools/jlc/cli.py`、`tools/jlc/tests/test_jlc.py`。命令族 / 信封契约见
> `docs/research/jlc-cli.md`。
> 口径说明：真实执行路径用临时目录内的假 CLI 脚本替代；**假 CLI ≠ 真实 lceda-pro
> 客户端**，它只回放信封与文件落盘行为，不验证真实桥接。真实客户端缺位时的行为见第 4 节。

## 1. 改动点

- **probe**
  - 候选二进制按 `CLI_NAMES` 顺序（`lceda-pro` → `lceda` → `easyeda-pro`）在
    `LCEDA_PRO_HOME` → PATH → 常见安装目录中解析；显式路径必须存在且可执行。
  - 成功信封补 `available:true`；找不到、doctor 不可用、信封不可解析、超时、进程退出码
    非 0 一律 `available:false` 且非 0 退出，绝不把「命令没找到」写成成功。
  - 修复常见目录基址为裸字符串导致的 `str / str` 解析异常（此前该路径会崩成
    `adapter-exception`，而不是返回 cli-not-found 信封）。
- **open**
  - 固定调用 `open --path <p> --headless true`；`value.sessionId` 缺失或类型不符即失败。
  - session 只回传给调用方，不引入全局状态文件。
- **export**
  - 流程：open → invoke（`scripts/export.js`，超时 kill 并回收管道）→ 解包
    `gerber.zip` → 必需文件存在且非空 → **`value` 与磁盘一致性复核**。
  - 一致性复核：信封 `value.files` 声明的文件磁盘缺失记不符；`pad-truth.json` 对比
    信封焊盘数、文件内 `padCount` 与解析出的 `pads` 条数；其余文件对比声明大小与磁盘
    实际字节数。
  - 失败清理：本次新建的输出目录整体删除；预置目录保留并写 `.failed.json` 标记
    （reason / missing / at），不写出看似成功的 review / 产物。
  - `finally` 关闭自己开的 session；close 失败不掩盖原始错误，只把 close 的尾部错误并入
    `stderr_tail`，`session_close.closed=false` 记入信封。
- **未改动**：`inspect-eprj3`、`coverage`，以及 S1 `eprj3.py`、S3 `alignment.py`、
  `design_review/`、`kernel/`、`eval/`。

## 2. 信封校验矩阵

| 步骤 | 输入信号 | 判定 | reason | 退出码 |
|---|---|---|---|---|
| probe | 无候选二进制 | 失败 | `cli-not-found` | 1 |
| probe | doctor 子进程超时 | 失败 | `timeout` | 1 |
| probe | stdout 信封不可解析 | 失败 | `envelope-parse-error` | 1 |
| probe | 信封 `ok:false` | 失败 | `doctor-ok-false` | 3 |
| probe | `ok:true` 但进程 rc≠0 | 失败 | `doctor-nonzero` | 4 |
| probe | doctor 健康 | 成功 | `ok` | 0 |
| open | 超时 / `ok:false` / 缺 sessionId | 失败 | `open-timeout` / `open-failed` / `open-missing-session-id` | 非 0 |
| export | invoke 超时 | 失败 | `invoke-timeout` | 非 0 |
| export | invoke 信封 `ok:false` | 失败 | `invoke-ok-false` | 非 0 |
| export | 必需文件缺失 / 为空 | 失败 | `missing-files` | 非 0 |
| export | `value` 与磁盘不符 | 失败 | `value-mismatch` | 非 0 |
| export | 全部通过 | 成功 | — | 0 |

## 3. 假 CLI 测试覆盖

临时目录生成可执行 Python 假二进制，按 `MOCK_SCENARIO` 回放信封；close 调用记入状态文件。

| 场景 | 用例 | 断言要点 |
|---|---|---|
| probe 成功 | `test_probe_ok` | `ok`/`available`/version/connected；cli 只留 basename |
| probe 缺件 | `test_probe_cli_not_found` | 非 0、`ok:false`、`available:false`、`cli-not-found` |
| probe doctor 失败 | `test_probe_doctor_fail` | `available:false`、`doctor-ok-false` |
| open 缺 sessionId | `test_open_missing_session_id` | `open-missing-session-id` |
| 成功导出 | `test_export_happy_path` | 四件必需文件落盘、`session_close.closed` |
| ok:true 缺其余件 | `test_export_invoke_ok_but_missing_files_fails_and_cleans` | `missing-files`、session 关闭、新目录清除 |
| ok:true 缺 netlist | `test_export_ok_but_missing_netlist_fails` | `netlist.net` 在 missing、目录清除 |
| invoke `ok:false` | `test_export_invoke_fail_closes_session` | `invoke-ok-false`、session 关闭 |
| invoke 超时 | `test_export_timeout_kills_and_closes_session` | `invoke-timeout`、kill 后 session 仍关闭 |
| 字节数不符 | `test_export_value_size_mismatch_fails` | `value-mismatch`、mismatch 指向 netlist.net |
| 焊盘数不符 | `test_export_pad_count_mismatch_fails` | `value-mismatch`、mismatch 指向 pad-truth.json |
| 预置目录失败 | `test_export_preexisting_dir_keeps_failed_marker` | 目录保留、`.failed.json` 标记、无成功产物 |
| close 失败 | `test_export_close_failure_does_not_mask_original_error` | 原始 reason 不被顶替、close 尾部并入 stderr_tail |
| close 幂等 | `test_close_idempotent` | `closed=true`、记录一次 close |

## 4. 真实 CLI 缺位时的行为（2026-12-09 实测）

- WSL：`python3 -m tools.jlc probe` 返回
  `{"ok":false,"reason":"cli-not-found","cli":null,"available":false,"connected":false,"version":""}`，
  退出码 1；`command -v lceda-pro lceda easyeda-pro` 无命中，`/opt/lceda-pro*`、
  `/opt/easyeda-pro*` 不存在。
- Windows：`Get-Command lceda-pro/lceda/easyeda-pro` 无命中；`C:\Program Files`、
  `C:\Program Files (x86)`、`%LOCALAPPDATA%\Programs` 下无 lceda / easyeda 目录。
- 结论：真实导出分支仍 `blocked`（cli-not-found）；适配层不伪造任何真实导出成功记录。
- 假 CLI 只模拟信封与落盘，不验证真实客户端桥接行为；真实链路打通后需回测第 2 节矩阵。

## 5. 剩余风险

- **字节数口径**：`export.js` 对文本文件回传 JS 字符串长度（UTF-16 code units），适配层
  按磁盘字节数对比；纯 ASCII 网表一致，含非 ASCII 文本时可能误判，真实 CLI 到位后需复核
  是否引入容差。
- **网表网络数交叉核对**（Protel2 解析出的网络数 vs 信封）尚未实现；当前一致性校验覆盖
  存在性、非空、字节数、焊盘条数。
- 真实客户端的 session 残留、GUI 未一致即落盘等坑见 `jlc-cli.md` 第 5 节；适配层只做
  落盘后复核，不替代编辑器侧就绪屏障。
- doctor 退出码非 0 但信封 `ok:true` 的情形按保守口径判不可用（`doctor-nonzero`）；若真实
  客户端存在告警性非 0 退出，需在真机上复核该判定。

## 6. 验收记录

- `python3 -m unittest tools.jlc.tests.test_jlc -v`：17 tests 全绿。
- 全量 `unittest discover`：273 tests OK（基线 264 + 新增 9），无回归。
- `python3 eval/run_all.py`：PASS 5/5。

> **历史计数注（2026-12-09 11:40 追加）**：本文测试计数为撰写当时的快照；2026-12-09 11:30 复跑为 `discover -s tests` 256 OK、`tools/jlc/tests` 26 OK、`eval/run_all.py` 5/5。本条只标注时点，不改正文结论。
