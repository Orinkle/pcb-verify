# 盲测协议（blind-test）

目标：换一个被测 agent、只给生产包，公平测量工具真实表现；盲包不泄漏标准答案。
配套实现：`eval/blind/sanitize.py`、`eval/blind/score.py`、`tests/test_blind.py`。

## 1. 盲包规范

### 1.1 目录结构

```
cases/<case_id>/
  package/                  # 被测方唯一可读输入
    manifest.json           # 中性文件清单（见 1.3）
    L01.gbr  L02.gbr …     # Gerber 层（中性名，见 1.2 兜底命名）
    D01.drl  …              # 钻孔；netlist.net 可选；pad-truth.json 默认不给
  run/                      # 被测方产物：findings/verdict/run-manifest.json
  assisted/                 # 内部对照：保留源文件名与原始 %TO，不进盲包
_key/<case_id>/key.json    # 盲键；目录 700，被测方不可读
```

`sanitize.py` 产出 `<out>/package/`、`<out>/key.json`、`<out>/assisted/`；
部署时把 `key.json` 移入 `_key/` 并置 700。

### 1.2 命名规则

- case id：`case-<6 位十六进制>`（如 `case-7f3a91`），不带源工程名 / 板名；
  `--seed` 固定时同输入同 seed 得到同一 case id。
- Gerber 中性名 `L01.gbr`…；钻孔 `D01.drl`。层身份不靠文件名，靠文件头
  `%TF.FileFunction` / `%TF.FilePolarity` 与 manifest 表达。
- 磁盘名兜底：当前内核按 `Gerber_` / `Drill_` 前缀发现文件（见 §6），
  manifest 中 `name` 为中性名、`disk_name` 为内核可识别的兜底名。

### 1.3 manifest.json（package 内，中性）

```json
{
  "case_id": "case-7f3a91",
  "format": "blind-package/1.0.0",
  "files": [
    {"name": "L01.gbr", "disk_name": "Gerber_L01.gbr", "kind": "gerber", "role": "copper", "side": "top", "file_function": "Copper,L1,Top"},
    {"name": "D01.drl", "disk_name": "Drill_D01.DRL", "kind": "drill", "role": "drill"},
    {"name": "netlist.net", "disk_name": "netlist.net", "kind": "netlist", "role": "netlist"}
  ],
  "netlist": "netlist.net"
}
```

manifest 不记录源文件名、源工程名、作者或日期。

`role` 词表（内核可识别）：`copper` / `gerber` / `drill` / `netlist` /
`pad_truth` / `other`。非铜图形层（paste / silk / mask / outline / drawing）
一律记 `gerber`，具体层义放在 `file_function`。角色判定先读文件头前 4KB 的
`%TF.FileFunction` / `%TF.FilePolarity`（原文保留、不覆盖）；头属性缺失时才回退
文件名启发式，文件名无语义时兜底 `gerber` 并注入中性 `FileFunction`。

### 1.4 允许随包提供的输入

| 输入 | 默认 | 说明 |
| --- | --- | --- |
| Gerber / 钻孔 | 必给 | 去标识后的生产图形 |
| netlist.net | 给 | 合法输入；含位号 / 网络名，不视为泄漏缺陷答案 |
| pad-truth.json | 不给 | 焊盘级位置真值；仅 Mode A 用例经评审后随包 |
| 飞针测试表 / 文档 | 不给 | `FlyingProbeTesting.json`、README、`.md`/`.txt` 一律排除 |

## 2. 盲键 schema（key.json）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `case_id` | string | 与盲包一致 |
| `source` | string | 内部来源标记；不写源工程名、不写本机路径 |
| `license` | string | 许可标识，默认 `internal` |
| `expected.verdict` | string \| null | `equivalent` / `not_equivalent` / `unsupported` / `blocked` |
| `expected.clean` | bool | 干净板标记；true 时期望无 blocker / important |
| `expected.codes` | array | 期望缺陷码；条目含 `code`、`at_mm`、`tol_mm` |
| `expected.codes[].at_mm` | [x, y] \| null | 期望定位点（mm）；无坐标给 null |
| `expected.codes[].tol_mm` | number | 定位容差，默认 0.1 |
| `expected.exit_code` | number \| 缺省 | 期望进程退出码（可选） |
| `withheld` | array | 被扣掉的真值 / 元数据清单 |
| `notes` | string | 备注 |
| `created_at` | string | ISO-8601 时间戳 |

完整示例（M1 开路变异体）：

```json
{
  "schema_version": "1.0.0", "case_id": "case-5e77aa",
  "source": "M1_open_circuit", "license": "internal",
  "expected": {"verdict": "not_equivalent", "clean": false,
    "codes": [{"code": "OPEN_CIRCUIT", "at_mm": [1.27, 3.81], "tol_mm": 0.1}]},
  "withheld": ["pad-truth.json", "source file names", "%TO net attributes",
               "G04 comments", "source project metadata", "source project files"],
  "notes": "CTRL 网络在 R1.1 一端裁短，保留正交走线",
  "created_at": "2026-12-07T15:10:00+08:00"
}
```

干净板：`expected = {"verdict": "equivalent", "clean": true, "codes": []}`。

## 3. 评分维度（score.py）

| 维度 | 口径 |
| --- | --- |
| code 命中率 | 每个期望 code 必须在 findings 中出现；同 code 多条按最近坐标匹配 |
| 定位误差 | 同 code 内到期望点的最小距离 ≤ `tol_mm`（默认 0.1mm）记命中；否则记「code 对、位置偏 d mm」 |
| 干净板误报 | `clean:true` 时任何 blocker / important 计误报；nit 单列不计 |
| verdict 一致性 | 实际 verdict 与 `expected.verdict` 比对 |
| exit code | 与 `expected.exit_code` 比对（未给则只记录不判） |
| 耗时 | 读 `run-manifest.json` 的 `duration_ms`；另统计 findings 总数 |

判定：期望 code 全命中、定位全在容差内、verdict 一致、退出码符合、干净板
无 blocker/important 误报 → `passed: true`，exit 0；否则 exit 1。摘要行：

```
case=... verdict=... codes=hit/total pos_ok=n/total fp=n exit=.. time=..s
```

## 4. 隔离边界

- 被测方只能读 `cases/<case_id>/package/`，在自己的 `run/` 工作区写产物；
  不得访问主仓库源码、policy、其他用例目录。
- 不得联网；不得读取 `_key/`、`assisted/`、盲键与任何参考运行产物。
- 盲包与盲键分目录存放；`_key/` 目录 700，仅评分方可读。
- 盲包内不写本机绝对路径；盲键 `source` 只用内部标记，不写工程路径。

## 5. 反泄漏清单

生成盲包时必须处理（`sanitize.py` 已执行）：

- 文件名 / 工程名：层文件重命名 `Lnn.gbr` / `Dnn.drl`，manifest 不记源名；
  README / `.md` / `.txt` / 飞针测试表整体排除，不进盲包与 assisted；
- `G04` 注释行与钻孔 `;` 注释里的导出器 / 版本 / 日期 / 作者行：删除，
  钻孔保留 `;TYPE` 等角色注释；
- `%TO.*` 对象网络属性：剥除；`%TF` 头属性只保留层身份相关的
  `%TF.FileFunction` / `%TF.FilePolarity`，其余（GenerationSoftware /
  CreationDate / ProjectId 等）剥除；层名映射只经 `%TF.FileFunction` 与
  manifest 表达中性角色；
- assisted 版保留源文件名与 `%TO`，仅内部对照，**不进盲包**、不交被测方。
- 输入校验（护栏）：源目录不存在 / 不是目录、目录内无任何可识别 Gerber 或钻孔
  层文件、`--expect` 目录或 `--pad-truth` 文件缺失时，sanitize 非 0 退出
  （退出码 2），不写 package 与 key；组装后清单为空的半成品目录会被回滚。

## 6. 已知限制（待 T4 / 主线处理）

- **文件发现仍靠前缀**：改成纯中性名 `L01.gbr` / `D01.drl` 后，当前内核
  `discover()` 按 `Gerber_` / `Drill_` 前缀过滤，文件被丢弃、重建 0 焊盘
  （最小复现：复制基线包改中性名后跑 `kernel.cli`，`rebuilt 0`）。兜底：
  `disk_name` 保留前缀，层身份交给 `%TF.FileFunction` 与 manifest。T4 需让
  发现逻辑支持中性名 / 读 manifest 映射。
- **Mode B 不可核验**：无 pad-truth 时当前内核判 `blocked` 并产
  `AMBIGUOUS_NET_MAPPING` 留痕；盲测用例默认 Mode A 随包提供 pad-truth，后续
  内核放开 Mode B 只读判定后再调 withheld 口径。
