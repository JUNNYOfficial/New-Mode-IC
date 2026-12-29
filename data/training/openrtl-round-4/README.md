# OpenRTL 波形来源第 4 轮

从 OpenRTL 波形固定版本 `41e578163f846962a95ba315a32b19fd886e0309` 选择六个公开 RTL 来源，逐项对照 [GitHub 固定提交](sources.json) 的原始字节、MIT 许可及版权声明。通过编译的 RTL 才进入预训练，可复跑并明确通过自检的测试台才进入 SFT。原始许可随各记录保留在 [licenses](licenses/)。

Icarus Verilog 13.0 编译通过 29 个样本包。与较早的训练批次以及独立评测做 Verilog 指纹比对后，本轮导出 **51 条预训练**、**8 条 SFT**。逐样本结果见[验证回执](verification.json)。这些记录属于 RTL 和数字仿真。
