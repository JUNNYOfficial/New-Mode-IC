"""Replay a locally authored exhaustive ALU test against the pinned MIT RTL."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from src.build import ROOT

PACKAGE = ROOT / "data/training/openrtl-round-5"
FIXTURE = PACKAGE / "self-check/alu_exhaustive.sv"
SOURCE = "https://github.com/sidhantborkar16/8bit_ALU/blob/9cc1babadecb510d8c31a505f4d2a63f85e21456/"
FILES = {
    "alu.v", "arithmetic_unit.v", "full_adder.v", "half_adder.v",
    "logical_unit.v", "ripple_adder_4bit.v", "ripple_adder_8bit.v", "shift_unit.v",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    expected = 8 * 256 * 256
    parts = {}
    for line in (PACKAGE / "pretrain.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        name = row["source_url"].rsplit("/", 1)[-1]
        if not row["source_url"].startswith(SOURCE) or name not in FILES:
            continue
        _, source = row["text"].split("\n\n", 1)
        if sha(source.encode()) != row["source_sha256"] or name in parts:
            raise ValueError(f"Unexpected source bytes: {name}")
        parts[name] = source
    if set(parts) != FILES:
        raise ValueError("The fixed ALU source bundle is incomplete")

    with TemporaryDirectory() as tmp:
        for name, source in parts.items():
            (Path(tmp) / name).write_bytes(source.encode())
        subprocess.run(["iverilog", "-g2012", "-s", "alu_exhaustive",
                        "-o", "alu.vvp", str(FIXTURE), *sorted(parts)],
                       cwd=tmp, check=True, timeout=15)
        output = subprocess.run(["vvp", "-n", "alu.vvp"], cwd=tmp, check=True,
                                capture_output=True, text=True, timeout=30)
    if f"PASS: {expected} vectors" not in output.stdout.splitlines():
        raise ValueError("Simulation did not complete all vectors")

    fixture = FIXTURE.read_text(encoding="utf-8")
    (PACKAGE / "self-check/verification.json").write_text(json.dumps({
        "source": SOURCE, "input_sha256": {n: sha(s.encode()) for n, s in sorted(parts.items())},
        "fixture_sha256": sha(FIXTURE.read_bytes()),
        "compile": "passed", "simulation": "passed", "vectors": expected,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    notice = (PACKAGE / "licenses/source-1.txt").read_text(encoding="utf-8")
    attributed_rtl = "\n".join("// " + line for line in notice.splitlines()) + "\n\n"
    row = {
        "id": "openrtl5_alu_exhaustive",
        "source_url": SOURCE,
        "rtl_license": "MIT",
        "testbench_origin": "locally_authored",
        "testbench_license": "CC0-1.0",
        "observation_origin": "digital_simulation",
        "messages": [
            {"role": "user", "content": (
                "Write an exhaustive self-checking SystemVerilog testbench for the following 8-bit ALU. "
                "Exercise all opcodes and input pairs. Check the result and carry (no borrow on subtraction), "
                "signed overflow, zero, and negative flags. Fail on the first mismatch.\n"
                + "```verilog\n" + attributed_rtl + "\n\n".join(parts[n] for n in sorted(parts)) + "\n```"
            )},
            {"role": "assistant", "content": "```systemverilog\n" + fixture.rstrip() + "\n```"},
        ],
    }
    (PACKAGE / "sft-self-check.jsonl").write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"PASS: {expected} vectors; exported one independently verified SFT record")


if __name__ == "__main__":
    main()
