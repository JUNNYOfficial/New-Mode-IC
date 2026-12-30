"""Publish only RFSchemBench images with recorded source and rights review."""

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/evaluation/rfschembench/approved-images.json"
SOURCE_REPO = "anonymous-submission042/RFSchemBench"
SOURCE_FILE = "data/permissive/test-00000-of-00001.parquet"
HF_REPO = "AperLumen/RFSchemBench-Permissive-Verified"
MS_REPO = "junnyqi/RFSchemBench-Permissive-Verified"
MS_ENDPOINT = "https://www.modelscope.cn"
APPROVAL_URL = (
    "https://github.com/JUNNYOfficial/New-Mode-IC/blob/main/"
    "data/evaluation/rfschembench/approved-images.json"
)
RELEASE_FILES = ("README.md", "images.zip", "provenance.jsonl", "SHA256SUMS")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_manifest(path=MANIFEST):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    revision = manifest["source_revision"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("The Hugging Face source needs an exact Git revision.")
    if not re.fullmatch(r"[0-9a-f]{64}", manifest["source_parquet_sha256"]):
        raise ValueError("The Hugging Face source needs a Parquet SHA-256.")

    rows = manifest["approved_images"]
    if not isinstance(rows, list):
        raise ValueError("approved_images must be a list.")
    identities = set()
    locations = set()
    for item in rows:
        label = f"Approval for source row {item.get('source_row_index')}"
        if item.get("approved_for_redistribution") is not True:
            raise ValueError(f"{label} lacks explicit redistribution approval.")
        required_text = ("original_source_url", "render_evidence_url", "license_evidence_url",
                         "license", "attribution", "reviewed_by", "reviewed_on")
        for field in required_text:
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} is missing {field}.")
        date.fromisoformat(item["reviewed_on"])
        for field in ("original_source_url", "render_evidence_url", "license_evidence_url"):
            url = urlsplit(item[field])
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError(f"{label}: {field} needs a public HTTPS URL.")
        original_revision = item.get("original_revision", "")
        if not re.fullmatch(r"[0-9a-f]{40}", original_revision):
            raise ValueError(f"{label} lacks the original repository commit.")
        original_url = urlsplit(item["original_source_url"])
        if original_revision not in original_url.path.split("/"):
            raise ValueError(f"{label}: original source URL must contain that exact commit.")
        for field in ("original_sha256", "image_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", item.get(field, "")):
                raise ValueError(f"{label} is missing a valid {field}.")
        row, role, index = (item.get(k) for k in ("source_row_index", "image_field", "image_index"))
        if type(row) is not int or row < 0 or type(index) is not int or index < 0:
            raise ValueError(f"{label} needs zero-based row and image indices.")
        if role not in ("image", "context_images", "options") or (role == "image" and index != 0):
            raise ValueError(f"{label} has an invalid image field or index.")
        location = (row, role, index)
        if item["image_sha256"] in identities or location in locations:
            raise ValueError(f"{label} duplicates an approved image or image location.")
        identities.add(item["image_sha256"])
        locations.add(location)
    return manifest


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def compare_source_links(approvals):
    import requests

    originals = {}
    evidence = set()
    with requests.Session() as web:
        for item in approvals:
            url = item["original_source_url"]
            if url not in originals:
                with web.get(url, timeout=(10, 30), stream=True) as response:
                    response.raise_for_status()
                    if response.status_code != 200 or urlsplit(response.url).scheme != "https":
                        raise ValueError(f"Original file is not publicly readable: {url}")
                    digest = hashlib.sha256()
                    for block in response.iter_content(1024 * 1024):
                        digest.update(block)
                    originals[url] = digest.hexdigest()
            if originals[url] != item["original_sha256"]:
                raise ValueError(f"Original file SHA-256 mismatch: {url}")
            evidence.update((item["render_evidence_url"], item["license_evidence_url"]))
        for url in sorted(evidence):
            with web.get(url, timeout=(10, 30), stream=True) as response:
                response.raise_for_status()
                result = urlsplit(response.url)
                if response.status_code != 200 or result.scheme != "https" or "/login" in result.path:
                    raise ValueError(f"Approval evidence is not publicly readable: {url}")


def build(manifest, output):
    from huggingface_hub import HfApi, hf_hub_download
    import pyarrow.parquet as pq

    approvals = manifest["approved_images"]
    revision = manifest["source_revision"]
    compare_source_links(approvals)
    info = HfApi(token=False).dataset_info(SOURCE_REPO, revision=revision)
    if info.private or info.gated or info.sha != revision:
        raise ValueError("The approved source revision must be publicly readable and pinned.")
    with TemporaryDirectory() as scratch:
        shard = Path(hf_hub_download(SOURCE_REPO, SOURCE_FILE, repo_type="dataset",
                                     revision=revision, token=False, cache_dir=scratch))
        if checksum(shard) != manifest["source_parquet_sha256"]:
            raise ValueError("The pinned Parquet file does not match the reviewed hash.")
        dataset = pq.ParquetFile(shard)
        by_row = {}
        for record in approvals:
            index = record["source_row_index"]
            if index >= dataset.metadata.num_rows:
                raise ValueError(f"Approved row {index} is outside the Parquet file.")
            by_row.setdefault(index, []).append(record)

        output.mkdir(parents=True, exist_ok=True)
        provenance = []
        offset = 0
        with ZipFile(output / "images.zip", "w", compression=ZIP_DEFLATED) as archive:
            for batch in dataset.iter_batches(batch_size=8, columns=["image", "context_images", "options"]):
                for row, records in sorted(by_row.items()):
                    if not offset <= row < offset + batch.num_rows:
                        continue
                    data = batch.slice(row - offset, 1).to_pylist()[0]
                    for record in sorted(records, key=lambda item: (item["image_field"], item["image_index"])):
                        field = record["image_field"]
                        selection = data[field]
                        if field != "image":
                            index = record["image_index"]
                            selection = selection[index]["image"] if selection and index < len(selection) else None
                        image = selection.get("bytes") if selection else None
                        if not image or not image.startswith(PNG_SIGNATURE):
                            raise ValueError(f"Approved image at row {row} is missing or fails the PNG check.")
                        identity = record["image_sha256"]
                        if hashlib.sha256(image).hexdigest() != identity:
                            raise ValueError(f"Approved image SHA-256 mismatch at row {row}.")
                        name = f"images/{identity}.png"
                        archive.writestr(ZipInfo(name), image, compress_type=ZIP_DEFLATED)
                        provenance.append({
                            **{k: v for k, v in record.items() if k != "reviewed_by"},
                            "file": name,
                            "source_dataset_url": f"https://huggingface.co/datasets/{SOURCE_REPO}/tree/{revision}",
                            "source_parquet_url": f"https://huggingface.co/datasets/{SOURCE_REPO}/blob/{revision}/{SOURCE_FILE}",
                            "source_dataset_revision": revision,
                            "source_parquet_sha256": manifest["source_parquet_sha256"],
                        })
                offset += batch.num_rows
                if len(provenance) == len(approvals):
                    break

    if len(provenance) != len(approvals):
        raise ValueError("The release does not contain every approved image.")
    (output / "provenance.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in provenance),
        encoding="utf-8",
    )
    (output / "README.md").write_text(f"""---
license: other
license_name: per-image-licenses
license_link: {APPROVAL_URL}
---

# RFSchemBench permissive: verified evaluation images

This release contains {len(provenance)} individually reviewed images. Each entry in
[provenance.jsonl](provenance.jsonl) records the original repository URL and commit,
original and PNG SHA-256, rendering evidence, redistribution license, and attribution.
The license applies per image. The source row and field indices are zero-based.

[Images](images.zip) · [Source revision](https://huggingface.co/datasets/{SOURCE_REPO}/tree/{revision})
""", encoding="utf-8")
    (output / "SHA256SUMS").write_text(
        "".join(f"{checksum(output / name)}  {name}\n" for name in RELEASE_FILES if name != "SHA256SUMS"),
        encoding="utf-8",
    )


def publish(output):
    from huggingface_hub import HfApi, hf_hub_download
    from modelscope_hub import HubApi

    token = os.environ.get("HF_TOKEN")
    ms_token = os.environ.get("MODELSCOPE_TOKEN")
    if not token or not ms_token:
        raise SystemExit("Publishing requires Hugging Face and ModelScope write tokens.")

    expected = {name: checksum(output / name) for name in RELEASE_FILES}
    hf = HfApi(token=token)
    ms = HubApi(endpoint=MS_ENDPOINT, token=ms_token)
    anonymous = HubApi(endpoint=MS_ENDPOINT, token="")
    hf.create_repo(HF_REPO, repo_type="dataset", private=False, exist_ok=True)
    info = hf.dataset_info(HF_REPO)
    if info.private or info.gated:
        raise ValueError("The existing Hugging Face destination is not publicly readable.")

    if not ms.repo_exists(MS_REPO, "dataset"):
        ms.create_repo(MS_REPO, "dataset", visibility="public", license="other",
                       license_name="Per-image licenses", license_link=APPROVAL_URL)
    if ms.legacy.get_repo_info(MS_REPO, "dataset").get("Visibility") != 5:
        raise ValueError("The existing ModelScope destination is not publicly readable.")

    commit = hf.upload_folder(repo_id=HF_REPO, repo_type="dataset", folder_path=output,
                              allow_patterns=list(RELEASE_FILES), commit_message="Publish reviewed evaluation images")
    with TemporaryDirectory() as scratch:
        mirror = Path(scratch) / "mirror"
        mirror.mkdir()
        for name, digest in expected.items():
            path = Path(hf_hub_download(HF_REPO, name, repo_type="dataset", revision=commit.oid,
                                        token=False, cache_dir=Path(scratch) / "cache"))
            if checksum(path) != digest:
                raise ValueError(f"Hugging Face anonymous download check failed for {name}.")
            shutil.copyfile(path, mirror / name)
        existing = {f.path: f.sha256 for f in anonymous.list_repo_files(MS_REPO, "dataset") if not f.is_dir}
        if any(existing.get(name) != digest for name, digest in expected.items()):
            ms.upload_folder(MS_REPO, "dataset", mirror, disable_tqdm=True, use_cache=False,
                             commit_message=f"Mirror {HF_REPO} at {commit.oid}")
        for name, digest in expected.items():
            downloaded = anonymous.download_file(MS_REPO, "dataset", name,
                                                 local_dir=Path(scratch) / "verified", force=True)
            if checksum(downloaded) != digest:
                raise ValueError(f"ModelScope anonymous download check failed for {name}.")
    print(f"Verified {len(expected)} anonymous downloads on both platforms, Hugging Face revision {commit.oid}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    for name in ("build", "publish"):
        sub.add_parser(name).add_argument("directory", type=Path)
    args = parser.parse_args()
    manifest = read_manifest()
    count = len(manifest["approved_images"])
    if args.command == "check":
        if output := os.environ.get("GITHUB_OUTPUT"):
            with Path(output).open("a", encoding="utf-8") as stream:
                print(f"approved_count={count}", file=stream)
        print(f"Approved RFSchemBench images: {count}.")
    elif not count:
        raise SystemExit("There are no approved images to build or publish.")
    elif args.command == "build":
        build(manifest, args.directory)
    else:
        publish(args.directory)


if __name__ == "__main__":
    main()
