"""Second-pass isolation checks for the staged analog and waveform corpora."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from tempfile import NamedTemporaryFile

import pyarrow as pa
import pyarrow.parquet as pq

from src.audit_ic_batch import source_inventory

ROOT = Path(__file__).resolve().parents[1]
SPDX = re.compile(r"SPDX-License-Identifier\s*:\s*([^\r\n*]+)", re.I)
RESTRICTIVE = re.compile(
    r"(?<![\w-])(?:A?GPL|LGPL)(?:-[0-9.]|\b)|CC-BY-N[CD]|non[- ]commercial use only|"
    r"for (?:academic|research) use only|not (?:for|permitted for) commercial use",
    re.I,
)


def json_value(value):
    if not isinstance(value, str):
        return value
    return json.loads(value, parse_constant=lambda token: None)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def analog_train(directory, output):
    source = source_inventory(directory)
    split_paths = {}
    for split in ("train", "validation", "test", "failed"):
        files = sorted((directory / "default").glob(f"{split}-*.parquet"))
        if len(files) != 1 or f"default/{files[0].name}" not in source["downloaded"]:
            raise ValueError(f"Expected one verified {split} shard")
        split_paths[split] = files[0]

    eval_hashes = defaultdict(set)
    for split in ("validation", "test"):
        for batch in pq.ParquetFile(split_paths[split]).iter_batches(columns=["netlist_json"]):
            for value in batch["netlist_json"].to_pylist():
                eval_hashes[sha256(encode(json_value(value)).encode())].add(split)

    train = pq.ParquetFile(split_paths["train"])
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "analog-train-staged.parquet"
    counts = Counter()
    overlap = []
    by_conditions = {}
    outcome_key = {}
    conflicts = set()
    with NamedTemporaryFile(dir=output, suffix=".parquet", delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with pq.ParquetWriter(temporary_path, train.schema_arrow, compression="zstd") as writer:
            for batch in train.iter_batches(batch_size=2048):
                retained = []
                for row in batch.to_pylist():
                    counts["input_train"] += 1
                    key = sha256(encode(json_value(row["netlist_json"])).encode())
                    if key in eval_hashes:
                        overlap.append({"circuit_id": row["circuit_id"], "source_dataset": row["source_dataset"],
                                        "netlist_sha256": key, "eval_splits": sorted(eval_hashes[key])})
                        counts["removed_train_eval_overlap"] += 1
                        continue
                    params = json_value(row["sim_params"])
                    metric = encode(json_value(row["metrics"]))
                    condition = encode([row["source_dataset"], row["pdk"], key, params])
                    # Keep distinct simulation results; a disagreement may be
                    # meaningful, but it needs adjudication before SFT.
                    if condition in outcome_key and outcome_key[condition] != metric:
                        conflicts.add(condition)
                    outcome_key.setdefault(condition, metric)
                    record_key = sha256(encode([condition, metric, row["converged"], row["error"]]).encode())
                    if record_key in by_conditions:
                        counts["removed_exact_train_duplicate"] += 1
                        continue
                    by_conditions[record_key] = row["circuit_id"]
                    retained.append(row)
                    counts["retained_train"] += 1
                if retained:
                    writer.write_table(pa.Table.from_pylist(retained, schema=train.schema_arrow))
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)

    if counts["input_train"] != (counts["retained_train"] + counts["removed_train_eval_overlap"]
                                  + counts["removed_exact_train_duplicate"]):
        raise ValueError("Analog row accounting differs")
    with destination.open("rb") as stream:
        output_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "source": source["repo"], "revision": source["revision"],
        "status": "staged_only_source_licenses_not_yet_reconciled",
        "counts": dict(counts),
        "training_netlists_removed_for_eval_overlap": overlap,
        "same_conditions_distinct_metrics_groups": len(conflicts),
        "preserved_nontraining_splits": {
            split: {"rows": pq.ParquetFile(split_paths[split]).metadata.num_rows,
                    "sha256": source["downloaded"][f"default/{split_paths[split].name}"]["sha256"]}
            for split in ("validation", "test", "failed")
        },
        "staged_train_filename": destination.name, "staged_train_sha256": output_sha,
    }


def waveform_index(directory):
    source = source_inventory(directory)
    repos = pq.read_table(directory / "data/repos/train-00000.parquet").to_pylist()
    rights = {(row["repo_full_name"], row["commit_sha"]): row for row in repos}
    samples = []
    ids, content_hashes, trace_hashes = set(), set(), set()
    for shard in sorted((directory / "data/waveforms").glob("*.parquet")):
        for batch in pq.ParquetFile(shard).iter_batches(batch_size=12, columns=[
            "sample_id", "source_bundle_json", "source_sha256", "trace_fingerprint",
            "rtl_files_json", "tb_file", "repo_full_name", "commit_sha", "license_spdx",
        ]):
            for row in batch.to_pylist():
                sample = row["sample_id"]
                if sample in ids:
                    raise ValueError(f"Duplicate sample ID: {sample}")
                ids.add(sample)
                bundle = json.loads(row["source_bundle_json"])
                digest = sha256(json.dumps(bundle, sort_keys=True).encode())
                source_repo = rights.get((row["repo_full_name"], row["commit_sha"]))
                listed = set(json.loads(row["rtl_files_json"])) | {row["tb_file"]}
                present = isinstance(bundle, dict) and listed <= set(bundle)
                valid_paths = present and all(
                    path and not PurePosixPath(path).is_absolute()
                    and ".." not in PurePosixPath(path).parts and "\\" not in path
                    and isinstance(text, str) for path, text in bundle.items()
                )
                declared = sorted({
                    match.group(1).strip().strip(" \t/;")
                    for text in bundle.values() if isinstance(text, str) for match in SPDX.finditer(text)
                })
                reasons = []
                if digest != row["source_sha256"]:
                    reasons.append("bundle_hash_mismatch")
                if not valid_paths:
                    reasons.append("invalid_or_missing_listed_file")
                if not source_repo or row["license_spdx"] != source_repo["license_spdx"]:
                    reasons.append("repo_license_join_mismatch")
                elif not str(source_repo.get("license_text") or "").strip():
                    reasons.append("license_text_missing")
                if any(value != row["license_spdx"] for value in declared):
                    reasons.append("file_spdx_differs_from_repository")
                if any(RESTRICTIVE.search(text[:6000]) for text in bundle.values() if isinstance(text, str)):
                    reasons.append("file_header_requires_review")
                if digest in content_hashes or row["trace_fingerprint"] in trace_hashes:
                    reasons.append("duplicate_source_or_trace")
                content_hashes.add(digest)
                trace_hashes.add(row["trace_fingerprint"])
                samples.append({
                    "sample_id": sample, "repo": row["repo_full_name"], "revision": row["commit_sha"],
                    "license_label": row["license_spdx"], "file_spdx_markers": declared,
                    "source_bundle_sha256": row["source_sha256"], "source_shard": shard.name,
                    "status": "quarantined" if reasons else "pending_upstream_file_match",
                    "reasons": reasons,
                })
    if len(samples) != sum(row["waveforms_count"] for row in repos):
        raise ValueError("Waveform rows differ from provenance table")
    return {
        "source": source["repo"], "revision": source["revision"],
        "counts": dict(Counter(sample["status"] for sample in samples)),
        "reason_counts": dict(Counter(reason for sample in samples for reason in sample["reasons"])),
        "samples": samples,
    }


def layout_index(directory, staged):
    source = source_inventory(directory)
    decisions = Counter()
    verified = []
    fields = ("cell_id", "bundle", "manifest_sha256", "source_repository", "source_commit", "golden_provenance")
    with (directory / "RELEASE_DECISIONS.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            status = row["release_status"]
            decisions[status] += 1
            if status != "verified":
                continue
            if (row["materialization_status"] != "materialized"
                    or row["golden_provenance"] != "source_schematic"
                    or not re.fullmatch(r"[0-9a-f]{40}", row["source_commit"])
                    or not re.fullmatch(r"[0-9a-f]{64}", row["manifest_sha256"])):
                raise ValueError(f"Inconsistent verified layout decision: {row['cell_id']}")
            verified.append({**{field: row[field] for field in fields}, "split": "evaluation"})
    for field in ("cell_id", "bundle", "manifest_sha256"):
        if len({row[field] for row in verified}) != len(verified):
            raise ValueError(f"Duplicate verified layout {field}")
    index = staged / "sky130-evaluation-index.jsonl"
    index.write_text("".join(encode(row) + "\n" for row in verified), encoding="utf-8")
    return {
        "source": source["repo"], "revision": source["revision"], "decisions": dict(decisions),
        "unique_evaluation_candidates": len(verified),
        "status": "evaluation_index_only_bundle_licenses_not_reconciled",
        "index_filename": index.name, "index_sha256": sha256(index.read_bytes()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=ROOT / "inventory/batches/second-pass.json")
    args = parser.parse_args()
    analog = analog_train(args.source / "gcSniper2", args.staged)
    wave = waveform_index(args.source / "beibeifeng")
    args.staged.mkdir(parents=True, exist_ok=True)
    index_path = args.staged / "waveform-audit-index.jsonl"
    index_path.write_text("".join(encode(row) + "\n" for row in wave.pop("samples")), encoding="utf-8")
    wave["index_filename"] = index_path.name
    wave["index_sha256"] = sha256(index_path.read_bytes())
    layout = layout_index(args.source / "clementchamalet", args.staged)
    report = {"analog": analog, "waveforms": wave, "sky130_layout": layout}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(encode({"analog": analog["counts"], "waveforms": wave["counts"],
                  "layout_candidates": layout["unique_evaluation_candidates"]}))


if __name__ == "__main__":
    main()
