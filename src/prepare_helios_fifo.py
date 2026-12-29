"""Export the independently replayed original HeliosLM FIFO example."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from src.build import ROOT, jsonl

REPO = "chienhsinlin/helioslm-hdl-demo"
REVISION = "15fdeb7e15f8c099be00ebc1e6b593aaaa1fb6d3"
URL = f"https://huggingface.co/datasets/{REPO}/blob/{REVISION}"
RTL = "verilog_fifo/answer.v"
TB = "testbench/tb_sync_fifo.v"
PROMPT = "verilog_fifo/prompt.md"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/training/helioslm-fifo")
    args = parser.parse_args()
    if (args.source / "revision.txt").read_text().strip() != REVISION:
        raise ValueError("Unexpected HeliosLM revision")
    card = (args.source / "README.md").read_bytes()
    if b"license: apache-2.0" not in card:
        raise ValueError("Expected the publisher's Apache-2.0 declaration")
    inputs = {p: (args.source / p).read_bytes() for p in (RTL, TB, PROMPT)}
    for p in (RTL, TB):
        if re.search(rb"\$(system|fopen|readmem[hb]|fscanf)\b|`include\b", inputs[p]):
            raise ValueError("External process or file access in fixture")

    with TemporaryDirectory(prefix="ic-helios-") as directory:
        tmp = Path(directory)
        (tmp / "dut.v").write_bytes(inputs[RTL])
        (tmp / "tb.v").write_bytes(inputs[TB])
        subprocess.run(["iverilog", "-g2012", "-s", "tb", "-o", "sim.vvp", "tb.v", "dut.v"],
                       cwd=tmp, timeout=15, check=True, capture_output=True)
        run = subprocess.run(["vvp", "-n", "sim.vvp"], cwd=tmp, timeout=15,
                             check=True, capture_output=True, text=True)
    if not re.search(r"(?m)^RESULT errors=0 cycles=4000\s*$", run.stdout):
        raise ValueError("FIFO verification did not pass all 4,000 cycles")

    base = {"license": "Apache-2.0", "design_origin": "generated", "observation_origin": "digital_simulation"}
    examples = [{"id": sha(inputs[p]), **base, "source": f"{URL}/{p}", "text": inputs[p].decode()} for p in (RTL, TB)]
    chat = [{
        "id": "helioslm-sync-fifo", **base, "source": f"{URL}/{RTL}",
        "messages": [{"role": "user", "content": inputs[PROMPT].decode()},
                     {"role": "assistant", "content": "```verilog\n" + inputs[RTL].decode() + "\n```"}],
    }]
    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    outputs = {"pretrain.jsonl": jsonl(examples), "sft.jsonl": jsonl(chat)}
    for name, contents in outputs.items():
        (output / name).write_bytes(contents.encode())
    (output / "LICENSE").write_bytes((ROOT / "data/evaluation/veriscope/LICENSE-sample-dut").read_bytes())
    report = {
        "repo": REPO, "revision": REVISION, "license_source": f"{URL}/README.md",
        "license_evidence_sha256": sha(card), "input_sha256": {p: sha(v) for p, v in inputs.items()},
        "output_sha256": {p: sha(v.encode()) for p, v in outputs.items()},
        "test": "Icarus Verilog, tb_sync_fifo.v, 4000 cycles, 0 errors",
    }
    (output / "verification.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(report["test"])


if __name__ == "__main__":
    main()
