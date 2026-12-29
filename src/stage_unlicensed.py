"""Record and stage fixed-revision Hub files outside tracked training data."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import urlopen

from src.build import ROOT


INVENTORY = ROOT / "inventory"
STAGE = ROOT / ".local-dataset-review"
MANIFEST = INVENTORY / "download-provenance.csv"
COLUMNS = (
    "数据集 ID", "固定版本", "文件", "下载地址", "下载时间 UTC", "下载状态",
    "授权观察时间 UTC", "当时数据卡授权", "当时 Hub 许可标签", "当时独立权利文件",
    "时间依据", "字节数", "SHA-256",
)


def utc(timestamp=None):
    value = datetime.now(timezone.utc) if timestamp is None else datetime.fromtimestamp(timestamp, timezone.utc)
    return value.isoformat(timespec="seconds")


def save(source, target, expected=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            digest = hashlib.sha256()
            size = 0
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
                stream.write(chunk)
                size += len(chunk)
            checksum = digest.hexdigest()
            if not size or (expected and (size, checksum) != expected):
                raise ValueError(f"Invalid file size or digest: {target.name}")
            stream.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return size, checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset")
    parser.add_argument("files", nargs="*")
    parser.add_argument("--hub-cache", type=Path, help="Import verified payloads and timestamps from an existing Hub download directory")
    args = parser.parse_args()

    with (INVENTORY / "full-verification.csv").open(encoding="utf-8-sig", newline="") as stream:
        catalog = {row["数据集 ID"]: row for row in csv.DictReader(stream)}
    row = catalog[args.dataset]
    revision = row["固定审阅版本"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.dataset) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        parser.error("Expected a repository ID and pinned Hub commit")
    if any(part in {".", ".."} for part in args.dataset.split("/")):
        parser.error("Invalid repository ID")

    previous = {}
    if MANIFEST.is_file():
        with MANIFEST.open(encoding="utf-8-sig", newline="") as stream:
            previous = {(r["数据集 ID"], r["固定版本"], r["文件"]): r for r in csv.DictReader(stream)}

    inventory = {}
    if args.hub_cache:
        metadata = json.loads((args.hub_cache / "inventory.json").read_text(encoding="utf-8"))
        if (metadata["repo"], metadata["revision"]) != (args.dataset, revision):
            raise ValueError("Cache dataset or revision differs from the catalog")
        inventory = {entry["path"]: entry for entry in metadata["files"]}
    filenames = args.files or [name for name, item in inventory.items()
                               if item.get("sha256") and (args.hub_cache / name).is_file()]
    if not filenames:
        parser.error("Provide at least one file or a populated Hub cache")

    for name in filenames:
        if not name or any(part in {"", ".", ".."} for part in name.split("/")):
            parser.error(f"Invalid repository filename: {name}")
        url = f"https://huggingface.co/datasets/{args.dataset}/resolve/{revision}/{quote(name, safe='/')}"
        target = STAGE / args.dataset / revision / name
        key = (args.dataset, revision, name)
        if key in previous and previous[key]["下载状态"] == "已下载" and target.is_file():
            continue
        stamp, size, digest, basis = "", "", "", ""
        try:
            if args.hub_cache:
                receipt = args.hub_cache / ".cache/huggingface/download" / f"{name}.metadata"
                recorded_revision, etag, timestamp = receipt.read_text(encoding="utf-8").splitlines()[:3]
                item = inventory[name]
                if recorded_revision != revision or etag != item["sha256"]:
                    raise ValueError("Download receipt and inventory disagree")
                with (args.hub_cache / name).open("rb") as source:
                    size, digest = save(source, target, (item["size"], item["sha256"]))
                stamp, basis = utc(float(timestamp)), "Hugging Face 本地下载回执"
                body = "下载当时未独立留档；固定版复核：" + row["授权正文状态"]
            else:
                with urlopen(url, timeout=15) as source:
                    if source.headers.get_content_type() == "text/html":
                        raise ValueError("Unexpected HTML response")
                    size, digest = save(source, target)
                stamp, basis = utc(), "下载完成时间"
                body = "下载时引用固定版取证：" + row["授权正文状态"]
            status = "已下载"
        except (OSError, ValueError) as error:
            status = f"下载未完成（{type(error).__name__}）"
            body = "固定版复核：" + row["授权正文状态"]
        previous[key] = dict(zip(COLUMNS, (
            args.dataset, revision, name, url, stamp, status, utc(), body,
            row["API 许可声明"], row["独立权利文件状态"], basis, size, digest,
        )))
        print(f"{args.dataset}/{name} {status}")

    with MANIFEST.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(previous.values())


if __name__ == "__main__":
    main()
