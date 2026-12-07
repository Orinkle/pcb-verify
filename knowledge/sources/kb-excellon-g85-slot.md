---
id: kb-excellon-g85-slot
title: Excellon 钻孔格式与 G85 槽孔命令
url: https://vectree.io/c/excellon-format
retrieved_at: 2026-12-07
publisher: Vectree（第三方技术说明，非 Excellon 官方标准）
scope: NC drill 文件结构、走线模式与 G85 长圆槽命令；不覆盖板厂槽宽/槽长工艺限值
confidence: medium
verification: verified
applies_to: [DFM-04]
---

## 关键事实

- 坐标行默认绝对坐标（G90）；T 命令选刀，C 字段定义刀径（如 T01C0.300 为 0.300 mm 钻刀）。
- 走线模式：G00 抬刀快移，M15 下刀，G01 直线切削，G02/G03 圆弧，M16 抬刀，G05 回到钻孔模式。
- G85 为长圆槽 canned 命令，形如 X1Y1G85X2Y1；机器通常以叠钻（peck slotting）方式成槽。
- 板厂对 G85 槽与真实走线槽处理方式不同，常要求附槽形图或独立 outline 文件以明确意图。

## 适用边界 / 不适用

- 第三方讲解页；解析时须结合 drill 文件头的格式声明（单位、坐标精度、模式）。
- 本卡不提供槽孔镀覆属性判断；镀覆分类回板厂 profile 与制造说明。

## 与规则的关系

- DFM-04 -> 区分 G85 叠钻槽与 G01/G02/G03 走线槽；槽起止点与槽宽从 drill 文件提取后再对照 profile。
