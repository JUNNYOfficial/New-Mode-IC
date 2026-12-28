# 独立评测语料

本目录只用于评测，包括源码、题面、测试台和评测用的样例 DUT。所有记录均排除在 New-Mode-IC 的预训练和 SFT 导出之外。对 Verilog 使用忽略注释和空白的 token 指纹，在评测库内部及现有商业语料间检查重复，未发现匹配。

| 数据 | 范围 | EDA 结果 |
| --- | --- | --- |
| [RTL PPA Reviewed / RTL-OPT](rtl-opt/evaluation.jsonl) | 41 个原始评测 RTL，保留公开 release ID | Icarus Verilog 13.0 独立编译 41/41。该子集没有配套的可移植功能测试回执。 |
| [VeriScope](veriscope/test.jsonl) | 官方 GitHub 中的两道 L1 样题，保留 test 标签 | 使用官方样例 DUT，两个测试台各通过四个向量。 |

运行 `python3 -m src.verify_evaluation` 可重新校验内容哈希、重复与 Icarus 结果。[已保存验证回执](verification.json)。

## 许可与署名

**RTL PPA Reviewed。** 从 [发布预览](https://huggingface.co/datasets/a015kh/rtl-ppa-verilog-reviewed-v6.3.0) 取得 41 个 `rtl_id`，逐条以 SHA-256 与 [RTL-OPT 固定提交](https://github.com/hkust-zhiyao/RTL-OPT/tree/25e4bbe052f02fde7f34eb8c3e37a7656e7dce20) 的原始文件匹配。41 个 file header 均未包含独立版权或许可声明，采用该上游提交的 [MIT 许可和 hkust-zhiyao 版权声明](rtl-opt/LICENSE)。授权允许商业使用、修改和再发布，转发时附上原许可与版权声明。收录的源文本没有改写。

**VeriScope。** Wei Zhang、Jian Yang、Jiajun Wu、Junhang Cheng、Chufan He、Yihang Lou、Xianglong Liu，*VeriScope*（2026），[Harvard Dataverse v2](https://doi.org/10.7910/DVN/IZOTLO)。两道公开样题的题面、配置和 testbench 取自 [官方 GitHub 的固定提交](https://github.com/zwpride/VeriScope/tree/eb278333ff776ee5559e3f584465105fbd731891/data/public_subset/L1_basic)，逐文件检查未见相反的版权或许可声明。按上游的许可分工，题包采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，允许商业使用、修改和再发布，须保留署名、许可链接并标明修改。样例 DUT 另附上游 [Apache-2.0 许可](veriscope/LICENSE-sample-dut)，取自 `examples/sample_predictions.json`。原始文本未改写，整理为 JSONL 并加入溯源字段。

Harvard Dataverse 元数据和打包下载均返回 HTTP 403。此处两题来自作者的 GitHub 公开子集，未对 Dataverse 的其余 566 道题逐条核证。
