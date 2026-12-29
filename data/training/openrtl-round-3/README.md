# OpenRTL 波形来源第三轮

从 OpenRTL 固定版本 `41e578163f846962a95ba315a32b19fd886e0309` 选取六个上游来源。[固定提交清单](sources.json)随包保存。五个来源的归档通过 MIT 许可文本检查；digital_lab 的归档下载不完整，留待补齐。每条入库记录均对照固定提交原件，保留对应 MIT 许可和版权声明。

Icarus Verilog 13.0 编译 20 个样本包，另有 6 个编译失败、8 个未编译。6 个明确自检的测试台通过仿真。导出 19 条去重 RTL 预训练记录和 6 条 SFT；仿真结果属于数字仿真。去重检查使用忽略注释和空白的 Verilog 指纹，对照既有 RTL 训练和独立评测。逐样本结果见[验证回执](verification.json)。

```bash
python -m src.prepare_waveform_batch <固定上游归档目录> <OpenRTL 波形分片目录> --out data/training/openrtl-round-3 --sources data/training/openrtl-round-3/sources.json --exclude-existing
```
