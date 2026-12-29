# OpenRTL 波形来源第 5 轮

从 OpenRTL 波形固定版本 `41e578163f846962a95ba315a32b19fd886e0309` 选择六个公开 RTL 来源，逐项对照 [GitHub 固定提交](sources.json) 的原始字节、MIT 许可及版权声明。通过编译的 RTL 才进入预训练，可复跑并明确通过自检的测试台才进入 SFT。原始许可随各记录保留在 [licenses](licenses/)。

Icarus Verilog 13.0 编译通过 14 个样本包。与较早的训练批次以及独立评测做 Verilog 指纹比对后，本轮导出 **18 条预训练**、**0 条 SFT**。逐样本结果见[验证回执](verification.json)。这些记录属于 RTL 和数字仿真。

## 独立补测

原始测试台没有可复跑的通过判据。本项目另写了 [ALU 穷举自检台](self-check/alu_exhaustive.sv)，覆盖全部 8 种操作和所有 8 位输入组合，共 524,288 个向量，对结果及进位、溢出、零、负数标志做比对。Icarus Verilog 实跑全部通过，另存 [自检回执](self-check/verification.json)和 [独立 SFT 样本](sft-self-check.jsonl)。用 `python3 -m src.verify_openrtl5_alu` 可重跑。

新增自检台按 [CC0-1.0](https://creativecommons.org/publicdomain/zero/1.0/) 发布，提示中的原始 RTL 保留 [上游 MIT 许可和版权声明](licenses/source-1.txt)。
