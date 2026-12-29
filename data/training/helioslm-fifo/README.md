# HeliosLM FIFO · 数字仿真训练子集

选取 [HeliosLM HDL Demo 固定版本](https://huggingface.co/datasets/chienhsinlin/helioslm-hdl-demo/tree/15fdeb7e15f8c099be00ebc1e6b593aaaa1fb6d3)中由发布者提供的同步 FIFO 题目、答案和测试台。依据 [发布者数据卡](https://huggingface.co/datasets/chienhsinlin/helioslm-hdl-demo/blob/15fdeb7e15f8c099be00ebc1e6b593aaaa1fb6d3/README.md)随包附上 [Apache-2.0](LICENSE)。原始文本保留在 JSONL 中。

独立复跑 Icarus Verilog 13.0，测试覆盖 4,000 个时钟周期，报告 0 错误。导出 2 条预训练源码和 1 条 SFT 对话。[验证回执](verification.json)。

同仓库的 UART 虽复跑 300 帧零错误，但其 OpenTitan 衍生源码的原始固定版本尚未核定。仲裁器的 Verilator 构建遇到本机 SDK 链接器不兼容，未取得带 SVA 的功能仿真回执。这两组均未进入此包。
