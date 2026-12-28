"""Build redistribution-ready RTL and verification views from pinned sources."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from src.build import ROOT, jsonl

MANIFEST = ROOT / "configs/upstream-rtl.json"
OUTPUT = ROOT / "data/commercial"
SPLITS = ("train", "validation", "test")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_sources():
    sources = json.loads(MANIFEST.read_text(encoding="utf-8"))
    inventory = {}
    repositories = set()
    for name, source in sources.items():
        if (not re.fullmatch(r"[a-z0-9-]+", name)
                or not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", source["repository"])
                or not re.fullmatch(r"[0-9a-f]{40}", source["revision"])
                or source["license"] != "MIT" or source["split"] not in SPLITS):
            raise ValueError(f"{name}: unapproved source metadata")
        repository = source["repository"].lower()
        if repository in repositories:
            raise ValueError(f"{name}: upstream repository registered twice")
        repositories.add(repository)
        texts = {}
        for path, digest in source["files"].items():
            relative = PurePosixPath(path)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"{name}: invalid path {path}")
            data = (ROOT / "data/upstream" / name / path).read_bytes()
            if sha256(data) != digest:
                raise ValueError(f"{name}: source digest differs for {path}")
            texts[path] = data.decode("utf-8").replace("\r\n", "\n")
        notice = texts[source["notice"]]
        if "Copyright" not in notice or "Permission is hereby granted" not in notice:
            raise ValueError(f"{name}: MIT permission or copyright missing")
        inventory[name] = texts
    return sources, inventory


# Keep string literals and escaped Verilog identifiers intact when ignoring comments.
VERILOG_TOKENS = re.compile(
    r'"(?:\\.|[^"\\])*"|\\\S+|//[^\n]*|/\*[\s\S]*?\*/|'
    r"[a-zA-Z0-9_$']+|===|!==|>>>|<<<|==|!=|>=|<=|&&|\|\||>>|<<|\+\+|--|[^\s]"
)


def fingerprint(code, language):
    if language == "verilog":
        tokens = [
            token for token in VERILOG_TOKENS.findall(code)
            if not token.startswith(("//", "/*"))
        ]
        return sha256(json.dumps(tokens, ensure_ascii=False).encode())
    # Exact normalized Python source, preserving significant indentation.
    return sha256(code.encode())


def verilog_notice(notice):
    return "\n".join("// " + line for line in notice.splitlines())


def build_rows(sources, inventory, report):
    rows = []
    seen = {}
    duplicates = []
    for key, config in sources.items():
        for module, unit in config["modules"].items():
            rtl = inventory[key][unit["rtl"]]
            interface = re.search(rf"^module\s+{re.escape(module)}\b[\s\S]*?^\s*\);", rtl, re.M)
            if not interface:
                raise ValueError(f"{key}: interface missing for {module}")
            checks = report["modules"][f"{key}/{module}"]
            examples = [("rtl", "verilog", unit["rtl"], unit["specification"])]
            if "testbench" in unit:
                examples.append(("testbench", "python", unit["testbench"], unit["test_specification"]))
            for kind, language, path, spec in examples:
                code = inventory[key][path]
                digest = fingerprint(code, language)
                record_id = f"{key}/{module}/{kind}"
                if (language, digest) in seen:
                    retained_id, split = seen[language, digest]
                    if config["split"] != split:
                        raise ValueError(f"{record_id}: exact duplicate crosses splits with {retained_id}")
                    duplicates.append({"removed": record_id, "retained": retained_id})
                    continue
                seen[language, digest] = (record_id, config["split"])
                if kind == "rtl":
                    instruction = "Implement the Verilog module using this interface."
                else:
                    instruction = "Write a self-checking cocotb suite for this Verilog module."
                notice = verilog_notice(inventory[key][config["notice"]])
                interface_text = f"{notice}\n\n{interface.group().strip()}"
                prompt = f"{instruction}\n\n{spec}\n\n```verilog\n{interface_text}\n```"
                rows.append({
                    "id": record_id, "project": key, "module": module, "kind": kind,
                    "language": language, "split": config["split"], "prompt": prompt,
                    "code": code, "license": config["license"], "description_license": "CC0-1.0",
                    "license_file": f"licenses/{key}.txt",
                    "source_url": f"{config['repository']}/blob/{config['revision']}/{path}",
                    "source_path": path, "source_revision": config["revision"],
                    "source_sha256": config["files"][path], "normalized_sha256": digest,
                    "verification": checks,
                })
    return rows, duplicates


def make_outputs(sources, inventory, report):
    rows, duplicates = build_rows(sources, inventory, report)
    outputs = {
        f"licenses/{name}.txt": inventory[name][source["notice"]] for name, source in sources.items()
    }
    for split in SPLITS:
        selected = [row for row in rows if row["split"] == split]
        outputs[f"normalized/{split}.jsonl"] = jsonl(selected)
        pretrain = []
        sft = []
        for row in selected:
            metadata = {field: row[field] for field in (
                "id", "license", "license_file", "source_url", "source_sha256", "description_license",
            )}
            licensed_code = row["code"]
            if "Permission is hereby granted" not in licensed_code:
                notice = outputs[row["license_file"]]
                licensed_code = f"{verilog_notice(notice)}\n\n{licensed_code}"
            pretrain.append({**metadata, "text": licensed_code})
            completion = licensed_code.rstrip("\n")
            sft.append({**metadata, "messages": [
                {"role": "user", "content": row["prompt"]},
                {"role": "assistant", "content": f"```{row['language']}\n{completion}\n```"},
            ]})
        outputs[f"pretrain/{split}.jsonl"] = jsonl(pretrain)
        outputs[f"sft/{split}.jsonl"] = jsonl(sft)
    stats = {
        "records": len(rows),
        "splits": dict(Counter(row["split"] for row in rows)),
        "kinds": dict(Counter(row["kind"] for row in rows)),
        "duplicate_rows": duplicates,
        "sha256": {path: sha256(contents.encode("utf-8")) for path, contents in sorted(outputs.items())},
    }
    outputs["stats.json"] = json.dumps(stats, indent=2, sort_keys=True) + "\n"
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--evidence", type=Path, default=OUTPUT / "verification.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sources, inventory = load_sources()
    report = json.loads(args.evidence.read_text(encoding="utf-8"))
    if report["manifest_sha256"] != sha256(MANIFEST.read_bytes()):
        parser.error("Verification report belongs to another source manifest")
    if report["local_bench_sha256"] != sha256((ROOT / "validation/spi_slave_mode0.sv").read_bytes()):
        parser.error("Verification report belongs to another SPI testbench")
    outputs = make_outputs(sources, inventory, report)
    for filename, contents in outputs.items():
        path = args.out / filename
        encoded = contents.encode("utf-8")
        if args.check:
            if not path.is_file() or path.read_bytes() != encoded:
                parser.exit(1, f"Output differs: {path}\n")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(encoded)
    print(f"{'Checked' if args.check else 'Built'} {json.loads(outputs['stats.json'])['records']} licensed records.")


if __name__ == "__main__":
    main()
