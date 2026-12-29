"""Build training views for FlowTraj's generated, train-only design cohort."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
REPO = "FlowStateResearch/flowtraj-fpga"
REVISION = "6cb29e3b5e6cd2cdc0699af8bad23f7085069556"
RELEASE = f"https://huggingface.co/datasets/{REPO}/blob/{REVISION}"
TABLES = ("synth_transitions", "pnr_transitions")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def json_object(value):
    if not value:
        return {}
    parsed = json.loads(value, parse_constant=lambda token: None)
    if not isinstance(parsed, dict):
        raise ValueError("Expected object-valued JSON in upstream fields")
    return parsed


def finite_metrics(values):
    return {
        key: value for key, value in values.items()
        if isinstance(value, (bool, int)) or isinstance(value, float) and math.isfinite(value)
    }


def source_files(source):
    inventory = json.loads((source / "inventory.json").read_text(encoding="utf-8"))
    if inventory["repo"] != REPO or inventory["revision"] != REVISION:
        raise ValueError("Unexpected FlowTraj source or revision")
    selected = {"README.md", "NOTICE.md", "data/manifests/designs.parquet"}
    train_tables = {table: [] for table in TABLES}
    for file in inventory["files"]:
        relative = file["path"]
        for table, paths in train_tables.items():
            if relative.startswith(f"data/{table}/train-") and relative.endswith(".parquet"):
                paths.append(relative)
                selected.add(relative)
    evidence = {}
    for file in inventory["files"]:
        relative = file["path"]
        if relative not in selected:
            continue
        data = (source / relative).read_bytes()
        digest = sha256(data)
        if len(data) != file["size"] or file.get("sha256") and file["sha256"] != digest:
            raise ValueError(f"Source file changed: {relative}")
        evidence[relative] = digest
    if evidence.keys() != selected or any(not paths for paths in train_tables.values()):
        raise ValueError("Missing required input files")
    return train_tables, evidence


def select_designs(source):
    readme = (source / "README.md").read_text(encoding="utf-8")
    notice = (source / "NOTICE.md").read_text(encoding="utf-8")
    if "CC0-1.0" not in notice or "CC-BY-4.0" not in readme:
        raise ValueError("Expected design and derived-table license notices")
    manifest = pq.read_table(source / "data/manifests/designs.parquet").to_pylist()
    designs = {row["design_id"]: row for row in manifest}
    groups = defaultdict(set)
    for row in manifest:
        groups[row["group"]].add(row["split"])
    if len(designs) != len(manifest) or any(len(splits) != 1 for splits in groups.values()):
        raise ValueError("Source design IDs or split groups are inconsistent")
    allowed = {
        name: row for name, row in designs.items()
        if row["kind"] == "gen" and row["license"] == "CC0-1.0 (generated)"
        and row["split"] == "train" and not row["states_withheld"]
    }
    if not allowed:
        raise ValueError("No eligible generated training designs")
    return designs, allowed


def project(row, design, table):
    context = {
        "template": design["template"],
        "design_parameters": json_object(design["params_json"]),
        "tool": row["tool"],
        "tool_image": row["image_tag"],
        "seed": row["seed"],
        "stage_from": row["stage_from"],
        "stage_to": row["stage_to"],
        "step_index": row["step_idx"],
        "action": row["action_type"],
        "action_parameters": json_object(row["params_json"]),
    }
    if table == "synth_transitions":
        context.update(policy=row["policy"], operation=row["op"])
        context["metrics_before"] = finite_metrics(json_object(row["metrics_t_json"]))
    else:
        context.update(device=row["device"], device_family=row["device_family"])
        context["flow_options"] = {
            key: row[key] for key in ("extra_io_wrap", "extra_synth_opts", "extra_cfg_id",
                                     "extra_fref", "extra_tight_mult") if row[key] is not None
        }
    outcome = {
        "status": row["exit_status"],
        "metrics_after": finite_metrics(json_object(row["metrics_t1_json"])),
    }
    if row["failure_label"]:
        outcome["failure_label"] = row["failure_label"]
    if table == "pnr_transitions":
        for key in ("timing_met", "route_success"):
            if row[key] is not None:
                outcome[key] = row[key]
    return context, outcome


def make_rows(source, tables, designs, allowed):
    examples = []
    counts = defaultdict(Counter)
    fingerprints = set()
    for table, files in sorted(tables.items()):
        for filename in sorted(files):
            count = counts[table]
            offset = 0
            for batch in pq.ParquetFile(source / filename).iter_batches():
                for row in batch.to_pylist():
                    offset += 1
                    count["input"] += 1
                    design_id = row["design_id"]
                    if row["split"] != "train" or designs[design_id]["split"] != "train":
                        raise ValueError(f"Unexpected split in {filename}, row {offset}")
                    if design_id not in allowed:
                        count["excluded_design"] += 1
                        continue
                    context, outcome = project(row, allowed[design_id], table)
                    key = sha256(encode([table, context, outcome]).encode())
                    if key in fingerprints:
                        count["duplicate"] += 1
                        continue
                    fingerprints.add(key)
                    examples.append({
                        "id": key, "design_id": design_id, "kind": table, "input": context,
                        "observed_output": outcome, "source_path": filename,
                        "source_row": offset, "trajectory_id": row["trajectory_id"],
                        "license": "CC-BY-4.0", "design_license": "CC0-1.0",
                        "source_url": f"{RELEASE}/{filename}", "source_revision": REVISION,
                    })
                    count["exported"] += 1
    return examples, counts


def clean_across_seeds(examples):
    seen = set()
    retained = []
    removed = Counter()
    for row in examples:
        context = {key: value for key, value in row["input"].items() if key != "seed"}
        key = sha256(encode([row["kind"], row["design_id"], context, row["observed_output"]]).encode())
        if key in seen:
            removed[row["kind"]] += 1
        else:
            seen.add(key)
            retained.append(row)
    return retained, removed


def export(output, examples, context_counts):
    (output / "pretrain").mkdir(parents=True, exist_ok=True)
    (output / "sft").mkdir(exist_ok=True)
    digest_by_file = {}
    conflicts = Counter()
    for table in TABLES:
        selected = [row for row in examples if row["kind"] == table]
        for mode in ("pretrain", "sft"):
            filename = f"{mode}/{table}.jsonl.gz"
            path = output / filename
            with path.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as stream:
                for row in selected:
                    if mode == "sft" and context_counts[table, encode(row["input"])] > 1:
                        conflicts[table] += 1
                        continue
                    keys = ("id", "design_id", "kind", "license", "design_license", "source_url",
                            "source_path", "source_row", "source_revision", "trajectory_id")
                    example = {key: row[key] for key in keys}
                    if mode == "pretrain":
                        example["text"] = encode({
                            "flow_step": row["input"], "observed_result": row["observed_output"],
                        })
                    else:
                        example["messages"] = [
                            {"role": "user", "content": "Predict the observed outcome of this EDA step. "
                              "Return a JSON object with status and available metrics.\n" + encode(row["input"])},
                            {"role": "assistant", "content": encode(row["observed_output"])},
                        ]
                    stream.write((encode(example) + "\n").encode())
            digest_by_file[filename] = sha256(path.read_bytes())
    return digest_by_file, conflicts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned Hugging Face checkout with inventory.json")
    parser.add_argument("--out", type=Path, default=ROOT / "data/training/flowtraj")
    parser.add_argument("--second-pass", action="store_true", help="Collapse identical outcomes across random seeds")
    args = parser.parse_args()
    tables, source_hashes = source_files(args.source)
    designs, allowed = select_designs(args.source)
    examples, counts = make_rows(args.source, tables, designs, allowed)
    context_counts = Counter((row["kind"], encode(row["input"])) for row in examples)
    first_pass_rows = len(examples)
    seed_duplicates = Counter()
    if args.second_pass:
        examples, seed_duplicates = clean_across_seeds(examples)
    output_hashes, conflicts = export(args.out, examples, context_counts)
    report = {
        "repository": REPO, "revision": REVISION, "source_sha256": source_hashes,
        "output_sha256": output_hashes, "eligible_designs": len(allowed),
        "represented_designs": len({row["design_id"] for row in examples}),
        "pretrain_rows": len(examples), "sft_rows": len(examples) - sum(conflicts.values()),
        "conflicting_context_rows_excluded_from_sft": dict(conflicts),
        "first_pass_rows": first_pass_rows,
        "second_pass": args.second_pass,
        "seed_only_duplicate_rows_removed": dict(seed_duplicates),
        "tables": {name: dict(counter) for name, counter in counts.items()},
        "validation": "input integrity, design/group isolation, exact example deduplication and target conflict filtering",
    }
    (args.out / "stats.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (args.out / "UPSTREAM-NOTICE.md").write_bytes((args.source / "NOTICE.md").read_bytes())
    print(json.dumps({k: report[k] for k in ("represented_designs", "pretrain_rows", "sft_rows", "tables")}))


if __name__ == "__main__":
    main()
