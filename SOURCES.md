# 来源审计

本批次收录的三个源均锁定到具体提交。核对上游许可文件以及入选 RTL、cocotb 文件和辅助代码中的声明。保留版权文本和原始文件，并将 SHA-256、路径、提交及来源链接带入清洗档案。

| 来源 | 状态 | 依据 |
| --- | --- | --- |
| [verilog-axis 固定版本](https://github.com/alexforencich/verilog-axis/tree/48ff7a7e2ef782cf778d47910cf85835c64b1bce) | 收录 | MIT。保留仓库 COPYING 和逐文件声明。选取 10 个 AXI4-Stream 模块及其自检 cocotb 套件。 |
| [verilog-uart 固定版本](https://github.com/alexforencich/verilog-uart/tree/1b867e53af738e4a8bc7c839ca2f1c07f40382dc) | 收录 | MIT。保留仓库 COPYING 和逐文件声明。选取 UART 收发模块及其 cocotb 套件。 |
| [spi-slave 固定版本](https://github.com/nandland/spi-slave/tree/e12af3489df78d30dd745b00d163a3848bdcea69) | 收录 | MIT。RTL 文件受仓库 LICENSE 覆盖，导出时附上完整许可声明。定向测试不依赖上游 SPI master。 |
| [ESCAD/OpenRTLSet](https://huggingface.co/datasets/ESCAD/OpenRTLSet) | 待核对 | 数据卡标 Apache-2.0，但记录含不同的上游许可标签。需要逐条还原文件路径、固定版本和许可声明。 |
| [openrtlset-permissive-verified](https://huggingface.co/datasets/theepicflyer/openrtlset-permissive-verified) | 待核对 | 数据卡标 CC-BY-4.0，代码仍按上游许可。公开字段提供仓库和许可标签，数据卡注明原代码注释已移除、仓库仅抽样核对，无法据此恢复每条记录的原始版权声明。 |
| [VerilogEval](https://github.com/NVlabs/verilog-eval) | 未收录 | 公开评测基准候选，便于后续做训练污染审计。 |

完整许可与署名见 [LICENSES.md](data/commercial/LICENSES.md)。Hugging Face 数据卡许可适用于它声明的材料范围，来源代码的再分发条件仍需逐条确认。

## Hugging Face 公开来源复核

| 候选 | 状态 | 依据 |
| --- | --- | --- |
| [rtl-ppa-verilog-reviewed-v6.3.0](https://huggingface.co/datasets/a015kh/rtl-ppa-verilog-reviewed-v6.3.0) | 优先复核 | 数据卡列出 41 条精确匹配上游文件的 Verilog 记录，并链接逐条权利清单和完整 MIT 声明。本轮无法下载清单和原始载荷，未对照原文件。数据预览中多条记录的原始分区是评测，应按条保留原分区。 |
| [VeriScope](https://huggingface.co/datasets/Multilingual-Multimodal-NLP/VeriScope) | 评测候选 | CC BY 4.0。数据卡提供可定位 Harvard Dataverse V2 原始包的 `bundle_relpath`，公开 test 分区含规格、接口配置和 testbench。保留原始评测用途，待下载完整原始包、许可和归属资料后核验。 |
| [VN-26/rtl-llm-dataset](https://huggingface.co/datasets/VN-26/rtl-llm-dataset) | 待补来源 | 数据卡标 MIT，提供 RTL 和配对 testbench；注明由培训课程整理，但未列出原课程仓库、提交和逐文件许可依据。 |
| [SystemVerilog-Distill-86k](https://huggingface.co/datasets/AI-Institute-BSC/SystemVerilog-Distill-86k) | 排除整包 | 数据卡说明 RTL 仍按各自上游许可。预览中可见带第三方保留权利声明的厂商 RTL，公开字段没有逐条源仓库、版本、路径。 |
| [verixa-dataset](https://huggingface.co/datasets/vyomaalabs/verixa-dataset) | 待补来源 | 数据卡声明源仓库为 Apache-2.0，公开 schema 提供 `source_label`，未直接给出逐记录版本、路径和声明。 |
| [hdl-corpus](https://huggingface.co/datasets/lumees/hdl-corpus) | 排除 | 数据卡明确要求审核访问，并限制使用该语料训练、微调或蒸馏模型。 |

可浏览公开数据卡和部分样本预览。匿名原始文件下载及 Dataset Viewer API 请求在当前执行环境均连接超时。本轮新增语料 0 条，无新增 EDA 结果。

## 上游原件及评测复核

- **RTL PPA Reviewed** 已将发布预览中的全部 41 个 `rtl_id` 与 MIT 许可的固定版本 RTL-OPT 原件精确匹配。记录逐文件路径、版权覆盖、源哈希和 Icarus 编译结果。
- **VeriScope** 已从作者 GitHub 固定版本核对并仿真两道公开样题。Harvard Dataverse v2 的元数据和打包下载端点均返回 HTTP 403，本轮未纳入其余题目。

两套样本均收录于 [独立评测目录](data/evaluation/README.md)。

## 已授权的 Hugging Face 回读

- **RTL PPA Reviewed**：固定 HF 提交 `d3fe8627b9b0aaf7851a7f271218d0ade8862a33` 的逐条授权和原始载荷均已下载。41 条全部与先前固定 GitHub 上游逐字节匹配，原分区全部为评测。
- **VeriScope**：固定 HF 提交 `1dedc7a214d805a17f291a76272b8efb645d51a1` 提供 Dataverse 原始归档及 CC BY 4.0 许可。568 道原题及 1,704 个原始文件逐一匹配，保持 test 分区。详见[审计与编译回执](data/evaluation/veriscope/full-audit.json)。
