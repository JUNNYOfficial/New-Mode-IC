"""Restore large FlowTraj and UCI SECOM exports from their pinned public sources."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from huggingface_hub import HfApi, hf_hub_download

from src.build import ROOT
from src.prepare_flowtraj import REPO, REVISION

SECOM = "https://archive.ics.uci.edu/static/public/179/secom.zip"


def verify_exports(output, expected):
    for path, digest in expected.items():
        with (output / path).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != digest:
            raise ValueError(f"Restored output hash differs: {output / path}")


def download_flow(source):
    api = HfApi()
    info = api.dataset_info(REPO, revision=REVISION, files_metadata=True, timeout=30)
    files = [
        {"path": sibling.rfilename, "size": sibling.size,
         "sha256": getattr(sibling.lfs, "sha256", None)}
        for sibling in info.siblings
    ]
    inventory = {"repo": REPO, "revision": info.sha, "files": files}
    for entry in files:
        path = entry["path"]
        if (path in {"README.md", "NOTICE.md", "data/manifests/designs.parquet"}
                or path.startswith(("data/synth_transitions/train-", "data/pnr_transitions/train-"))
                and path.endswith(".parquet")):
            hf_hub_download(REPO, path, repo_type="dataset", revision=REVISION, local_dir=source)
    (source / "inventory.json").write_text(json.dumps(inventory), encoding="utf-8")


def restore_flow(source):
    for second_pass in (False, True):
        output = ROOT / "data/training/flowtraj"
        if second_pass:
            output /= "second-pass"
        expected = json.loads((output / "stats.json").read_text())["output_sha256"]
        args = [sys.executable, "-m", "src.prepare_flowtraj", str(source), "--out", str(output)]
        if second_pass:
            args.append("--second-pass")
        subprocess.run(args, cwd=ROOT, check=True)
        verify_exports(output, expected)


def restore_secom(archive):
    output = ROOT / "data/real-deidentified/secom"
    expected = json.loads((output / "stats.json").read_text())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected["source_archive_sha256"]:
        raise ValueError("SECOM archive hash differs from public release in the catalog")
    subprocess.run([sys.executable, "-m", "src.prepare_secom", str(archive)], cwd=ROOT, check=True)
    verify_exports(output, expected["sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flow-source", type=Path, help="Use an already downloaded FlowTraj checkout")
    parser.add_argument("--secom-archive", type=Path, help="Use an already downloaded original SECOM ZIP")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="new-mode-ic-restore-") as directory:
        temp = Path(directory)
        source = args.flow_source or temp / "flowtraj"
        if not args.flow_source:
            download_flow(source)
        archive = args.secom_archive or temp / "secom.zip"
        if not args.secom_archive:
            with urlopen(SECOM, timeout=30) as response:
                archive.write_bytes(response.read())
        restore_flow(source)
        restore_secom(archive)
    print("All 13 generated shards match the committed checksums.")


if __name__ == "__main__":
    main()
