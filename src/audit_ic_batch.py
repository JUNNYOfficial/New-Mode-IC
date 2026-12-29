"""Audit staged IC source files before any commercial training export."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OWNERS = ("FlowStateResearch", "gcSniper2", "beibeifeng", "clementchamalet")


def source_inventory(directory):
    inventory = json.loads((directory / "inventory.json").read_text(encoding="utf-8"))
    downloaded = {}
    for item in inventory["files"]:
        name = item["path"]
        path = directory / name
        if not path.is_file():
            continue
        if path.stat().st_size != item["size"]:
            raise ValueError(f"Downloaded size differs: {path}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if item.get("sha256") and item["sha256"] != digest:
            raise ValueError(f"Hub LFS hash differs: {path}")
        downloaded[name] = {"bytes": item["size"], "sha256": digest}
    return {"repo": inventory["repo"], "revision": inventory["revision"], "downloaded": downloaded}


def analog(directory):
    by_base = defaultdict(set)
    by_hash = defaultdict(set)
    seen_ids = set()
    duplicates = set()
    splits = {}
    for path in sorted((directory / "default").glob("*.parquet")):
        split = path.name.split("-", 1)[0]
        counts = Counter()
        for batch in pq.ParquetFile(path).iter_batches(columns=[
            "source_dataset", "circuit_id", "base_circuit_id", "converged", "netlist_json",
        ]):
            for row in batch.to_pylist():
                origin = row["source_dataset"]
                counts[origin] += 1
                circuit_id = origin, row["circuit_id"]
                if circuit_id in seen_ids:
                    duplicates.add(circuit_id)
                seen_ids.add(circuit_id)
                by_base[origin, row["base_circuit_id"]].add(split)
                payload = row["netlist_json"]
                data = json.loads(payload) if isinstance(payload, str) else payload
                canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
                by_hash[hashlib.sha256(canonical).hexdigest()].add(split)
                if bool(row["converged"]) != (split != "failed"):
                    raise ValueError(f"Unexpected convergence flag in {path}")
        splits[split] = {"rows": sum(counts.values()), "by_source": dict(counts)}
    expected = {"train", "validation", "test", "failed"}
    if expected != splits.keys():
        raise ValueError("Incomplete analog shard set")
    evaluation = {"validation", "test"}
    crosses = lambda values: sum("train" in s and bool(evaluation & s) for s in values)
    return {
        "status": "staged_source_dataset_mapping_requires_record_level_reconciliation",
        "splits": splits, "duplicate_source_circuit_ids": len(duplicates),
        "exact_netlist_repeat_count": sum(x["rows"] for x in splits.values()) - len(by_hash),
        "train_eval_crossing_base_ids": crosses(by_base.values()),
        "train_eval_crossing_exact_netlist_hashes": crosses(by_hash.values()),
    }


def waveforms(directory):
    repo_rows = pq.read_table(directory / "data/repos/train-00000.parquet").to_pylist()
    repositories = {(r["repo_full_name"], r["commit_sha"]): r for r in repo_rows}
    if len(repositories) != len(repo_rows):
        raise ValueError("Duplicate waveform repository revision")
    quarantined = Counter()
    seen_ids = set()
    traces = Counter()
    counts = Counter()
    files = sorted((directory / "data/waveforms").glob("*.parquet"))
    if not files:
        raise ValueError("No waveform shards")
    for path in files:
        for batch in pq.ParquetFile(path).iter_batches(columns=[
            "sample_id", "repo_full_name", "commit_sha", "license_spdx", "source_sha256", "trace_fingerprint",
        ]):
            for row in batch.to_pylist():
                counts["rows"] += 1
                if row["sample_id"] in seen_ids:
                    counts["duplicate_sample_ids"] += 1
                seen_ids.add(row["sample_id"])
                if row["trace_fingerprint"]:
                    traces[row["trace_fingerprint"]] += 1
                source = repositories.get((row["repo_full_name"], row["commit_sha"]))
                if not source or source["license_spdx"] != row["license_spdx"] or not str(source.get("license_text", "") or "").strip():
                    quarantined[row["repo_full_name"]] += 1
                elif re.fullmatch(r"[0-9a-f]{64}", row.get("source_sha256") or ""):
                    counts["matched_repo_license_and_source_hash_present"] += 1
                else:
                    counts["matched_repo_license_but_missing_source_hash"] += 1
    declared = sum(r["waveforms_count"] for r in repo_rows)
    if counts["rows"] != declared:
        raise ValueError(f"Waveform shards have {counts['rows']} rows, expected {declared}")
    return {
        "status": "staged_source_bundles_not_yet_matched_to_upstream_files",
        "repositories": len(repositories), "shards": len(files), "counts": dict(counts),
        "quarantined_by_repository": dict(quarantined),
        "repeated_trace_fingerprints": sum(n - 1 for n in traces.values()),
    }


def layout(directory):
    decisions = defaultdict(Counter)
    candidates = 0
    source_revision_missing = 0
    with (directory / "RELEASE_DECISIONS.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            status = row["release_status"]
            decisions[status][row["materialization_status"]] += 1
            if not re.fullmatch(r"[0-9a-f]{40}", row.get("source_commit") or ""):
                source_revision_missing += 1
            if status == "verified":
                candidates += 1
    return {
        "status": "evaluation_metadata_staged_no_layout_payload_exported",
        "layout_decision_rows": sum(sum(c.values()) for c in decisions.values()),
        "upstream_verified_candidates": candidates, "source_revision_missing": source_revision_missing,
        "decisions": {status: dict(c) for status, c in decisions.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "inventory/batches/first-pass.json")
    args = parser.parse_args()
    sources = {owner: source_inventory(args.source / owner) for owner in OWNERS}
    report = {
        "sources": sources,
        "downloaded_files": sum(len(source["downloaded"]) for source in sources.values()),
        "downloaded_bytes": sum(f["bytes"] for source in sources.values() for f in source["downloaded"].values()),
        "analog": analog(args.source / "gcSniper2"),
        "waveforms": waveforms(args.source / "beibeifeng"),
        "sky130_layout": layout(args.source / "clementchamalet"),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "sources"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
