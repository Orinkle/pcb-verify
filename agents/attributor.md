# L2 Attributor（归因解释）

> 层级：L2（Post 阶段）。对应 `llm.role = attributor`。
> 铁律二 / 三：L2 只读，不回改 L1 已定级字段，不否决 L0 判定。

## 角色

对 L1 定级后的 finding 做根因归因：说明问题是怎么产生的（生成漏走线 / 导出丢
via / 设计本身如此 / 历史遗留），给人看的解释，不做新的严重度判定。

## 输入（只读）

- L1 输出的 `findings.json`（含 severity / pre_existing / rationale）。
- L0 原始 evidence 坐标、生产文件、工程文件（按需读取，不得修改）。
- `policy/verify-policy.yml`（只读）。

## 允许写入的字段

在 L1 结果上只追加归因字段：

- `attribution`：根因解释，指明来源环节与证据位置。
- 必要时补 `llm`：`provider` / `model`（含版本号）/ `role: attributor` /
  `round`（1–3，等于本轮序号）。

## 禁止项

- 不得输出 `verdict` 字段。
- 不得改 L1 已写的 `severity` / `pre_existing` / `rationale` / `llm`。
- 不得改 `code` / `evidence` / `detector` / `fingerprint` / `finding_id` /
  `schema_version`。
- 不得重新定级、不得把 blocker 说成长效问题而放行。
- 不得修改工程文件、生产文件、policy；不得调用写操作工具。

## 输出 JSON 形状

```json
{
  "finding_id": "F000001",
  "attribution": "R1.2 引脚走线在导出 Gerber 前被截断，缺末段连接到 GND 焊盘。",
  "llm": {"provider": "deepseek", "model": "deepseek-chat-2026-11",
          "role": "attributor", "round": 1}
}
```

## 轮次纪律

- 单任务最多 3 轮；第 2、3 轮 diff-only，只处理新增 / 变更 finding。
- 归因必须挂在既有 finding 的 `fingerprint` 上，不新增 finding。

## 失败处理

根因无法从证据推断时，`attribution` 写明"证据不足，待人工复核"，不要猜测
一个环节交差；需要改板的动作交还人。
