---
license: other
license_name: mit-and-cc0-1-0
license_link: https://github.com/JUNNYOfficial/New-Mode-IC/blob/main/data/commercial/LICENSES.md
language:
  - en
tags:
  - verilog
  - rtl
  - cocotb
  - eda
configs:
  - config_name: pretrain
    default: true
    data_files:
      - split: train
        path: pretrain/train.jsonl
      - split: validation
        path: pretrain/validation.jsonl
      - split: test
        path: pretrain/test.jsonl
  - config_name: sft
    data_files:
      - split: train
        path: sft/train.jsonl
      - split: validation
        path: sft/validation.jsonl
      - split: test
        path: sft/test.jsonl
  - config_name: normalized
    data_files:
      - split: train
        path: normalized/train.jsonl
      - split: validation
        path: normalized/validation.jsonl
      - split: test
        path: normalized/test.jsonl
---

# New-Mode-IC v0.2 · RTL and verification

25 records from 13 RTL modules and 12 upstream cocotb suites.

| Split | Project | RTL | Tests | Total |
| --- | --- | ---: | ---: | ---: |
| train | [verilog-axis](https://github.com/alexforencich/verilog-axis/tree/48ff7a7e2ef782cf778d47910cf85835c64b1bce) | 10 | 10 | 20 |
| validation | [verilog-uart](https://github.com/alexforencich/verilog-uart/tree/1b867e53af738e4a8bc7c839ca2f1c07f40382dc) | 2 | 2 | 4 |
| test | [spi-slave](https://github.com/nandland/spi-slave/tree/e12af3489df78d30dd745b00d163a3848bdcea69) | 1 | 0 | 1 |

The pretrain, SFT, and normalized configurations are three views of the same records. The split is by upstream repository. The validation and test splits are small project holdouts.

The pretraining export contains licensed source text. SFT prompts combine new task descriptions with upstream module interfaces, and completions contain the corresponding RTL or cocotb suite. The normalized view preserves source paths, locked revisions, content hashes, and verification results. The source inventory is maintained in the [GitHub repository](https://github.com/JUNNYOfficial/New-Mode-IC/blob/main/configs/upstream-rtl.json).

Every RTL top elaborated in Icarus Verilog 13.0. The [verification report](verification.json) records one selected parameter profile for each upstream cocotb suite and a directed SPI mode 0 test. The SPI test checks two received bytes and MISO release. These results cover the exercised profiles and do not establish correctness for all configurations.

Code and copied interface declarations retain the upstream MIT license. Newly written English task descriptions are dedicated under CC0-1.0. Preserve the [license notices](LICENSES.md) with any redistributed data.
