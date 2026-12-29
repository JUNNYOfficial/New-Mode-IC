# Zubax waveform amplifier · 数字仿真训练子集

从 [固定 GitHub 版本](https://github.com/Zubax/waveform_amplifier/tree/9c129a2c2a66b6a36450cc58fec9687af55288de)逐字节匹配波形索引选中的 8 个源码包。保留其 [MIT 许可](LICENSE)与 Zubax Robotics 版权声明。

5 个可自检测试台在 Icarus Verilog 13.0 上复跑通过。另有 2 个测试台缺活跃自检，1 个依赖原归档缺失的系数文件，均未作为通过验证的 SFT 样本。[验证回执](verification.json)。

- [预训练](pretrain.jsonl)：20 个按 Verilog token 去重的源码文件。
- [SFT](sft.jsonl)：5 条根据上游 RTL 编写测试台的对话。训练答案使用通过复跑的原始测试台。
- [支持文件](support/)直接取自相同提交。只保留源码及本地回执。

使用 PyArrow 和 Icarus Verilog 可通过 `python -m src.prepare_zubax_waveform <官方提交压缩包> <固定版本波形分片目录>` 重建。
