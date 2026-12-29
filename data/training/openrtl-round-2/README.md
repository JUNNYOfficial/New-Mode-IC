# OpenRTL 回源与复跑 · 第二轮

从固定 [OpenRTL-Waveform-Graph](https://huggingface.co/datasets/beibeifeng/openrtl-waveform-graph/tree/41e578163f846962a95ba315a32b19fd886e0309) 仅取源码索引。对照 4 个固定 GitHub 上游归档，核对 MIT 正文、源码包 SHA-256 及逐文件原始字节。每条导出保留源路径、源 SHA-256 和归属文件。

- [预训练](pretrain.jsonl)：33 个去重后的 RTL 文件。对应的 24 个源码包已通过 Icarus Verilog 编译。
- [SFT](sft.jsonl)：8 个 ACIA 自检测试台本地复跑通过，覆盖控制寄存器、帧格式、复位、接收时钟、流控、中断等场景。
- [验证回执](verification.json)：另有 16 个测试台仅有编译证据，7 个因外部依赖留待处理，未作为通过功能验证的 SFT 样本。
- [原始上游许可](licenses/)随包保留。该包使用开源源码和本地数字仿真，未转载发布者的波形图像与派生标签。

使用 PyArrow 和 Icarus Verilog 可执行 `python -m src.prepare_waveform_batch <固定上游归档目录> <波形 Parquet 目录>` 重建。归档名和固定提交见脚本。
