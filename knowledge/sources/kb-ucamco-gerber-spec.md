---
id: kb-ucamco-gerber-spec
title: Ucamco Gerber 层格式规范（Rev 2021.04）
url: https://www.ucamco.com/files/downloads/file_en/436/gerber-layer-format-specification-revision-2021-04_en.pdf
retrieved_at: 2026-12-07
publisher: Ucamco
scope: Gerber 制造数据交换格式规范；不规定任何板厂制造能力阈值
confidence: low
verification: unverified
applies_to: [DFM-04, TEST-01]
---

## 关键事实

- Gerber 是 PCB 设计数据传输的事实标准；层文件表示铜层、阻焊、字符及钻/走线数据。
- 属性（attribute）标记图形对象类型，如 SMD 焊盘、via 焊盘、fiducial 与网络名。
- 本卡引用 Revision 2021.04；Ucamco 后续已发布 2024.05、2026.05 等修订，profile 需记录所依据版本。
- 2026-12-07 直取 PDF 正文失败；标题与版本经搜索摘要旁证；本卡不引用规范内部条款编号或数值。

## 适用边界 / 不适用

- 文件格式规范，与制造可行性无关；能力判断必须回到厂商 profile。
- 解析 Gerber 时以所引用版本的语法为准，本卡不作为格式真值来源。

## 与规则的关系

- DFM-04 -> 槽/钻孔数据在 Gerber/XNC 中的表达背景；槽形几何仍以 drill 文件与 outline 为准。
- TEST-01 -> fiducial 可由 Gerber 属性标记识别，供测试点/基准点候选复核。
