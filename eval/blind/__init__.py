"""eval.blind —— 盲测框架：盲包生成（sanitize）与评分器（score）。

子模块：

- :mod:`eval.blind.sanitize`：把生产包去标识化，生成 ``package/`` + ``key.json``
  + ``assisted/``；盲包不携带标准答案。
- :mod:`eval.blind.score`：读取被测方产物与盲键，输出命中 / 定位 / 误报 /
  verdict / 退出码 / 耗时统计。

只依赖标准库。
"""
