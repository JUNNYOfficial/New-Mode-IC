"""Audit and replay one pinned permissively licensed waveform source family."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq

from src.build import ROOT, jsonl
from src.upstream import fingerprint

REPO = "Zubax/waveform_amplifier"
REVISION = "9c129a2c2a66b6a36450cc58fec9687af55288de"
HUB_REVISION = "41e578163f846962a95ba315a32b19fd886e0309"
UPSTREAM = f"https://github.com/{REPO}/blob/{REVISION}"
FIELDS = ["sample_id", "repo_full_name", "commit_sha", "source_bundle_json", "source_sha256",
          "rtl_files_json", "tb_file", "tb_module", "license_spdx"]
SUPPORT = {"hdl/q.vh": "hdl/q.vh", "62eab2361fc4dbf9.fir.memb": "hdl/62eab2361fc4dbf9.fir.memb"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def selected_rows(directory):
    rows = []
    for path in sorted(directory.glob("*.parquet")):
        for batch in pq.ParquetFile(path).iter_batches(columns=FIELDS, batch_size=16):
            rows.extend(row for row in batch.to_pylist()
                        if row["repo_full_name"] == REPO and row["commit_sha"] == REVISION)
    if not rows:
        raise ValueError("No pinned source rows found")
    return sorted(rows, key=lambda row: row["sample_id"])


def checked_sources(archive, row):
    bundle = json.loads(row["source_bundle_json"])
    rtl = json.loads(row["rtl_files_json"])
    paths = [*rtl, row["tb_file"]]
    if row["license_spdx"] != "MIT" or sha(json.dumps(bundle, sort_keys=True).encode()) != row["source_sha256"]:
        raise ValueError(f"Unexpected dataset license tag or hash for {row['sample_id']}")
    if len(set(paths)) != len(paths) or not set(paths) <= bundle.keys():
        raise ValueError(f"Missing or repeated paths for {row['sample_id']}")
    archive_root = f"waveform_amplifier-{REVISION}"
    for path, text in bundle.items():
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or "\\" in path:
            raise ValueError(f"Unsafe source path {path}")
        member = archive.getmember(f"{archive_root}/{path}")
        if not member.isfile():
            raise ValueError(f"Not a regular upstream file: {path}")
        with archive.extractfile(member) as stream:
            if stream.read() != text.encode("utf-8"):
                raise ValueError(f"Upstream bytes differ: {path}")
        if re.search(r"\$(system|fopen|fscanf|finish_and_return)\b", text):
            raise ValueError(f"External file or process access: {path}")
        include_names = re.findall(r'`include\s+"([^"]+)"', text)
        if any(name != "q.vh" for name in include_names) or text.count("`include") != len(include_names):
            raise ValueError(f"Unrecognized include directive in {path}")
        if re.search(r"\$readmem[hb]\b", text) and (
            path != "hdl/fir.v" or re.findall(r"\$readmem[hb]\s*\(([^;]+)\);", text) != ["COEF_FILE, h"]
        ):
            raise ValueError(f"Unexpected memory-file access in {path}")
    return bundle, paths


def replay(row, bundle, paths, support):
    if row["tb_file"] == "hdl/fir_tb.v":
        return {"compile": "not_run", "simulation": "not_run", "diagnostic": "Required fir_test.N5.Q1015.memb is absent from the pinned archive."}
    with TemporaryDirectory(prefix="ic-zubax-") as directory:
        root = Path(directory)
        for path, content in (bundle | support).items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content.encode("utf-8"))
        compiled = subprocess.run(
            ["iverilog", "-g2012", "-I", "hdl", "-s", row["tb_module"], "-o", "sim.vvp", *paths],
            cwd=root, capture_output=True, text=True, timeout=15,
        )
        if compiled.returncode:
            return {"compile": "failed", "simulation": "not_run", "diagnostic": compiled.stderr[:1000]}
        try:
            simulated = subprocess.run(["vvp", "-n", "sim.vvp"], cwd=root, capture_output=True,
                                       text=True, timeout=15)
        except subprocess.TimeoutExpired:
            return {"compile": "passed", "simulation": "timeout"}
        errors = re.search(r"(^|\n)\s*(?:ERROR|FATAL):", simulated.stdout + simulated.stderr)
        status = "passed" if simulated.returncode == 0 and not errors else "failed"
        return {"compile": "passed", "simulation": status, "stdout": simulated.stdout[:700],
                "diagnostic": simulated.stderr[:700]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("waveform_shards", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/training/zubax-waveform")
    args = parser.parse_args()
    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    sources, checks, sft = {}, {}, []
    with tarfile.open(args.archive) as archive:
        full_notice = archive.extractfile(f"waveform_amplifier-{REVISION}/LICENSE").read()
        if b"MIT License" not in full_notice or b"Zubax Robotics" not in full_notice:
            raise ValueError("Expected the pinned Zubax MIT license")
        notice = "\n".join("// " + line for line in full_notice.decode().splitlines())
        support = {
            path: archive.extractfile(f"waveform_amplifier-{REVISION}/{original}").read().decode()
            for path, original in SUPPORT.items()
        }
        for row in selected_rows(args.waveform_shards):
            bundle, paths = checked_sources(archive, row)
            test_path = row["tb_file"]
            testbench = bundle[test_path]
            if not re.search(r"`REQUIRE\s*\(", testbench):
                checks[row["sample_id"]] = {
                    "original_tb": test_path, "files_matched": len(bundle),
                    "compile": "not_run", "simulation": "not_run",
                    "diagnostic": "Testbench has no active REQUIRE checks.",
                }
                continue
            run = replay(row, bundle, paths, support)
            checks[row["sample_id"]] = {"original_tb": test_path, "files_matched": len(bundle), **run}
            if run["simulation"] != "passed":
                continue
            for path, code in (bundle | {"hdl/q.vh": support["hdl/q.vh"]}).items():
                digest = fingerprint(code, "verilog")
                if digest not in sources:
                    sources[digest] = {
                        "id": digest, "license": "MIT", "source_url": f"{UPSTREAM}/{path}",
                        "source_sha256": sha(code.encode()), "design_origin": "public_rtl_design",
                        "observation_origin": "digital_simulation",
                        "text": f"{notice}\n\n{code}",
                    }
            rtl = "\n\n".join(f"// {path}\n{bundle[path]}" for path in paths if path != test_path)
            rtl += "\n\n// hdl/q.vh\n" + support["hdl/q.vh"]
            question = (f"Write a self-checking Verilog testbench named {row['tb_module']} for the supplied "
                        "RTL. Include stimuli, checks and a simulation termination condition."
                        f"\n\n```verilog\n{notice}\n\n{rtl}\n```")
            answer = f"```verilog\n{notice}\n\n{testbench}\n```"
            sft.append({"id": row["sample_id"], "license": "MIT", "source_url": f"{UPSTREAM}/{test_path}",
                        "design_origin": "public_rtl_design", "observation_origin": "digital_simulation",
                        "messages": [{"role": "user", "content": question},
                                     {"role": "assistant", "content": answer}]})
    outputs = {"pretrain.jsonl": jsonl(sources.values()), "sft.jsonl": jsonl(sft)}
    for name, text in outputs.items():
        (output / name).write_bytes(text.encode())
    (output / "LICENSE").write_bytes(full_notice)
    (output / "support").mkdir(exist_ok=True)
    for path, data in support.items():
        (output / "support" / Path(path).name).write_bytes(data.encode())
    simulator = subprocess.run(["iverilog", "-V"], text=True, capture_output=True, check=True).stdout.splitlines()[0]
    report = {"repo": REPO, "revision": REVISION, "waveform_index_revision": HUB_REVISION,
              "archive_sha256": sha(args.archive.read_bytes()), "simulator": simulator,
              "pretrain_rows": len(sources), "sft_rows": len(sft), "checks": checks,
              "simulation_outcomes": dict(Counter(r["simulation"] for r in checks.values())),
              "support_sha256": {path: sha(data.encode()) for path, data in support.items()},
              "output_sha256": {name: sha(text.encode()) for name, text in outputs.items()}}
    (output / "verification.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: report[k] for k in ("pretrain_rows", "sft_rows", "simulation_outcomes")}))


if __name__ == "__main__":
    main()
