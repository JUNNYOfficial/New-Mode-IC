# New-Mode-IC

集成电路预训练与后训练数据集 · IC corpus for model pretraining and SFT

## v0.2 · 可商用 RTL 与验证语料

[发布包](data/commercial/README.md)新增 **25 条**有明确许可的样本，包括 13 条 Verilog RTL 和 12 条上游自检 cocotb 套件。按上游仓库隔离分区，训练、验证、测试分别为 **20 / 4 / 1**。两种训练格式来自同一批样本。

- [来源审计](SOURCES.md)与[固定版本清单](configs/upstream-rtl.json)记录仓库、文件、版权声明与原始 SHA-256。
- [预训练 JSONL](data/commercial/pretrain)提供代码文本，[SFT JSONL](data/commercial/sft)提供规范到 RTL 或 testbench 的对话，[统一档案](data/commercial/normalized)保留溯源和逐模块验证结果。
- [验证回执](data/commercial/verification.json)记录 Icarus Verilog 13.0 的逐模块编译和功能仿真。运行了每个上游 cocotb 套件的一个参数配置，另外对 SPI mode 0 做了两字节接收与片选释放检查。
- [许可与署名](data/commercial/LICENSES.md)记录上游 MIT 和新增英文任务说明的 CC0-1.0。Hugging Face 发布时上传完整的 `data/commercial/`，保留数据卡、许可和署名文件。v0.1 中文问答归档尚未指定开放许可证，独立保存在 `data/processed/`。

清洗时保留上游字节副本和许可原文，导出统一换行。Verilog 用忽略注释与空白的 token 指纹去重，Python testbench 用换行归一化后的精确指纹去重。发现跨分区重复时停止构建。同一仓库只进入一个分区。验证覆盖、去重和分区的范围以回执及清单为准。

```bash
# 使用仓库内已提交的验证回执重建或检查发布包
python3 -m src.upstream
python3 -m src.upstream --check

# 安装 Icarus Verilog 后，使用独立 Python 环境重跑功能验证
python3 -m pip install -r validation/requirements.txt
python3 -m src.verify_rtl
```

本地定向测试与工具兼容改动在验证脚本及临时副本中可追溯。原始上游文件仍可用清单哈希回读校验。

## v0.1 · 中文知识问答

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

## 未标授权的下载登记

[下载来源与授权观察 CSV](inventory/download-provenance.csv)逐文件登记固定版本、下载地址、实际下载时间（UTC）、下载状态和该版本的数据卡授权证据。[本地筛选页](inventory/download-filter.html)可按数据集、下载状态和正文授权筛选，也可以直接用 Excel 打开 CSV。

原件存放在 Git 忽略的 `.local-dataset-review/` 目录。下载记录只用于取证和筛选，取得商用、修改及再发布授权后才进入公开数据和训练导出。历史缓存的下载时间来自 Hugging Face 下载回执；当时没有保存授权观察时，单独标注为固定版本事后复核。

## 独立评测

[评测目录](data/evaluation/README.md)保留 RTL PPA Reviewed 的 41 条原始评测 RTL，以及 VeriScope 的 568 道公开评测题。文件附上来源、许可和 Icarus 验证回执。此目录不参与预训练及 SFT 数据构建。

[统一评测标准 v1.0.0](data/evaluation/STANDARD.md)按任务类型、流程阶段与实测采集窗口定义准入和指标。首轮重筛结果见[本地数据报告](data/evaluation/assessment/screen.json)与 [Hugging Face 候选表](inventory/evaluation-screen.csv)。

## 训练资料、真实测量和清单

- [Hugging Face IC 盘点](inventory/README.md)含数据集 CSV、逐项授权和分区结论以及后续回源记录。
- [来源分组](data/PROVENANCE.md)单独登记仿真、EDA 工具结果和脱敏后的实测数据。
- [训练包](data/training)含 Zubax 和 HeliosLM FIFO；[UCI SECOM 实测](data/real-deidentified/secom)独立保留时间切分。
- FlowTraj 与 SECOM 的大体积生成分片按下方命令从固定版本重建。仓库提供许可和统计文件，重建后逐个验证分片 SHA-256。

```bash
python -m pip install pyarrow huggingface_hub
python -m src.restore_training
```
