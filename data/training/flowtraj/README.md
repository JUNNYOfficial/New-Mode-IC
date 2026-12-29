# FlowTraj FPGA 生成设计训练子集

来源是 FlowState Designs 的 [FlowTraj FPGA 固定发布版本](https://huggingface.co/datasets/FlowStateResearch/flowtraj-fpga/tree/6cb29e3b5e6cd2cdc0699af8bad23f7085069556)。上游按 CC0-1.0 发布生成设计，按 CC BY 4.0 发布派生的流程表和测量结果。本目录重新整理派生记录，随数据携带 [完整上游署名](UPSTREAM-NOTICE.md) 与 [构建回执](stats.json)。再分发请保留署名、许可证链接并注明修改。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

按固定版本的设计清单选择 75 个由发布者生成、标注 CC0、处于 train 的设计。用 design ID 和分区双重匹配 Yosys/ABC 综合与 nextpnr 布局布线的训练分片。外部 IP、验证和测试设计不进入训练输出。保留源行号、轨迹 ID、版本及输入文件 SHA-256，过滤规范化内容完全重复的记录。

| 类型 | 预训练 | SFT |
| --- | ---: | ---: |
| 综合步骤 | 24,011 | 见 stats.json |
| 布局布线步骤 | 33,303 | 见 stats.json |
| 总计 | 57,314 | 55,928 |

[预训练视图](pretrain/)把步骤输入和观察结果序列化为文本。[SFT 视图](sft/)用步骤条件预测上游观察到的状态和指标。相同规范化输入对应多种结果的 1,386 条不作为 SFT 回答。两个视图取自同一批轨迹。

这是结构化 EDA 轨迹语料，标签来自上游运行。训练导出只包含选定字段，没有原始 RTL 或工具状态快照。该处理流程检验数据完整性、设计组分区、重复和 SFT 标签冲突。

## 重建

在装有 PyArrow 的 Python 环境中运行：

```bash
python -m src.prepare_flowtraj <固定版本下载目录>
```

下载目录应包含 `inventory.json`（Hub 仓库 ID、固定提交及文件大小/可得 SHA-256）、README、NOTICE、设计清单和两类 train Parquet。生成文件为压缩 JSONL。

## 二次清理版

[二次清理版](second-pass/)保留 **48,750 条预训练**和 **47,404 条 SFT**记录，覆盖原来的 75 个生成设计。仅在同一设计的工具步骤、输入指标与工具记录的输出都相同，且差异只来自随机种子时，保留一条源记录。原记录 ID 和源行号未改变，标签冲突仍按首轮的完整样本集合判断。

二次清理移除了 8,564 条只在种子上不同的预训练记录。种子变化导致工具结果不同的记录仍保留；SFT 排除首轮已识别的输入条件与工具结果冲突。两次导出都是同一批源轨迹的版本。

```bash
python -m src.prepare_flowtraj <固定版本下载目录> --second-pass --out data/training/flowtraj/second-pass
```
