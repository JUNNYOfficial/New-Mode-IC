"""Normalize the registered corpus and build reproducible training views."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ("id", "family", "topic", "split", "question", "answer")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def normalized_question(question):
    return " ".join(unicodedata.normalize("NFKC", question).casefold().split())


def read_records(registry, properties):
    records = []
    ids = set()
    questions = set()
    family_splits = {}
    topics = properties["topic"]["enum"]
    splits = properties["split"]["enum"]

    for source, details in registry.items():
        with (ROOT / details["path"]).open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t", strict=True)
            if reader.fieldnames != list(COLUMNS):
                raise ValueError(f"{source}: unexpected TSV header")
            for row in reader:
                location = f"{source}:{reader.line_num}"
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f"{location}: wrong number of fields")
                record = {key: unicodedata.normalize("NFC", value.strip()) for key, value in row.items()}
                if any(not value for value in record.values()):
                    raise ValueError(f"{location}: empty field")
                for key in ("id", "family"):
                    if not re.fullmatch(properties[key]["pattern"], record[key]):
                        raise ValueError(f"{location}: invalid {key}")
                if record["topic"] not in topics or record["split"] not in splits:
                    raise ValueError(f"{location}: invalid topic or split")
                record_id, family, split = (record[key] for key in ("id", "family", "split"))
                question = normalized_question(record["question"])
                if record_id in ids or question in questions:
                    raise ValueError(f"{location}: duplicate ID or question")
                if family_splits.setdefault(family, split) != split:
                    raise ValueError(f"{location}: family {family} appears in multiple splits")
                ids.add(record_id)
                questions.add(question)
                records.append({
                    **record,
                    "language": properties["language"]["const"],
                    "source": source,
                    "source_row": reader.line_num,
                    "quality": properties["quality"]["const"],
                })

    if set(splits) != {record["split"] for record in records}:
        raise ValueError("At least one sample is required in each split")
    return sorted(records, key=lambda record: record["id"])


def jsonl(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def make_outputs(records, splits):
    by_split = defaultdict(list)
    for record in records:
        by_split[record["split"]].append(record)

    outputs = {}
    split_summary = {}
    for split in splits:
        rows = by_split[split]
        split_summary[split] = {"count": len(rows), "topics": dict(Counter(row["topic"] for row in rows))}
        outputs[f"normalized/{split}.jsonl"] = jsonl(rows)
        outputs[f"pretrain/{split}.jsonl"] = jsonl(
            {"id": row["id"], "text": f"问题：{row['question']}\n解析：{row['answer']}"}
            for row in rows
        )
        outputs[f"sft/{split}.jsonl"] = jsonl(
            {"id": row["id"], "messages": [
                {"role": "user", "content": row["question"]},
                {"role": "assistant", "content": row["answer"]},
            ]}
            for row in rows
        )

    summary = {
        "records": len(records),
        "families": len({row["family"] for row in records}),
        "splits": split_summary,
        "sha256": {path: hashlib.sha256(content.encode("utf-8")).hexdigest()
                   for path, content in sorted(outputs.items())},
    }
    outputs["stats.json"] = json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "processed")
    parser.add_argument("--check", action="store_true", help="Compare with existing outputs without writing")
    args = parser.parse_args()
    registry = read_json(ROOT / "configs/datasets.json")
    properties = read_json(ROOT / "schema/ic-record.schema.json")["properties"]
    records = read_records(registry, properties)
    for filename, contents in make_outputs(records, properties["split"]["enum"]).items():
        path = args.out / filename
        expected = contents.encode("utf-8")
        if args.check:
            if not path.is_file() or path.read_bytes() != expected:
                parser.exit(1, f"Output differs: {path}\n")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)
    print(f"{'Checked' if args.check else 'Built'} {len(records)} records.")


if __name__ == "__main__":
    main()
