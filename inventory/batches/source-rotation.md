# 来源轮转审核

按来源顺序审核许可及对应原件，清洗合格子集，复跑适用的验证，再进入下一来源。有缺口时保留待核结论，不以许可证标签或历史仿真声明代替证据。真实脱敏实测始终单独登记。

| 来源 | 本轮处置 |
| --- | --- |
| OpenRTL 波形 / Zubax | 8 个源码包对照固定提交，5 个通过自检复跑，生成 [MIT 训练子集](../../data/training/zubax-waveform/README.md)。 |
| Spikenaut FPGA Sessions | 检查了固定版本 `1ec6bd4b5b9f3a571d4d6b6267888bcc69cdfc64` 的 4 份发布清单。能确认 FPGA 上板采集和部分回放记录，未找到脱敏说明；MIT、Apache-2.0 标签的逐文件适用范围也未确定。仍为真实硬件候选。 |
| HeliosLM HDL Demo | FIFO 独立复跑通过，生成 [Apache-2.0 训练子集](../../data/training/helioslm-fifo/README.md)。UART 保留在上游版本待核，仲裁器待可用的 SVA 仿真环境。 |
| UCI SECOM | 从作者发布入口下载原包，确认产线测量和 CC BY 4.0。去除时间戳，按时间顺序切分，形成 [独立实测训练与评测包](../../data/real-deidentified/secom/README.md)。 |

下一批按审核线索优先核对 Analog SKY130 的三组源网表映射和剩余 OpenRTL 仿真仓库。对非商用、文件缺失、权限或工具阻塞分别记账。

## 下一轮核对

| 来源 | 处置 |
| --- | --- |
| OpenRTL 回源第二轮 | 4 个固定上游仓库。24 个样本包编译通过，ACIA 的 8 个自检测试台复跑通过。导出 [33 条预训练、8 条 SFT](../../data/training/openrtl-round-2/README.md)。 |
| AnalogGym SKY130 | 核对第二轮清理后的 340 条 AnalogGym 训练记录。13 个放大器家族的 260 条与固定上游网表连通关系匹配，导出两种训练格式。80 条待匹配。指标来自发布者 ngspice 仿真，见 [AnalogGym 子集](../../data/training/analoggym-sky130/README.md)。 |

## 统一评测标准下的待核轮转

[本轮回执](pending-review.json)记录 7 个候选的证据、具体缺口和复核状态，并同步到[候选筛选表](../evaluation-screen.csv)。SKY130 按逐单元清单排除别名，Spikenaut 保持真实硬件候选分区。Icarus Verilog 13.0 复跑独立评测，与已登记的逐题回执一致。

## OpenRTL 第三轮

按固定提交复核 6 个来源。5 个取得完整 MIT 上游归档，1 个归档不完整。对通过核查的原件编译和筛选，形成 [19 条预训练、6 条 SFT](../../data/training/openrtl-round-3/README.md)。

## OpenRTL 第四、五轮

[第四轮](../../data/training/openrtl-round-4/README.md)导出 51 条预训练、8 条 SFT。[第五轮](../../data/training/openrtl-round-5/README.md)导出 18 条预训练，可用于 SFT 的自检通过数为 0。
