"""Audit the pinned VeriScope distribution and export evaluation-only shards."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from src.build import ROOT, jsonl
from src.upstream import fingerprint

REVISION = "1dedc7a214d805a17f291a76272b8efb645d51a1"
HUB = "https://huggingface.co/datasets/Multilingual-Multimodal-NLP/VeriScope"
FIELDS = {"problem": "problem.md", "config_yaml": "config.yaml", "testbench": "testbench.v"}
COPYRIGHT = re.compile(r"\b(?:copyright|SPDX|all rights reserved|licensed under|creative commons)\b", re.I)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def audit(source):
    rows = read_rows(source / "data/test.jsonl")
    manifest = json.loads((source / "upstream/dataset_manifest.json").read_bytes())
    by_path = {entry["bundle_relpath"]: entry for entry in manifest}
    if len(by_path) != len(manifest) or {r["bundle_relpath"] for r in rows} != set(by_path):
        raise ValueError("Release JSONL and bundle manifest describe different tasks")
    existing = {
        fingerprint(row["code"], "verilog")
        for path in (ROOT / "data/commercial/normalized").glob("*.jsonl")
        for row in read_rows(path)
        if row["language"] == "verilog"
    }
    seen_ids, seen_content, duplicate_benches = set(), set(), Counter()
    records = []
    with tarfile.open(source / "upstream/VeriScope-bundles-v1.0.tar.gz") as archive:
        for row in sorted(rows, key=lambda entry: entry["problem_id"]):
            location = row["bundle_relpath"]
            path = PurePosixPath(location)
            entry = by_path[location]
            task_id = row["problem_id"]
            if (path.parts[0] != "bundles" or ".." in path.parts or path.name != task_id
                    or entry["problem_id"] != task_id or task_id in seen_ids
                    or entry["level"] != row["release_level"]
                    or entry["missing_required_files"]
                    or set(entry["included_files"]) != set(FIELDS.values())):
                raise ValueError(f"Invalid manifest entry: {location}")
            seen_ids.add(task_id)
            hashes = {}
            for field, filename in FIELDS.items():
                member = archive.getmember(f"{location}/{filename}")
                if not member.isfile():
                    raise ValueError(f"Unexpected archive member kind: {member.name}")
                with archive.extractfile(member) as stream:
                    data = stream.read()
                if data != row[field].encode("utf-8") or COPYRIGHT.search(row[field]):
                    raise ValueError(f"Source difference or separate rights notice: {member.name}")
                hashes[filename] = sha256(data)
            key = tuple(hashes.values())
            if key in seen_content:
                continue
            seen_content.add(key)
            bench_hash = fingerprint(row["testbench"], "verilog")
            if bench_hash in existing:
                raise ValueError(f"Testbench already present in commercial export: {task_id}")
            duplicate_benches[bench_hash] += 1
            records.append({
                **row, "split": "test", "license": "CC-BY-4.0", "source_revision": REVISION,
                "sha256": hashes,
            })
    return records, len(rows) - len(records), sum(n - 1 for n in duplicate_benches.values())


def compile_bench(row):
    with TemporaryDirectory(prefix="veriscope-compile-") as directory:
        path = Path(directory) / "testbench.v"
        path.write_text(row["testbench"], encoding="utf-8")
        if re.search(r"`include\b", row["testbench"]):
            return row["problem_id"], {"status": "not_run_external_include"}
        try:
            result = subprocess.run(
                ["iverilog", "-g2012", "-i", "-t", "null", path.name],
                cwd=directory, capture_output=True, text=True, timeout=12,
            )
        except subprocess.TimeoutExpired:
            return row["problem_id"], {"status": "timeout"}
    status = "passed" if result.returncode == 0 else "failed"
    return row["problem_id"], {"status": status, "diagnostics": result.stderr.strip()[:1600]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/evaluation/veriscope")
    args = parser.parse_args()
    source, output = args.source, args.out
    inputs = [
        "data/test.jsonl", "upstream/VeriScope-bundles-v1.0.tar.gz",
        "upstream/dataset_manifest.json", "upstream/LICENSE.md",
    ]
    license_text = (source / inputs[-1]).read_bytes()
    if b"https://creativecommons.org/licenses/by/4.0/" not in license_text:
        raise ValueError("Expected the official CC BY 4.0 dataset license notice")
    records, duplicates, shared_benches = audit(source)
    with ThreadPoolExecutor(max_workers=6) as executor:
        checks = dict(executor.map(compile_bench, records))
    simulator = subprocess.run(["iverilog", "-V"], capture_output=True, text=True, check=True).stdout.splitlines()[0]
    output.mkdir(parents=True, exist_ok=True)
    (output / "LICENSE-dataset.md").write_bytes(license_text)
    tiers = sorted({row["evaluated_level"] for row in records})
    shards = {}
    for tier in tiers:
        blob = gzip.compress(jsonl(row for row in records if row["evaluated_level"] == tier).encode(), mtime=0)
        filename = f"test-{tier}.jsonl.gz"
        (output / filename).write_bytes(blob)
        shards[filename] = sha256(blob)
    report = {
        "source": HUB, "revision": REVISION,
        "input_sha256": {f: sha256((source / f).read_bytes()) for f in inputs},
        "release_tasks": len(records) + duplicates, "exported_tasks": len(records),
        "duplicate_bundles_removed": duplicates, "additional_rows_sharing_bench_fingerprint": shared_benches,
        "tiers": dict(Counter(row["evaluated_level"] for row in records)),
        "shard_sha256": shards, "simulator": simulator,
        "method": "testbench-only compile with iverilog -g2012 -i -t null; missing DUT allowed",
        "compile_counts": dict(Counter(r["status"] for r in checks.values())), "compile": checks,
    }
    (output / "full-audit.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(report["exported_tasks"], report["compile_counts"], "duplicate bundles:", duplicates)


if __name__ == "__main__":
    main()
