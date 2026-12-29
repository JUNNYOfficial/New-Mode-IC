"""Reconcile converted AnalogGym amplifier records against pinned source connectivity."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil

import pyarrow.parquet as pq

from src.build import ROOT, jsonl

REVISION = "0a9d1390ade361e2b4a2d33181e22367edbb8afc"
HUB_REVISION = "faff4be8a3e231a1ad052a71df41290aee9ae527"
UPSTREAM = f"https://github.com/CODA-Team/AnalogGym/blob/{REVISION}"
DATASET = f"https://huggingface.co/datasets/gcSniper2/analog-circuits-sky130/tree/{HUB_REVISION}"
RAILS = {"gnda": "vss", "vdda": "vdd", "0": "vss"}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def net(name):
    return RAILS.get(name.lower(), name.lower())


def declared_connectivity(content):
    devices = {}
    passive_types = {"i": "isrc", "r": "res", "c": "cap"}
    for line in content.splitlines():
        if not line.strip() or line.lstrip().startswith(("*", ".", "+")):
            continue
        name, *parts = line.lower().split()
        if name.startswith("xm") and len(parts) >= 5:
            pins, model = parts[:4], parts[4]
            if "pfet" in model:
                kind = "pmos"
            elif "nfet" in model:
                kind = "nmos"
            else:
                raise ValueError(f"Unsupported transistor class {model}")
            name = name[1:]
        elif name[0] in passive_types and len(parts) >= 2:
            kind, pins = passive_types[name[0]], parts[:2]
        else:
            raise ValueError(f"Unclassified upstream component {name}")
        if name in devices:
            raise ValueError(f"Repeated upstream component {name}")
        devices[name] = (kind, tuple(net(pin) for pin in pins))
    if not devices:
        raise ValueError("Empty source graph")
    return devices


def converted_connectivity(graph):
    return {
        d["name"].lower(): (d["type"], tuple(net(pin["net"]) for pin in d["pins"]))
        for d in graph["devices"]
    }


def load_sources(staged):
    selected = {}
    inventory = json.loads((staged / "inventory.json").read_text())
    for item in inventory:
        path = staged / item["name"]
        data = path.read_bytes()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if blob != item["sha"]:
            raise ValueError(f"Upstream Git blob differs: {item['path']}")
        if item["name"] == "LICENSE":
            if b"BSD 3-Clause License" not in data or b"CODA-Team" not in data:
                raise ValueError("Missing AnalogGym BSD-3-Clause notice")
            continue
        selected[f"analoggym_amp_{item['name'].lower()}"] = (
            item, declared_connectivity(data.decode("utf-8")), sha256(data)
        )
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloaded", type=Path, help="Pinned gcSniper2 Hub download")
    parser.add_argument("source", type=Path, help="Pinned AnalogGym netlists and Git-blob inventory")
    parser.add_argument("cleaned_train", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/training/analoggym-sky130")
    args = parser.parse_args()
    inventory = json.loads((args.downloaded / "inventory.json").read_text())
    if inventory["revision"] != HUB_REVISION:
        raise ValueError("Unexpected Hub revision")
    batch_report = json.loads((ROOT / "inventory/batches/second-pass.json").read_text())
    with args.cleaned_train.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != batch_report["analog"]["staged_train_sha256"]:
            raise ValueError("Input differs from leakage-cleaned training shard")
    sources = load_sources(args.source)
    counts = Counter()
    examples = []
    seen = set()
    for row in pq.read_table(args.cleaned_train, filters=[("source_dataset", "=", "analoggym")]).to_pylist():
        counts["reviewed"] += 1
        original = sources.get(row["base_circuit_id"])
        if not original:
            counts["held_unmatched_family"] += 1
            continue
        item, source_graph, source_hash = original
        graph = json.loads(row["netlist_json"])
        devices = converted_connectivity(graph)
        if len(graph["devices"]) != len(devices) or devices != source_graph:
            counts["held_connectivity_mismatch"] += 1
            continue
        metrics = json.loads(row["metrics"], parse_constant=lambda value: None)
        metrics = {key: value for key, value in metrics.items()
                   if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)}
        if not row["converged"] or not metrics:
            counts["held_missing_finite_metrics"] += 1
            continue
        conditions = json.loads(row["sim_params"], parse_constant=lambda value: None)
        record = {"netlist": graph, "simulation_conditions": conditions}
        key = sha256(encode([record, metrics]).encode())
        if key in seen:
            counts["duplicates_removed"] += 1
            continue
        seen.add(key)
        metadata = {
            "id": row["circuit_id"], "split": "train", "license": "Apache-2.0",
            "upstream_netlist_license": "BSD-3-Clause", "upstream_source_url": f"{UPSTREAM}/{item['path']}",
            "upstream_source_sha256": source_hash, "dataset_source": DATASET,
            "design_origin": "public_circuit_transformed", "observation_origin": "spice_simulation",
        }
        examples.append((metadata, record, metrics))
        counts["exported"] += 1

    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {
        "pretrain.jsonl.gz": gzip.compress(jsonl({
            **m, "text": encode({**r, "upstream_simulated_metrics": y}),
        } for m, r, y in examples).encode(), mtime=0),
        "sft.jsonl.gz": gzip.compress(jsonl({**m, "messages": [
            {"role": "user", "content": "Predict the upstream ngspice measurement metrics in JSON "
             "for this amplifier netlist and simulation configuration.\n" + encode(r)},
            {"role": "assistant", "content": encode(y)},
        ]} for m, r, y in examples).encode(), mtime=0),
    }
    for name, contents in outputs.items():
        (args.out / name).write_bytes(contents)
    shutil.copyfile(args.source / "LICENSE", args.out / "LICENSE-upstream")
    shutil.copyfile(args.source / "inventory.json", args.out / "upstream-files.json")
    for name in ("LICENSE", "NOTICE"):
        shutil.copyfile(args.downloaded / name, args.out / name)
    evidence = {
        "source_revision": REVISION, "hub_revision": HUB_REVISION,
        "counts": dict(counts), "curve_families": len({m["upstream_source_url"] for m, _, _ in examples}),
        "check": "exact device names, component types, and ordered pin nets after ground/supply aliases",
        "metrics": "upstream simulation targets, no local ngspice or parameter-equivalence replay",
        "output_sha256": {name: sha256(contents) for name, contents in outputs.items()},
    }
    (args.out / "verification.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print(encode(evidence))


if __name__ == "__main__":
    main()
