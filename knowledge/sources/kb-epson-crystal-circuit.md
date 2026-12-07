---
id: kb-epson-crystal-circuit
title: Epson 晶振外围电路应用资料（ER3 系列）
url: https://www.epsondevice.com/crystal/en/techinfo/pdf/OUT-22-0948_ER3.pdf
retrieved_at: 2026-12-07
publisher: Epson Device
scope: 晶振振荡器的电源旁路电容、输出端阻抗匹配与滤波配置建议。
confidence: high
verification: verified
applies_to: [CLK-01, CLK-02]
---

## 关键事实

- 旁路电容尽量靠近振荡器放置；走线越长寄生电感越大、高频阻抗越高；典型旁路容量 0.01 µF–1 µF，取值需核对 VCC 对地阻抗的频率特性。
- 输出端阻抗失配会引起反射、波形失真与高频噪声；时钟线分支到多器件时端接/匹配很关键，资料列出分裂端接与 AC 端接两种常见方式。
- 串阻/端接电阻解决不了的波形失真才考虑滤波；滤波会抬升上升/下降时间，过大的滤波电容反而可能增大电流与噪声。

## 适用边界

- 文档针对 ER3 系列晶振应用；具体电容值与端接方式随接口类型、时钟线类型变化。
- 电源滤波与输出匹配是条件性措施，不能当作所有晶振板的强制项。

## 与规则的关系

- CLK-01：佐证旁路/负载电容就近放置的原则。
- CLK-02：电源噪声耦合与 keepout 判断的补充背景；不支持把“必须 PI 型滤波”写成通用 blocker。
