# RFSchemBench 放行清单

自动发布从 [approved-images.json](approved-images.json) 读取已逐图核实的记录。清单变更合入 `main` 时触发，也可手动运行。清单为空时只报告数量。隔离区的文件继续保存在本地。

审核人应确认渲染证据把同一 PNG 与实际使用的原件提交和哈希对应起来，并确认这张图可按所列许可、署名和适用条款公开再发布。候选快照、数据集通用许可标签或软件版本号不能代替逐图证据。

| 字段 | 填写内容 |
| --- | --- |
| `source_revision`、`source_parquet_sha256` | 已核实的 Hugging Face 数据集固定提交和 permissive Parquet 文件 SHA-256。 |
| `source_row_index` | Parquet 中的零基行号。 |
| `image_field`、`image_index` | `image`、`context_images` 或 `options`。字段内使用零基索引，主图填 0。 |
| `image_sha256` | 本次放行的 PNG 字节 SHA-256。 |
| `original_source_url` | 审核确认实际用于渲染的原件固定版本直链。URL 必须包含提交 SHA，并返回原始文件字节。 |
| `original_revision`、`original_sha256` | 原件的完整 Git 提交 SHA 和原件字节 SHA-256。 |
| `render_evidence_url` | 将原件版本和哈希与这张 PNG 关联起来的公开证据。 |
| `license`、`license_evidence_url`、`attribution` | 逐图适用的许可证、公开授权证据和随图提供的署名与适用条款。 |
| `approved_for_redistribution`、`reviewed_by`、`reviewed_on` | 人工确认放行后填 `true`、审核人和 ISO 日期。 |

工作流在临时目录回读上游文件，复核源分片、原件和获准 PNG 的哈希。发布包包含清单选中的 PNG 和对应的溯源记录。公开目标是 `AperLumen/RFSchemBench-Permissive-Verified` 和 `junnyqi/RFSchemBench-Permissive-Verified`；第一次有放行记录时才会创建。发布时需要有目标仓库写权限的 Hugging Face 与魔搭令牌。
