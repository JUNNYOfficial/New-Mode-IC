# SECOM · 半导体产线实测

Michael McCann 和 Adrian Johnston 发布的 [UCI SECOM](https://archive.ics.uci.edu/dataset/179/secom)，[DOI 10.24432/C54305](https://doi.org/10.24432/C54305)。按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用，转发请保留作者署名、来源、许可链接与处理说明。

每条记录对应一个半导体产线生产实例的过程测量和产线通过/失败标签。公开原始矩阵实际有 **590 列匿名数值测量**，另有标签文件。上游说明中的属性数写作 591，本导出以原始矩阵列宽为准。

处理时删除逐条时间戳，将缺失值保留为 JSON null，将原标签 -1 / 1 映射为 pass / fail。按删除前的时间排序切分，时间相同的样本保持在同一分区。相同特征的重复记录及冲突标签经过排查。未导出原始行号或原始时间。传感器值保持不变，因此熟悉公开原件的人仍可能通过数值匹配，去除时间戳不提供不可重识别保证。

| 分区 | 行数 | 失败标签数 |
| --- | ---: | ---: |
| train | 1,096 | 78 |
| validation | 235 | 17 |
| test | 236 | 9 |

预训练与 SFT 文件只使用 train；验证和测试单独保留。这批实测数据用于制造过程分类，可以单独评估，未混入模拟电路、EDA 轨迹或 RTL 数据。

[回执](stats.json)包含原始文件与五个导出文件的 SHA-256。可从 [UCI 原始压缩包](https://archive.ics.uci.edu/static/public/179/secom.zip) 重建：

```bash
python3 -m src.prepare_secom /path/to/secom.zip
```
