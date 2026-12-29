# 第一批下载与处理

[下载与预处理回执](first-pass.json)保存四个固定 Hugging Face 版本、33 个下载文件的字节数和 SHA-256。总计 216,641,930 字节。原始暂存目录为 `/private/tmp/ic-hub-batch`。

| 数据源 | 本批处理 |
| --- | --- |
| [FlowTraj FPGA](https://huggingface.co/datasets/FlowStateResearch/flowtraj-fpga/tree/6cb29e3b5e6cd2cdc0699af8bad23f7085069556) | 75 个发布者生成设计，57,314 条预训练步骤和 55,928 条 SFT 步骤。见 [训练包](../../data/training/flowtraj/README.md)。 |
| [analog-circuits-sky130](https://huggingface.co/datasets/gcSniper2/analog-circuits-sky130/tree/faff4be8a3e231a1ad052a71df41290aee9ae527) | 下载默认四个分区，共 130,409 条，按 3 个上游来源检查来源键、收敛和网表重复。发现 3 个规范化网表哈希跨 train 与 validation/test。需在核对逐来源授权后清理。 |
| [OpenRTL-Waveform-Graph](https://huggingface.co/datasets/beibeifeng/openrtl-waveform-graph/tree/41e578163f846962a95ba315a32b19fd886e0309) | 下载 6 个波形分片共 1,472 条。按仓库和提交与许可表关联，隔离 3 条缺许可正文的波形。其余 1,469 条有仓库许可和记录级来源哈希，仍需对照上游文件。 |
| [SKY130A 布局验证与 PEX](https://huggingface.co/datasets/clementchamalet/sky130a-layout-verification-pex/tree/519c77e726be48ef239ce1a6eae6f0799b83aa0d) | 下载许可、版本清单和 11,633 条发布判定记录。上游标记 3,005 条为 verified，逐包版权和版图载荷待查。保留独立评测用途。 |

运行 `python -m src.audit_ic_batch /private/tmp/ic-hub-batch` 可重建暂存回执。暂存检查和训练整理均未重新执行上游 EDA 流程。

## 第二次清理

[二次清理回执](second-pass.json)记录移出训练集的模拟网表 ID、保留分区及其 SHA-256，以及波形与版图索引的 SHA-256。暂存输出保存在 `/private/tmp/ic-hub-batch/second-pass`。

| 来源 | 结果 |
| --- | --- |
| FlowTraj FPGA | 忽略种子后按同一设计、完整步骤条件和工具记录的输出去重。留下 [48,750 条预训练与 47,404 条 SFT](../../data/training/flowtraj/second-pass/stats.json)。 |
| Analog SKY130 | 3 个跨分区网表指纹涉及 42 条训练记录，全部从训练暂存移出。另去除 3 条同来源、同网表、同条件、同结果的重复记录，留下 89,663 条。验证、测试及失败分区维持原始文件。逐记录授权仍待核对。 |
| OpenRTL-Waveform-Graph | 重算全部 1,472 条源码包哈希，核对测试台与所列 RTL 文件。隔离 8 条，其中 3 条缺许可正文、3 条缺失所列文件、2 条有需复核的文件头声明。其余 1,464 条仍须与上游固定提交的原件比对。 |
| SKY130A 布局 | 从判定账本提取 3,005 个唯一评测候选，检查 cell ID、包名、清单哈希和固定提交。此处仅生成索引；设计包授权与 EDA 复核仍待完成。 |

```bash
python -m src.clean_ic_batch /private/tmp/ic-hub-batch --staged /private/tmp/ic-hub-batch/second-pass
```

## 来源分组与上游源码审计

[来源分组规则](../../data/PROVENANCE.md)将仿真、EDA 结果、板级实测候选和真实脱敏实测分别登记。当前无通过核对的真实脱敏实测样本。

[Zubax 样本源码审计](waveform-upstream/zubax-audit.json)对照开放波形语料与上游固定提交。8 个仿真样本的每个源码包含 16 个原件，128 次文件比对全部逐字节匹配。附 [上游 MIT 声明](waveform-upstream/Zubax-MIT.txt)。本回执针对源码和其上游许可；波形载荷的再发布范围依数据集条款单独核对。
