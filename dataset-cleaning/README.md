# AI for IC 数据集清洗

从仓库根目录运行 `python3 -m src.build`，将登记在 [configs/datasets.json](../configs/datasets.json) 的种子来源归一化，阻止重复问题和同任务族跨分区，并输出预训练文本与 SFT 对话。运行 `python3 -m src.build --check` 可验证生成文件与源数据一致。
