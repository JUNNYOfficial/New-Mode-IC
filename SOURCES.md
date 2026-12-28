# 来源审计

本批次收录的三个源均锁定到具体提交。核对上游许可文件以及入选 RTL、cocotb 文件和辅助代码中的声明。保留版权文本和原始文件，并将 SHA-256、路径、提交及来源链接带入清洗档案。

| 来源 | 状态 | 依据 |
| --- | --- | --- |
| [verilog-axis 固定版本](https://github.com/alexforencich/verilog-axis/tree/48ff7a7e2ef782cf778d47910cf85835c64b1bce) | 收录 | MIT。保留仓库 COPYING 和逐文件声明。选取 10 个 AXI4-Stream 模块及其自检 cocotb 套件。 |
| [verilog-uart 固定版本](https://github.com/alexforencich/verilog-uart/tree/1b867e53af738e4a8bc7c839ca2f1c07f40382dc) | 收录 | MIT。保留仓库 COPYING 和逐文件声明。选取 UART 收发模块及其 cocotb 套件。 |
| [spi-slave 固定版本](https://github.com/nandland/spi-slave/tree/e12af3489df78d30dd745b00d163a3848bdcea69) | 收录 | MIT。RTL 文件受仓库 LICENSE 覆盖，导出时附上完整许可声明。定向测试不依赖上游 SPI master。 |
| [ESCAD/OpenRTLSet](https://huggingface.co/datasets/ESCAD/OpenRTLSet) | 待核对 | 数据卡标 Apache-2.0，但记录含不同的上游许可标签。需要逐条还原文件路径、固定版本和许可声明。 |
| [openrtlset-permissive-verified](https://huggingface.co/datasets/theepicflyer/openrtlset-permissive-verified) | 待核对 | 数据卡标 CC-BY-4.0，代码仍按上游许可。公开字段提供仓库和许可标签，数据卡注明原代码注释已移除、仓库仅抽样核对，无法据此恢复每条记录的原始版权声明。 |
| [VerilogEval](https://github.com/NVlabs/verilog-eval) | 未收录 | 公开评测基准候选，便于后续做训练污染审计。 |

完整许可与署名见 [LICENSES.md](data/commercial/LICENSES.md)。Hugging Face 数据卡许可适用于它声明的材料范围，来源代码的再分发条件仍需逐条确认。
