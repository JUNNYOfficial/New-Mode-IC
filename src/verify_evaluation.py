"""Replay EDA checks for isolated public benchmarks."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from src.build import ROOT
from src.upstream import fingerprint

EVALUATION = ROOT / "data/evaluation"


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def check_hash(value, expected):
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    if digest != expected:
        raise ValueError(f"Expected {expected}, got {digest}")


def run(args, cwd):
    return subprocess.run(args, cwd=cwd, timeout=20, text=True, capture_output=True)


def compile_source(code, temp, extra=None):
    rtl = temp / "dut.v"
    rtl.write_bytes(code.encode("utf-8"))
    if extra is None:
        return run(["iverilog", "-g2012", "-t", "null", rtl.name], temp)
    tb = temp / "testbench.v"
    tb.write_bytes(extra.encode("utf-8"))
    return run(["iverilog", "-g2012", "-o", "sim.vvp", rtl.name, tb.name], temp)


def main():
    rtl = rows(EVALUATION / "rtl-opt/evaluation.jsonl")
    veriscope = rows(EVALUATION / "veriscope/test.jsonl")
    seen = {
        fingerprint(row["code"], "verilog")
        for path in (ROOT / "data/commercial/normalized").glob("*.jsonl")
        for row in rows(path)
        if row["language"] == "verilog"
    }
    checks = {}
    with TemporaryDirectory() as work:
        temp = Path(work)
        version = run(["iverilog", "-V"], temp)
        version.check_returncode()
        for row in rtl:
            check_hash(row["rtl"], row["sha256"])
            digest = fingerprint(row["rtl"], "verilog")
            if digest in seen or digest != row["normalized_sha256"]:
                raise ValueError(f"Duplicate or altered RTL: {row['id']}")
            seen.add(digest)
            result = compile_source(row["rtl"], temp)
            checks[row["id"]] = {
                "compile": "passed" if result.returncode == 0 else "failed",
                "simulation": "not_run",
                "diagnostic": result.stderr.strip(),
            }
        for row in veriscope:
            for field, filename in (
                ("problem", "problem.md"), ("config_yaml", "config.yaml"), ("testbench", "testbench.v")
            ):
                check_hash(row[field], row["sha256"][filename])
            digest = fingerprint(row["testbench"], "verilog")
            if digest in seen:
                raise ValueError(f"Duplicate testbench: {row['id']}")
            seen.add(digest)
            result = compile_source(row["sample_dut"], temp, row["testbench"])
            simulation = run(["vvp", "sim.vvp"], temp) if result.returncode == 0 else None
            stdout = simulation.stdout if simulation else ""
            passed = bool(simulation and simulation.returncode == 0 and "TEST PASSED" in stdout
                          and re.search(r"^FAIL: 0$", stdout, re.M))
            checks[row["id"]] = {
                "compile": "passed" if result.returncode == 0 else "failed",
                "simulation": "passed" if passed else ("failed" if simulation else "not_run"),
                "summary": [line for line in stdout.splitlines() if line.startswith(("PASS:", "FAIL:", "TEST "))],
                "diagnostic": result.stderr.strip(),
            }
    report = {"simulator": version.stdout.splitlines()[0], "checks": checks}
    print(json.dumps(report, indent=2, sort_keys=True))
    if any(check["compile"] != "passed" or check["simulation"] == "failed" for check in checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
