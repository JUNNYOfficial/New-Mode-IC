"""Compile each curated RTL module and run one functional profile per suite."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from src.build import ROOT
from src.upstream import MANIFEST, load_sources

BENCH = Path("validation/spi_slave_mode0.sv")


def run(argv, cwd, timeout=120):
    env = {
        **os.environ,
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", ""))),
        "SIM": "icarus",
        "COCOTB_RANDOM_SEED": "314159",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    try:
        result = subprocess.run(
            argv, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=timeout, check=False,
        )
        return result.returncode, result.stdout
    except subprocess.TimeoutExpired as error:
        output = error.stdout or b""
        return 124, output.decode(errors="replace") + "\nTimed out"


def verify_module(workspace, job):
    source, module, unit = job
    with TemporaryDirectory(dir=workspace) as temporary:
        work = Path(temporary)
        shutil.copytree(ROOT / "data/upstream" / source, work / "source")
        project = work / "source"
        paths = [unit["rtl"], *unit.get("dependencies", [])]
        code, output = run(["iverilog", "-g2012", "-s", module, "-t", "null", *paths], project)
        checks = {"compile": "passed" if code == 0 else "failed"}
        logs = [output]
        if "testbench" in unit and code == 0:
            for wrapper in (project / "rtl").glob("*_wrap.py"):
                wrapper.chmod(0o755)
            test = project / unit["testbench"]
            original = test.read_text(encoding="utf-8")
            adapted = original.replace("cocotb.SIM_NAME", "cocotb.is_simulation").replace(
                "depth = dut.DEPTH.value", "depth = int(dut.DEPTH.value)"
            )
            test.write_text(adapted, encoding="utf-8")
            pytest = [sys.executable, "-m", "pytest", "-q", "--disable-warnings"]
            code, collected = run([*pytest, "--collect-only", unit["testbench"]], project)
            cases = [line for line in collected.splitlines() if line.startswith(unit["testbench"] + "::")]
            logs.append(collected)
            checks.update({
                "method": "upstream_cocotb",
                "test_path": unit["testbench"],
                "cocotb_api_adapter": {
                    "simulation_flag": "cocotb.SIM_NAME" in original,
                    "integer_depth": "depth = dut.DEPTH.value" in original,
                },
                "pytest_profiles_available": len(cases),
            })
            if code == 0 and cases:
                case = cases[len(cases) // 2]
                code, output = run([*pytest, case], project)
                checks["profile"] = case.split("::", 1)[1]
                passed = code == 0 and re.search(r"\b1 passed\b", output)
                checks["simulation"] = "passed" if passed else "failed"
                log_files = sorted(project.rglob("*_results.xml"))
                if log_files:
                    test_cases = list(ET.parse(log_files[0]).iter("testcase"))
                    checks["cocotb_cases"] = len(test_cases)
                    checks["cocotb_skipped"] = sum(case.find("skipped") is not None for case in test_cases)
                    if (len(test_cases) <= checks["cocotb_skipped"] or
                            any(case.find("failure") is not None or case.find("error") is not None
                                for case in test_cases)):
                        checks["simulation"] = "failed"
                else:
                    checks["simulation"] = "failed"
                logs.append(output)
            else:
                checks["simulation"] = "failed"
        elif source == "spi-slave" and code == 0:
            image = work / "spi.vvp"
            code, output = run([
                "iverilog", "-g2012", "-s", "spi_slave_mode0", "-o", str(image),
                *paths, str(ROOT / BENCH),
            ], project)
            logs.append(output)
            if code == 0:
                code, output = run(["vvp", str(image)], project)
                logs.append(output)
            checks.update({
                "method": "local_directed_systemverilog",
                "test_path": str(BENCH),
                "simulation": "passed" if code == 0 and "PASS SPI mode 0" in output else "failed",
            })
        else:
            checks["simulation"] = "not_run"
        if checks["simulation"] != "passed":
            log = "\n".join(logs).replace(str(work), "<tmp>").replace(str(ROOT), "<repo>")
            errors = [line.strip() for line in log.splitlines() if re.search(r"(Error|^E\s)", line)]
            checks["diagnostic"] = "\n".join(errors[-8:])[-1600:] or log[-1600:]
        return f"{source}/{module}", checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data/commercial/verification.json")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not shutil.which("iverilog") or not shutil.which("vvp"):
        parser.error("iverilog and vvp are required on PATH")
    code, banner = run(["iverilog", "-V"], ROOT)
    if code != 0:
        parser.error("iverilog version command failed")
    packages = [line.split("==")[0] for line in (ROOT / "validation/requirements.txt").read_text().splitlines()]
    sources, _ = load_sources()
    jobs = [
        (source, module, unit)
        for source, config in sources.items()
        for module, unit in config["modules"].items()
    ]
    with TemporaryDirectory(prefix="ic-rtl-verification-") as workspace:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = dict(pool.map(lambda job: verify_module(workspace, job), jobs))
    report = {
        "simulator": banner.splitlines()[0],
        "random_seed": 314159,
        "dependencies": {package: version(package) for package in packages},
        "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
        "local_bench_sha256": hashlib.sha256((ROOT / BENCH).read_bytes()).hexdigest(),
        "modules": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for name, checks in results.items():
        print(name, checks["compile"], checks["simulation"], checks.get("cocotb_cases", ""))
    if any(checks["simulation"] != "passed" for checks in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
