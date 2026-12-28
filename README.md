# New-Mode-IC

集成电路预训练与后训练数据集 · IC corpus for model pretraining and SFT

面向 AI for IC 的中文集成电路数据集。v0.1 包含 32 条原创技术问答，覆盖数字 RTL、静态时序分析、跨时钟域、功能验证、DFT 和物理设计。

参考 [New-Mode-Math](https://github.com/JUNNYOfficial/New-Mode-Math) 的来源注册、统一 schema、清洗、分区和质量标记流程。样本由本项目编写，未引入参考仓库的语料。

## 加载数据

| 分区 | 原始问答数 | 用途 |
| --- | ---: | --- |
| train | 24 | 预训练文本或 SFT 对话 |
| validation | 4 | 验证 |
| test | 4 | 留出测试 |

- `data/processed/pretrain/` 提供 `id` 和 `text`。
- `data/processed/sft/` 提供 `id` 和 `messages`，按 user、assistant 角色组织。
- `data/processed/normalized/` 保留主题、任务族、来源、原始行号与质量标记。

两种训练格式来自同一批问答，适用于各自的训练流程。留出集只适合做小规模检查。

```python
from datasets import load_dataset

sft = load_dataset("json", data_files={
    split: f"data/processed/sft/{split}.jsonl"
    for split in ("train", "validation", "test")
})
```

## 复现与校验

管线只使用 Python 3 标准库。编辑 [种子 TSV](data/seed/ic-original.tsv) 后，从仓库根目录运行以下命令。

```bash
python3 -m src.build
python3 -m src.build --check
```

[来源注册表](configs/datasets.json) 记录样本的出处。[统一 schema](schema/ic-record.schema.json) 定义归档格式。[统计与 SHA-256](data/processed/stats.json) 记录生成结果。

校验包括必填字段、ID 和规范化问题重复、任务族跨分区，以及导出文件逐字节复现。样本的质量标记为 `structural_checks_only`，尚未进行 EDA 工具验证和独立专家评审。数据集尚未指定开放许可证。
