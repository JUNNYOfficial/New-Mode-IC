"""Create an isolated, timestamp-stripped real manufacturing sensor corpus."""

import argparse
from collections import Counter, defaultdict
import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile

from src.build import ROOT

SOURCE = "https://archive.ics.uci.edu/dataset/179/secom"
DOI = "https://doi.org/10.24432/C54305"
# The published measurement matrix has 590 columns. Labels are in a separate file.
SENSOR_COUNT = 590


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_samples(archive):
    with zipfile.ZipFile(archive) as release:
        raw = {name: release.read(name) for name in ("secom.data", "secom_labels.data", "secom.names")}
    lines = raw["secom.data"].decode("ascii").splitlines()
    labels = raw["secom_labels.data"].decode("ascii").splitlines()
    if len(lines) != len(labels) or len(lines) != 1567:
        raise ValueError("Unexpected sample or label count")
    samples = defaultdict(list)
    for index, (line, label_line) in enumerate(zip(lines, labels)):
        label = re.fullmatch(r'(-1|1)\s+"([^"]+)"', label_line)
        if not label:
            raise ValueError(f"Malformed label line {index + 1}")
        when = datetime.datetime.strptime(label[2], "%d/%m/%Y %H:%M:%S")
        raw_features = [float(x) for x in line.split()]
        if len(raw_features) != SENSOR_COUNT or any(math.isinf(x) for x in raw_features):
            raise ValueError(f"Unexpected feature values at sample {index + 1}")
        features = [v if math.isfinite(v) else None for v in raw_features]
        key = sha(encode(features).encode())
        samples[key].append((when, index, features, "fail" if label[1] == "1" else "pass"))
    return samples, {name: sha(value) for name, value in raw.items()}


def write_shard(path, rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("wb") as f, gzip.GzipFile(fileobj=f, mode="wb", filename="", mtime=0) as stream:
        for row in rows:
            stream.write((encode(row) + "\n").encode())
    return sha(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/real-deidentified/secom")
    args = parser.parse_args()
    samples, inputs = read_samples(args.archive)
    retained = []
    duplicates = conflicts = 0
    for key, rows in samples.items():
        if len({row[-1] for row in rows}) > 1:
            conflicts += len(rows)
            continue
        retained.append((key, *min(rows, key=lambda row: (row[0], row[1]))))
        duplicates += len(rows) - 1
    retained.sort(key=lambda row: (row[1], row[2]))
    cut1 = len(retained) * 70 // 100
    cut2 = len(retained) * 85 // 100
    while cut1 > 0 and retained[cut1][1] == retained[cut1 - 1][1]:
        cut1 -= 1
    while cut2 > cut1 and retained[cut2][1] == retained[cut2 - 1][1]:
        cut2 -= 1
    if not 0 < cut1 < cut2 < len(retained):
        raise ValueError("Chronological partitions are empty")
    hashes = {}
    splits = {}
    for name, group in (
        ("train", retained[:cut1]), ("validation", retained[cut1:cut2]), ("test", retained[cut2:]),
    ):
        items = [{"id": key, "split": name, "sensors": features, "outcome": outcome,
                  "license": "CC-BY-4.0", "observation_origin": "semiconductor_production_measurement"}
                 for key, _, _, features, outcome in group]
        splits[name] = {"rows": len(items), "outcomes": dict(Counter(x["outcome"] for x in items))}
        path = f"normalized/{name}.jsonl.gz"
        hashes[path] = write_shard(args.out / path, items)
        if name != "train":
            continue
        path = "pretrain/train.jsonl.gz"
        hashes[path] = write_shard(args.out / path, (
            {"id": item["id"], "license": "CC-BY-4.0", "text": encode({"sensors": item["sensors"]})}
            for item in items
        ))
        path = "sft/train.jsonl.gz"
        hashes[path] = write_shard(args.out / path, (
            {"id": item["id"], "license": "CC-BY-4.0", "messages": [
                {"role": "user", "content": "Predict pass or fail for this anonymous SECOM sensor vector. "
                 "Null denotes a missing measurement.\n" + encode(item["sensors"])},
                {"role": "assistant", "content": item["outcome"]},
            ]} for item in items
        ))
    report = {
        "source": SOURCE, "doi": DOI, "source_archive_sha256": sha(args.archive.read_bytes()),
        "source_sha256": inputs, "original_rows": 1567, "sensor_dimensions": SENSOR_COUNT,
        "exact_duplicate_rows_removed": duplicates, "conflicting_duplicate_rows_removed": conflicts,
        "splits": splits, "sha256": hashes,
        "transformations": ["removed timestamps", "preserved missing measurements as null",
                            "chronological 70/15/15 partition without equal timestamp crossing",
                            "labels: -1 to pass and 1 to fail"],
    }
    (args.out / "stats.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(encode(splits))


if __name__ == "__main__":
    main()
