"""Build a small RTL training batch after exact upstream and simulation checks."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq

from src.build import ROOT, jsonl
from src.prepare_zubax_waveform import FIELDS
from src.upstream import fingerprint

HUB_REVISION = "41e578163f846962a95ba315a32b19fd886e0309"
SOURCES = {
    "lauchinyuan/Booth4_wallace_MULT16_16": ("6d453ff44567ee35a52a1fb390469ff402a7deb2", "multiplier"),
    "asj108/verilog-digital-design-basics": ("862b6218380393f4eda0ec0b2b116e40623d5852", "logic-basics"),
    "crmaykish/verilog-65c51": ("bb36b6f1f144cd70950211482715f28cd074f33d", "acia"),
    "s-bear/verilog-basics": ("cefc07d3bf2ce3878691c97f9a8e7f765d102ee1", "gates"),
}
RESTRICTED_IO = re.compile(r"\$(system|fopen|fread|readmem[hb]|fscanf|finish_and_return)\b|"
                           r"`include\b|\bDPI-C\b")
SPDX = re.compile(r"SPDX-License-Identifier\s*:\s*([^\r\n*]+)", re.I)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def read_release(path):
    with tarfile.open(path) as archive:
        files = {}
        for member in archive.getmembers():
            if member.isfile() and "/" in member.name:
                relative = member.name.split("/", 1)[1]
                with archive.extractfile(member) as stream:
                    files[relative] = stream.read()
    license_files = [name for name in files if re.match(r"(^|/)(licen[cs]e|copying|notice)(\.|$)", name, re.I)]
    if len(license_files) != 1 or "/" in license_files[0]:
        raise ValueError("Expected a single top-level license; additional notices need separate review")
    license_file = license_files[0]
    notice = files[license_file].decode("utf-8")
    if "MIT License" not in notice or "Permission is hereby granted" not in notice or "Copyright" not in notice:
        raise ValueError("Upstream MIT grant not found")
    return files, license_file, notice


def check_bundle(row, files):
    bundle = json.loads(row["source_bundle_json"])
    paths = [*json.loads(row["rtl_files_json"]), row["tb_file"]]
    if not isinstance(bundle, dict) or not set(paths) <= bundle.keys() or len(paths) != len(set(paths)):
        raise ValueError("Manifest is missing listed paths or has duplicates")
    if row["license_spdx"] != "MIT" or digest(json.dumps(bundle, sort_keys=True).encode()) != row["source_sha256"]:
        raise ValueError("Dataset license label or code-bundle checksum differs")
    for filename, code in bundle.items():
        relative = PurePosixPath(filename)
        if relative.is_absolute() or ".." in relative.parts or "\\" in filename:
            raise ValueError(f"Unsupported source path {filename}")
        if files.get(filename) != code.encode():
            raise ValueError(f"Upstream bytes differ: {filename}")
        if any(tag.strip().strip("/ ") != "MIT" for tag in SPDX.findall(code)):
            raise ValueError(f"Separate SPDX marker requires review: {filename}")
        if re.search(r"non[- ]commercial|research use only|all rights reserved", code[:4500], re.I):
            raise ValueError(f"Separate source header requires review: {filename}")
    return bundle, paths


def replay(row, bundle, paths):
    if any(RESTRICTED_IO.search(code) for code in bundle.values()):
        return {"compile": "not_run", "simulation": "not_run", "reason": "External dependency or file access"}
    dump_paths = []
    for code in bundle.values():
        local_dumps = re.findall(r'\$dumpfile\s*\(\s*"([^"]+)"\s*\)', code)
        if len(local_dumps) != len(re.findall(r"\$dumpfile\s*\(", code)) or any(
            PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts
            or "\\" in name or not name.endswith(".vcd") for name in local_dumps
        ):
            return {"compile": "not_run", "simulation": "not_run", "reason": "Nonlocal dump path"}
        dump_paths.extend(local_dumps)
    with TemporaryDirectory(prefix="ic-rtl-review-") as directory:
        root = Path(directory)
        for name in dump_paths:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
        for name, code in bundle.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(code.encode())
        try:
            compiled = subprocess.run(
                ["iverilog", "-g2012", "-s", row["tb_module"], "-o", "sim.vvp", *paths],
                cwd=root, capture_output=True, text=True, timeout=10,
            )
        except subprocess.TimeoutExpired:
            return {"compile": "timeout", "simulation": "not_run"}
        if compiled.returncode:
            return {"compile": "failed", "simulation": "not_run", "reason": compiled.stderr[:650]}
        tb = bundle[row["tb_file"]]
        if not re.search(r'"[^"\n]*\bPASS(?:ED)?\s*[:! ]', tb, re.I) or not re.search(r"\berrors?\b|\$fatal", tb, re.I):
            return {"compile": "passed", "simulation": "not_run", "reason": "No explicit self-check success criterion"}
        try:
            simulated = subprocess.run(["vvp", "-n", "sim.vvp"], cwd=root, capture_output=True,
                                       text=True, timeout=8)
        except subprocess.TimeoutExpired:
            return {"compile": "passed", "simulation": "timeout"}
    log = simulated.stdout + simulated.stderr
    failed = simulated.returncode or re.search(r"(?m)^\s*(?:FAIL(?:ED)?|ERROR|FATAL)\s*:", log)
    passed = re.search(r"(?m)^\s*PASS(?:ED)?\s*[:! ]", log)
    return {"compile": "passed", "simulation": "passed" if passed and not failed else "failed", "log": log[-700:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("waveform_shards", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "data/training/openrtl-round-2")
    parser.add_argument("--sources", type=Path, help="JSON mapping from repository to [commit, archive stem]")
    parser.add_argument("--exclude-existing", action="store_true",
                        help="Filter overlaps with existing RTL training and independent evaluation")
    parser.add_argument("--prior-round", action="append", default=[], help="Additional existing training package name for deduplication")
    args = parser.parse_args()
    sources = json.loads(args.sources.read_text(encoding="utf-8")) if args.sources else SOURCES
    for repo, (revision, short) in sources.items():
        if (not re.fullmatch(r"[\w.-]+/[\w.-]+", repo)
                or not re.fullmatch(r"[0-9a-f]{40}", revision)
                or not re.fullmatch(r"[A-Za-z0-9_-]+", short)):
            parser.error(f"Invalid pinned source: {repo}")
    releases, holds = {}, {}
    args.out.mkdir(parents=True, exist_ok=True)
    for repo, (revision, short) in sources.items():
        try:
            files, license_file, notice = read_release(args.archives / f"{short}.tgz")
        except (OSError, EOFError, ValueError, tarfile.TarError) as error:
            holds[repo] = str(error)
            continue
        releases[repo] = (files, license_file, notice)
    records, sft, results = {}, [], {}
    for path in sorted(args.waveform_shards.glob("*.parquet")):
        for batch in pq.ParquetFile(path).iter_batches(batch_size=12, columns=FIELDS):
            for row in batch.to_pylist():
                repo = row["repo_full_name"]
                if repo not in releases:
                    continue
                revision, short = sources[repo]
                if row["commit_sha"] != revision:
                    continue
                files, license_file, notice = releases[repo]
                result = {"repo": repo, "revision": revision, "tb": row["tb_file"]}
                results[row["sample_id"]] = result
                try:
                    bundle, paths = check_bundle(row, files)
                except ValueError as error:
                    result.update({"compile": "not_run", "simulation": "not_run", "reason": str(error)})
                    continue
                result["files_matched"] = len(bundle)
                result.update(replay(row, bundle, paths))
                if result["compile"] != "passed":
                    continue
                prefix = f"https://github.com/{repo}/blob/{revision}/"
                notice_lines = "\n".join("// " + line for line in notice.splitlines())
                shared = {"license": "MIT", "notice": f"licenses/{short}.txt", "design_origin": "public_rtl_design",
                          "observation_origin": "digital_simulation"}
                for name in json.loads(row["rtl_files_json"]):
                    code = bundle[name]
                    key = fingerprint(code, "verilog")
                    if key not in records:
                        records[key] = {**shared, "id": key, "source_url": prefix + name,
                                        "source_sha256": digest(code.encode()), "text": notice_lines + "\n\n" + code}
                if result["simulation"] == "passed":
                    tb = row["tb_file"]
                    rtl = "\n\n".join(f"// {name}\n{bundle[name]}" for name in paths if name != tb)
                    prompt = f"Write the named self-checking testbench {row['tb_module']} for this RTL.\n```verilog\n{notice_lines}\n\n{rtl}\n```"
                    sft.append({**shared, "id": row["sample_id"], "source_url": prefix + tb,
                                "source_sha256": digest(bundle[tb].encode()), "messages": [
                                    {"role": "user", "content": prompt},
                                    {"role": "assistant", "content": f"```verilog\n{notice_lines}\n\n{bundle[tb]}\n```"},
                                ]})
    duplicates = {"pretrain": 0, "sft": 0}
    if args.exclude_existing:
        rtl, benches = set(), set()
        for package in ("openrtl-round-2", "zubax-waveform", "helioslm-fifo", *args.prior_round):
            directory = ROOT / "data/training" / package
            for line in (directory / "pretrain.jsonl").read_text().splitlines():
                rtl.add(fingerprint(json.loads(line)["text"], "verilog"))
            for line in (directory / "sft.jsonl").read_text().splitlines():
                answer = json.loads(line)["messages"][-1]["content"]
                benches.add(fingerprint(answer.split("\n", 1)[-1].removesuffix("\n```"), "verilog"))
        for path in (ROOT / "data/commercial/normalized").glob("*.jsonl"):
            for line in path.read_text().splitlines():
                row = json.loads(line)
                if row["language"] == "verilog":
                    rtl.add(fingerprint(row["code"], "verilog"))
        for line in (ROOT / "data/evaluation/rtl-opt/evaluation.jsonl").read_text().splitlines():
            rtl.add(fingerprint(json.loads(line)["rtl"], "verilog"))
        for path in (ROOT / "data/evaluation/veriscope").glob("test-L*.jsonl.gz"):
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                for line in stream:
                    benches.add(fingerprint(json.loads(line)["testbench"], "verilog"))
        duplicates["pretrain"] = len(records.keys() & (rtl | benches))
        records = {key: record for key, record in records.items() if key not in rtl | benches}
        distinct = []
        for record in sft:
            answer = record["messages"][-1]["content"].split("\n", 1)[-1].removesuffix("\n```")
            key = fingerprint(answer, "verilog")
            if key in benches or key in rtl:
                duplicates["sft"] += 1
                continue
            benches.add(key)
            distinct.append(record)
        sft = distinct
    outputs = {"pretrain.jsonl": jsonl(records.values()), "sft.jsonl": jsonl(sft)}
    for name, contents in outputs.items():
        (args.out / name).write_bytes(contents.encode())
    for repo, (_, license_file, _) in releases.items():
        _, short = sources[repo]
        destination = args.out / "licenses" / f"{short}.txt"
        destination.parent.mkdir(exist_ok=True)
        destination.write_bytes(releases[repo][0][license_file])
    report = {
        "waveform_index_revision": HUB_REVISION, "source_holds": holds, "results": results,
        "duplicates_excluded": duplicates,
        "row_counts": {"pretrain": len(records), "sft": len(sft)},
        "compile": dict(Counter(row["compile"] for row in results.values())),
        "simulation": dict(Counter(row["simulation"] for row in results.values())),
        "output_sha256": {name: digest(data.encode()) for name, data in outputs.items()},
    }
    (args.out / "verification.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: report[key] for key in ("row_counts", "compile", "simulation", "source_holds")}))


if __name__ == "__main__":
    main()
