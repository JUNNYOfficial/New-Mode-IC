# 独立评测语料

本目录的独立评测语料包括源码、题面、测试台和样例 DUT，均排除在 New-Mode-IC 的预训练和 SFT 导出之外。[统一评测标准](STANDARD.md)和[重筛报告](assessment/screen.json)也记录仓库其他目录中的训练与实测数据准入情况。对 Verilog 使用忽略注释和空白的 token 指纹检查与现有商业语料的重叠，未发现匹配。VeriScope 有 59 条额外记录与其它题共享测试台指纹，但题包不同，均保留原题 ID。

| 数据 | 范围 | EDA 结果 |
| --- | --- | --- |
| [RTL PPA Reviewed / RTL-OPT](rtl-opt/evaluation.jsonl) | 41 个原始评测 RTL，保留公开 release ID | Icarus Verilog 13.0 独立编译 41/41。该子集没有配套的可移植功能测试回执。 |
| [VeriScope](veriscope/) | 568 道原始 test 题，按论文评测等级分成 5 个压缩 JSONL 分片 | 566 个测试台通过独立编译，2 个需解析 DUT 内部信号。另有 2 个官方样例 DUT 的功能仿真，各通过四个向量。 |

运行 `python3 -m src.verify_evaluation` 可重放 RTL-OPT 和两道 VeriScope 样例的 [验证回执](verification.json)。全量 VeriScope 的 [审计回执](veriscope/full-audit.json) 记录分片 SHA-256 和逐测试台结果。测试台独立编译允许缺少 DUT，故不等同于功能仿真。

## 许可与署名

**RTL PPA Reviewed。** 从 [发布预览](https://huggingface.co/datasets/a015kh/rtl-ppa-verilog-reviewed-v6.3.0) 取得 41 个 `rtl_id`，逐条以 SHA-256 与 [RTL-OPT 固定提交](https://github.com/hkust-zhiyao/RTL-OPT/tree/25e4bbe052f02fde7f34eb8c3e37a7656e7dce20) 的原始文件匹配。41 个 file header 均未包含独立版权或许可声明，采用该上游提交的 [MIT 许可和 hkust-zhiyao 版权声明](rtl-opt/LICENSE)。授权允许商业使用、修改和再发布，转发时附上原许可与版权声明。收录的源文本没有改写。Hugging Face 恢复可用后，重新取得 [逐条许可表](rtl-opt/record-rights.jsonl) 和原始 JSONL，41 条的验证分区、许可索引、GitHub 路径、提交、SHA-256 和内容均与现有收录一致。

**VeriScope。** Wei Zhang、Jian Yang、Jiajun Wu、Junhang Cheng、Chufan He、Yihang Lou、Xianglong Liu，*VeriScope*（2026），[Harvard Dataverse v2](https://doi.org/10.7910/DVN/IZOTLO)。两道公开样题的题面、配置和 testbench 取自 [官方 GitHub 的固定提交](https://github.com/zwpride/VeriScope/tree/eb278333ff776ee5559e3f584465105fbd731891/data/public_subset/L1_basic)，逐文件检查未见相反的版权或许可声明。按上游的许可分工，题包采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，允许商业使用、修改和再发布，须保留署名、许可链接并标明修改。样例 DUT 另附上游 [Apache-2.0 许可](veriscope/LICENSE-sample-dut)，取自 `examples/sample_predictions.json`。原始文本未改写，整理为 JSONL 并加入溯源字段。

已从作者的 [Hugging Face 固定版本](https://huggingface.co/datasets/Multilingual-Multimodal-NLP/VeriScope/tree/1dedc7a214d805a17f291a76272b8efb645d51a1) 取得 Dataverse 上游归档、逐题清单和 [数据许可原文](veriscope/LICENSE-dataset.md)。将 568 条 JSONL 逐条对应到归档中的 1,704 份题面、配置和测试台，字节全部匹配。未发现另行授权声明，完整题包无精确重复，保留 CC BY 4.0 授权及作者署名。两道 GitHub 样例复用全量包中的同名题目，作为独立的回执复现入口，不重复计入 568 道。

用固定版本的 Hugging Face checkout 运行 `python3 -m src.import_veriscope <下载目录>` 可以重建分片及全量审计回执。
