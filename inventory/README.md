# Hugging Face 集成电路数据集盘点

[CSV 总表](hugging-face-ic-datasets.csv) 使用 UTF-8 BOM，可直接在 Excel 中打开。每行对应一个 Hugging Face 仓库 ID。镜像和变体仍可独立检索，已识别的同源候选单独标记。

本轮用 Hugging Face Datasets API 执行 74 个搜索，按仓库 ID 合并后得到 3,295 个公开可枚举结果。依据名称、标签及数据卡保留 476 条候选，第一轮其中 204 条确认相关，269 条的相关性待人工复核，另有 2 条属邻近领域、1 条疑似无关；第二轮再排除 3 条非 IC 数据。搜索结果是检索范围内的快照。

## 全量逐行复核

[476 条逐行复核表](full-verification.csv)逐个对照原 CSV、评测清单和此前从 Hub 拉取的固定版本证据。每行附许可声明、已读权利文件哈希、数据结构、训练适用性、上游缺口和当前准入结论。[统计回执](batches/full-verification.json)记录输入哈希和覆盖范围。访问限制和最终处置是两个字段，已排除的受限仓库仍保留访问限制记录。

网页复核先记录页面能否读取，再单列数据卡正文、Hub 许可元数据和独立权利文件。网页抓取失败表示这次未能确认访问状态。数据卡正文扫描排除顶部 YAML，只提取许可措辞线索；未检出措辞的记录仍需查看独立许可文件。正文出现条款也须核对适用范围。

使用带有 `cards.jsonl`、`rights-results.jsonl` 和 `structures.jsonl` 的原取证目录运行 `python3 -m src.audit_inventory <取证目录>` 可重建结果。全表复核使用已获取的快照，尚缺原件或逐条授权的记录继续暂缓入库。

## 字段怎么读

- **访问条件**记录 Hub 是否要求登录、接受条款或人工审批。公开可列出的仓库有时仍缺 README、有效文件或外部数据的访问权限。
- **Hub 许可标签**记录平台元数据。**许可证状态、商用、修改、再发布**记录本轮能够核实的范围。宽松标签仅作为复核线索。使用混合 IP、从 GitHub 汇编或转载的数据需要逐条核对来源、版本、版权声明与授权。
- **预训练适用性、后训练适用性**按数据形态初筛。原始代码、网表或文档可以成为预训练候选；指令—答案、规格—RTL、RTL—测试台、偏好或奖励数据可作为后训练候选。字段中的“候选”表示技术适用性，不是许可批准。
- **评测分区**记录应独立保留的测试和榜单数据。本轮已逐条核对的两套来源均属评测，分别是 RTL PPA Reviewed 和 VeriScope。
- **审计优先级**的 P1 是下一轮优先验证的候选，含需要按子集处理的来源。可先筛掉只适合评测的条目，再抽查原始提交、通用条款和单文件例外。

Hugging Face API 参考 [Hub API 文档](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api)，许可字段参考 [Hub 许可证文档](https://huggingface.co/docs/hub/repositories-licenses)。每行附仓库来源，读取过数据卡的条目附本次查询检测到的固定版本。

## 第二轮权利文件复核

对 CSV 的全部 476 条重新查询了固定版本文件清单。其中 52 个仓库列出了许可、署名或溯源文件，实际读取了 42 个仓库的权利文件。部分仓库需登录同意条款，或只有深层组件许可。列举达到 100,000 文件上限的仓库单独标注。CSV 保留固定版本的文件链接、从文件中识别的许可文本、访问条件，以及每条的复核结果和下一步。

文件存在、根仓库许可和数据卡声明分别记录。根许可允许商业使用也可能仅覆盖脚本，不能自动授权所有样本。条款不明、有明确非商业限制或含第三方保留权利声明的整包暂缓。GPL 与 CC BY-SA 单独标记适用范围和后续义务，不将其误归为非商业许可。本轮没有新增逐样本放行的训练数据。

| 来源 | 复核结果 |
| --- | --- |
| [analog-circuits-sky130](https://huggingface.co/datasets/gcSniper2/analog-circuits-sky130) | 已找到并读取 Apache-2.0 总许可、三份上游许可及 NOTICE。下一步按 source_dataset 核对样本映射和切分，可优先检查是否能作为 SPICE 预训练资料和网表到指标的有监督样本。 |
| [OpenRTL-Waveform-Graph](https://huggingface.co/datasets/beibeifeng/openrtl-waveform-graph) | 已读含仓库 SPDX 和固定提交的归属文件。优先检查 RTL、波形、派生特征之间的来源映射。 |
| [FlowTraj FPGA](https://huggingface.co/datasets/FlowStateResearch/flowtraj-fpga) | 已读分层 NOTICE。CC BY 4.0 覆盖派生表及结果，外部原 RTL 保持各自许可并未随发布附送。派生表可优先复核为 EDA 流程学习候选。 |
| [ICLayout-Bench](https://huggingface.co/datasets/lizhangmai/ICLayout-Bench) | 已抽取组件许可，确认存在非商业、GPL 和 MIT 组件。整包不满足本项目商用条件，可对许可清晰的子集做独立评测审计。 |

## 检索词

verilog、systemverilog、VHDL、RTL、HDL、UVM、testbench、cocotb、hardware-design、digital-design、chip-design、integrated-circuit、ASIC、FPGA、VLSI、EDA、netlist、analog-circuit、analog-design、SPICE、transistor、physical-design、floorplan、chip-placement、static-timing、logic-synthesis、RTL-OPT、OpenRTLSet、VeriScope、RTL-LLM、chipbench、CircuitNet、OpenROAD、OpenABC、LogicNets、METREx、CircuitMind、CircuitV、ChipNeMo、DeepCircuitX、RTL PPA、hardware verification、semiconductor、circuit-layout、circuit-design、analog、silicon、irdrop、ppa、waveform、drc、layout-bench、pdn、chiplet、risc-v、hardware、osiris、sky130、OpenPDN、synthesis、timing、placement、routing、photonic、rtl2gds、ltspice、ICLayout、PPAxpert、SiVer、VeriReason、Verixa、caravel、OpenLane、Magic VLSI

## 全表入库判定

已对清单内 476 个仓库逐项填写「入库判定」及「判定依据或剩余核验」。公开 Dataset Viewer 成功返回 311 个仓库的数据结构；77 个未返回可用结构，66 个返回 HTTP 501，22 个因访问条款未检查 Viewer。Viewer 数据结构来自公开索引，可能晚于或早于本表固定的仓库快照；不能据此单独确认逐条许可证。

| 判定 | 仓库数 |
| --- | ---: |
| 逐样本权利已核验，保持原评测分区 | 2 |
| 有可限定的子集，仍需逐样本核验 | 4 |
| 评测隔离，权利未逐条证实 | 19 |
| 暂缓，样本授权未闭合 | 170 |
| 暂缓，未找到明确授权 | 140 |
| 暂缓，访问条款未核 | 21 |
| 暂缓，相关性或样本结构未证实 | 83 |
| 暂缓，镜像或外部发行 | 12 |
| 整包排除 | 19 |
| 排除或保留作邻近领域 | 6 |

### 追加的逐行证据

- [FlowTraj FPGA 固定版本](https://huggingface.co/datasets/FlowStateResearch/flowtraj-fpga/tree/6cb29e3b5e6cd2cdc0699af8bad23f7085069556)：读完 153 条 design manifest。127 个 CC0 生成设计分别处于训练 75、验证 22、测试 30；61 个组没有跨分区。派生表适用独立的 CC BY 4.0 条款。潜在训练部分应按设计 ID 关联并核对其原始分区。
- [OpenRTL-Waveform-Graph 固定版本](https://huggingface.co/datasets/beibeifeng/openrtl-waveform-graph/tree/41e578163f846962a95ba315a32b19fd886e0309)：读完 716 条来源仓库记录，覆盖发布统计中的 1,472 个波形。所有记录有固定提交；其中 `bmartini/verilog-arbiter` 的 MIT 许可正文缺失，影响 3 个波形，上游固定提交的 LICENSE/COPYING 亦未取得。其它记录仍须比较每个波形的源文件与上游文件。本轮没有新增训练语料许可放行。

## 批量下载进度

[第一批处理回执](batches/README.md)记录了首批 4 个来源的暂存和清洗进度。FlowTraj 的限定训练子集已导出，其余批次仍保留逐条授权与分区检查状态。

[来源轮转审核](batches/source-rotation.md)记录独立回源、仿真、实测脱敏及暂缓结论。UCI SECOM 是补充的原始实测来源，不属于这份 Hugging Face 专项 CSV 的计数。
