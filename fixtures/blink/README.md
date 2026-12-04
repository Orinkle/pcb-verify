# blink 基线夹具

由官方 blink 示例导出，2026-12-04。

- `blink.eprj3` / `pcb/` / `sch/`：工程原件（只读基线，勿改）。
- `out/gerber/`：嘉立创导出的生产包（Gerber 各层 + 钻孔文件）。
- `out/netlist.net`：Protel2 原理图网表（ground truth）。
- `pad-truth.json`：焊盘级真值（客户端给 mil 坐标，上层按 1 mil = 0.0254 mm 换算）。

来源：原型目录 `/home/user/WorkBuddy/JLC/verify/`（只读），`cp -a` 原样拷入，
未修改任何原件。
