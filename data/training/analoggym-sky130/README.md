# AnalogGym SKY130 放大器仿真子集

本包从 [固定版本的 analog-circuits-sky130](https://huggingface.co/datasets/gcSniper2/analog-circuits-sky130/tree/faff4be8a3e231a1ad052a71df41290aee9ae527) 的去泄漏训练分片选择 AnalogGym 放大器。与 [AnalogGym 固定上游版本](https://github.com/CODA-Team/AnalogGym/tree/0a9d1390ade361e2b4a2d33181e22367edbb8afc) 的 SPICE 网表逐记录核对器件名、器件类型和按顺序连接的引脚。地线与电源别名归一后，13 个家族的 **260 条**记录全部匹配。剩余 80 条暂不使用。

[预训练](pretrain.jsonl.gz)与 [SFT](sft.jsonl.gz)是这 260 条记录的两个视图。预训练格式保留电路、仿真条件与指标；SFT 用网表和条件预测 ngspice 指标。标签沿用发布者的仿真结果，本次校验为结构连通性核对，尚未重跑参数扫描。全部来自仿真，且只使用第二轮清理后的训练分区。

保留聚合语料 [Apache-2.0](LICENSE)、[上游 AnalogGym BSD-3-Clause](LICENSE-upstream) 与 [署名 NOTICE](NOTICE)。每条携带固定提交、原始文件和 SHA-256。

[上游文件清单](upstream-files.json)记录 13 份网表的 Git blob；[验证回执](verification.json)记录数量和导出 SHA-256。下载固定版本及网表后，可用 `python -m src.prepare_analoggym_sky130 <来源目录> <网表目录> <清洗后训练 Parquet>` 重建。
