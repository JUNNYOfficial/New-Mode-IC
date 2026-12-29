"""Rescreen the published IC snapshot under its track-specific evaluation standard."""

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import json

from src.build import ROOT
from src.upstream import fingerprint

RULES = ROOT / "configs/evaluation-standard.json"
EVALUATION = ROOT / "data/evaluation"
ASSESSMENT = EVALUATION / "assessment"
INVENTORY = ROOT / "inventory/hugging-face-ic-datasets.csv"
SCREENED_INVENTORY = ROOT / "inventory/evaluation-screen.csv"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def verify_files(directory, digests, allow_missing=False):
    missing = []
    for name, digest in sorted(digests.items()):
        path = directory / name
        if allow_missing and not path.is_file():
            missing.append(name)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected input hash: {path}")
    return missing


def measurement_reference(test):
    outcomes = Counter(row["outcome"] for row in test)
    failures, passes = outcomes["fail"], outcomes["pass"]
    if set(outcomes) != {"pass", "fail"}:
        raise ValueError("SECOM test must have both classes")
    return {
        "test_rows": len(test), "failure_rows": failures,
        "validation_threshold_selection": "validation only",
        "always_pass_accuracy": passes / len(test),
        "always_pass_failure_recall": 0.0,
        "always_pass_balanced_accuracy": 0.5,
        "test_failure_prevalence": failures / len(test),
        "batch_ids_available": False,
    }


def screen():
    rules = read_json(RULES)
    records = []
    groups = []

    def add(source, record_id, track, split, evidence, disposition, **extra):
        if track not in rules["tracks"]:
            raise ValueError(f"Unknown track: {track}")
        records.append({"source": source, "id": record_id, "track": track, "split": split,
                        "evidence": evidence, "disposition": disposition, **extra})

    def aggregate(source, track, disposition, evidence, **extra):
        if track not in rules["tracks"]:
            raise ValueError(f"Unknown track: {track}")
        groups.append({"source": source, "track": track, "disposition": disposition,
                       "evidence": evidence, **extra})

    smoke = read_json(EVALUATION / "verification.json")["checks"]
    veriscope = read_json(EVALUATION / "veriscope/full-audit.json")
    verify_files(EVALUATION / "veriscope", veriscope["shard_sha256"])
    benches = {}
    veri_ids = set()
    for name in sorted(veriscope["shard_sha256"]):
        for row in rows(EVALUATION / "veriscope" / name):
            rid = row["problem_id"]
            if rid in veri_ids:
                raise ValueError("VeriScope ID is repeated across tiers")
            veri_ids.add(rid)
            benches.setdefault(fingerprint(row["testbench"], "verilog"), []).append(rid)
            compiled = veriscope["compile"][rid]["status"] == "passed"
            local = smoke.get(rid, {}).get("simulation") == "passed"
            evidence = "functional_self_check" if local else "harness_compile_without_dut" if compiled else "structural_or_source"
            disposition = (
                "eligible_model_evaluation"
                if compiled else "blocked_harness_dependency"
            )
            add("VeriScope", rid, "rtl_function", "test", evidence, disposition,
                tier=row["evaluated_level"],
                model_scored=False, reference_smoke_passed=local)
    if veri_ids != set(veriscope["compile"]):
        raise ValueError("VeriScope coverage and input IDs differ")

    ppa = rows(EVALUATION / "rtl-opt/evaluation.jsonl")
    rights = {row["rtl_id"] for row in rows(EVALUATION / "rtl-opt/record-rights.jsonl")}
    if rights != {row["id"] for row in ppa} or len(rights) != len(ppa):
        raise ValueError("RTL-OPT license coverage differs")
    held_rtl = set()
    for row in ppa:
        held_rtl.add(fingerprint(row["rtl"], "verilog"))
        compiled = smoke[row["id"]]["compile"] == "passed"
        add("RTL PPA Reviewed", row["id"], "rtl_ppa", "evaluation",
            "compile" if compiled else "structural_or_source", "syntax_smoke_only",
            equivalence_verified=False, matched_ppa_measurements=False)

    commercial = ROOT / "data/commercial"
    verify_files(commercial, read_json(commercial / "stats.json")["sha256"])
    direct_rtl_overlap = []
    direct_bench_overlap = []
    for split in ("train", "validation", "test"):
        for row in rows(commercial / f"normalized/{split}.jsonl"):
            if row["language"] == "verilog":
                tag = fingerprint(row["code"], "verilog")
                if split == "train" and tag in held_rtl:
                    direct_rtl_overlap.append({"source": "commercial-v0.2", "id": row["id"]})
                if split == "train" and tag in benches:
                    direct_bench_overlap.append({"source": "commercial-v0.2", "id": row["id"],
                                                 "benchmark_ids": benches[tag]})
            verification = row["verification"]
            evidence = "structural_or_source"
            if verification.get("compile") == "passed":
                evidence = "compile"
            if verification.get("simulation") == "passed":
                evidence = "functional_self_check"
            add("Commercial RTL v0.2", row["id"], "rtl_function", split, evidence,
                "training_only" if split == "train" else "small_internal_smoke",
                family=row["project"], verification_method=verification.get("method"))

    seed = ROOT / "data/processed"
    seed_report = read_json(seed / "stats.json")
    verify_files(seed, seed_report["sha256"])
    for split in ("train", "validation", "test"):
        for row in rows(seed / f"normalized/{split}.jsonl"):
            add("Original Chinese QA", row["id"], "technical_qa", split,
                "structural_only", "internal_only_license_and_expert_review_pending", topic=row["topic"])

    training = ROOT / "data/training"
    for package, source in (
        ("zubax-waveform", "OpenRTL Zubax"), ("openrtl-round-2", "OpenRTL round 2"),
        ("openrtl-round-3", "OpenRTL round 3"),
        ("openrtl-round-4", "OpenRTL round 4"),
        ("openrtl-round-5", "OpenRTL round 5"),
        ("helioslm-fifo", "HeliosLM FIFO"),
    ):
        directory = training / package
        receipt = read_json(directory / "verification.json")
        verify_files(directory, receipt["output_sha256"])
        for row in rows(directory / "pretrain.jsonl"):
            tag = fingerprint(row["text"], "verilog")
            if tag in held_rtl:
                direct_rtl_overlap.append({"source": source, "id": row["id"]})
            if tag in benches:
                direct_bench_overlap.append({"source": source, "id": row["id"],
                                             "benchmark_ids": benches[tag]})
            add(source, row["id"], "rtl_function", "train", "source_review",
                "training_only", view="pretrain")
        for row in rows(directory / "sft.jsonl"):
            answer = row["messages"][-1]["content"]
            if answer.startswith("```") and answer.rstrip().endswith("```"):
                tag = fingerprint(answer.split("\n", 1)[1].rsplit("```", 1)[0], "verilog")
                if tag in benches:
                    direct_bench_overlap.append({"source": source, "id": row["id"],
                                                 "benchmark_ids": benches[tag]})
            add(source, row["id"], "rtl_function", "train", "functional_self_check",
                "training_only", view="sft")

    analog = training / "analoggym-sky130"
    analog_report = read_json(analog / "verification.json")
    verify_files(analog, analog_report["output_sha256"])
    for row in rows(analog / "pretrain.jsonl.gz"):
        example = json.loads(row["text"])
        metrics = example["upstream_simulated_metrics"]
        available = sorted(metrics)
        full_ac = {"ugf_Hz", "phase_at_ugf_deg"} <= metrics.keys()
        conditions = example["simulation_conditions"]
        add("AnalogGym SKY130", row["id"], "spice", "train",
            "source_connectivity_match_and_upstream_simulation", "training_only",
            metric_band="includes_ugf_and_phase" if full_ac else "ugf_or_phase_unavailable",
            available_targets=available, family=row["upstream_source_url"],
            testbench=conditions.get("testbench"))
    if len({row["id"] for row in records if row["source"] == "AnalogGym SKY130"}) != analog_report["counts"]["exported"]:
        raise ValueError("AnalogGym published record count differs")

    flow_first, flow_latest = training / "flowtraj", training / "flowtraj/second-pass"
    flow_report, latest = read_json(flow_first / "stats.json"), read_json(flow_latest / "stats.json")
    first_missing = verify_files(flow_first, flow_report["output_sha256"], allow_missing=True)
    latest_missing = verify_files(flow_latest, latest["output_sha256"], allow_missing=True)
    if not first_missing and not latest_missing:
        first_ids = {
            row["id"] for name in flow_report["output_sha256"] if name.startswith("pretrain/")
            for row in rows(flow_first / name)
        }
        latest_ids = {
            row["id"] for name in latest["output_sha256"] if name.startswith("pretrain/")
            for row in rows(flow_latest / name)
        }
        if len(first_ids) != flow_report["pretrain_rows"] or len(latest_ids) != latest["pretrain_rows"] or not latest_ids <= first_ids:
            raise ValueError("FlowTraj second pass is not an exact ID subset")
        overlap = len(latest_ids & first_ids)
    else:
        overlap = None
    aggregate("FlowTraj second pass", "eda_transitions", "training_only_current_version", "upstream_tool_result",
              pretrain_rows=latest["pretrain_rows"], sft_rows=latest["sft_rows"], local_shards_missing=latest_missing,
              stages=["synth_transitions", "pnr_transitions"], independent_local_eval=False)
    aggregate("FlowTraj first pass", "eda_transitions", "archive_excluded_from_default_training", "upstream_tool_result",
              exact_id_overlap_with_current=overlap, pretrain_rows=flow_report["pretrain_rows"],
              local_shards_missing=first_missing)

    layout = read_json(ROOT / "inventory/batches/second-pass.json")["sky130_layout"]
    aggregate("SKY130A layout PEX", "layout", "hold_index_only", "index_only",
              candidates=layout["unique_evaluation_candidates"], needs=["bundle license", "matched physical checks"])

    secom = ROOT / "data/real-deidentified/secom"
    stats = read_json(secom / "stats.json")
    absent = verify_files(secom, stats["sha256"], allow_missing=True)
    ids = set()
    secom_test = None
    for split, expected in stats["splits"].items():
        name = f"normalized/{split}.jsonl.gz"
        if name in absent:
            aggregate("UCI SECOM", "manufacturing", "published_metadata_only_locally", "pinned_production_measurements",
                      split=split, rows=expected["rows"])
            continue
        chunk = rows(secom / name)
        if (len(chunk) != expected["rows"]
                or Counter(row["outcome"] for row in chunk) != expected["outcomes"]):
            raise ValueError("SECOM split labels or counts differ")
        for row in chunk:
            if (row["id"] in ids or row["split"] != split or len(row["sensors"]) != stats["sensor_dimensions"]
                    or "timestamp" in row or row["observation_origin"] != "semiconductor_production_measurement"):
                raise ValueError(f"SECOM partition or schema differs: {row['id']}")
            ids.add(row["id"])
            add("UCI SECOM", row["id"], "manufacturing", split, "pinned_production_measurements",
                "training_only" if split == "train" else "threshold_selection_only" if split == "validation" else "eligible_measurement_evaluation",
                label=row["outcome"], protocol="chronological_without_verified_batch_ids")
        if split == "test":
            secom_test = chunk

    if direct_rtl_overlap or direct_bench_overlap:
        raise ValueError(f"Exact training/evaluation collisions: {direct_rtl_overlap + direct_bench_overlap}")
    if len({(r["source"], r["id"], r.get("view", "")) for r in records}) != len(records):
        raise ValueError("Repeated record identity in evaluation screening")
    report = {
        "standard_version": rules["version"], "record_count": len(records),
        "veriscope_by_tier": {
            str(tier): dict(Counter(r["disposition"] for r in records if r["source"] == "VeriScope" and r["tier"] == tier))
            for tier in sorted({r["tier"] for r in records if r["source"] == "VeriScope"})
        },
        "by_source": {source: dict(Counter(r["disposition"] for r in records if r["source"] == source))
                      for source in sorted({r["source"] for r in records})},
        "baseline_secom": measurement_reference(secom_test) if secom_test else None,
        "groups": groups,
        "collision_audit": {
            "direct_rtlopt_overlap": direct_rtl_overlap, "direct_veriscope_testbench_overlap": direct_bench_overlap,
            "veriscope_additional_rows_sharing_bench": sum(len(x) - 1 for x in benches.values()),
            "method": "exact comment/whitespace-insensitive Verilog token fingerprints; not a semantic equivalence proof",
        },
        "analog_metric_availability": dict(Counter(r["metric_band"] for r in records if r["source"] == "AnalogGym SKY130")),
    }
    return report, records


def rescreen_inventory():
    field_map = {
        "RTL/HDL/SoC": "rtl_function", "RTL 验证/调试": "rtl_function",
        "模拟/混合信号": "spice", "综合/网表/PPA/物理设计": "eda_transitions",
        "光子 IC": "spice_or_manufacturing_pending", "IC 文档/制造/其他": "manufacturing_or_technical_qa_pending",
    }
    known = {
        "Multilingual-Multimodal-NLP/VeriScope": ("rtl_function", "eligible_benchmark_harness", "566 structurally runnable; two blocked"),
        "a015kh/rtl-ppa-verilog-reviewed-v6.3.0": ("rtl_ppa", "syntax_smoke_only", "No matched PPA or equivalence result"),
        "FlowStateResearch/flowtraj-fpga": ("eda_transitions", "training_only_verified_subset", "Default second pass; no local independent score"),
        "gcSniper2/analog-circuits-sky130": ("spice", "training_only_connectivity_matched_subset", "Only 260 verified connectivity matches; per-metric masks"),
        "beibeifeng/openrtl-waveform-graph": ("rtl_function", "training_only_verified_subsets", "Rest of the release needs source match"),
        "chienhsinlin/helioslm-hdl-demo": ("rtl_function", "training_only_verified_subset", "FIFO only"),
        "clementchamalet/sky130a-layout-verification-pex": ("layout", "held_index_only", "Verify bundle license and physical-check profile"),
        "rmems/spikenaut-fpga-sessions": ("manufacturing", "held_real_candidate", "De-identification and component rights unverified"),
        "lizhangmai/ICLayout-Bench": ("layout", "excluded_for_project_rights", "Mixed noncommercial components; audit licenses per task"),
    }
    reviews = read_json(ROOT / "inventory/batches/pending-review.json")["reviews"]
    review_by_dataset = {review["dataset"]: review for review in reviews}
    screened = []
    with INVENTORY.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            name = row["数据集 ID"]
            track = field_map.get(row["领域"], "unassigned")
            outcome = row["入库判定"]
            if name in known:
                track, disposition, reason = known[name]
            elif outcome.startswith(("整包排除", "排除或保留")):
                disposition, reason = "excluded", outcome
            elif row["访问条件"].startswith(("需登录", "私有")):
                disposition, reason = "held_access_terms", "Access or redistribution terms require confirmation"
            elif outcome.startswith("评测隔离"):
                disposition, reason = "held_evaluation_rights", "Preserve upstream evaluation split; per-record rights needed"
            else:
                disposition, reason = "held_inventory_candidate", outcome
            review = review_by_dataset.get(name)
            if review:
                revision = review["checked_revision"]
                if revision is None or revision == row["固定审阅版本"]:
                    disposition, reason = review["status"], review["evidence"]
            screened.append({
                "dataset": name, "track": track, "disposition": disposition,
                "source_type": row["证据产生方式"], "revision": row["固定审阅版本"],
                "license_tag": row["Hub 许可标签"], "license_status": row["许可证状态"],
                "commercial_use": row["商用"], "modification": row["修改"], "redistribution": row["再发布"],
                "pretraining": row["预训练适用性"], "posttraining": row["后训练适用性"],
                "original_disposition": outcome, "reason": reason, "source_url": row["数据卡"],
            })
    if len({r["dataset"] for r in screened}) != len(screened):
        raise ValueError("Duplicate inventory dataset")
    return screened


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if a published screening output differs")
    args = parser.parse_args()
    report, records = screen()
    inventory = rescreen_inventory()
    report["inventory"] = {"datasets": len(inventory),
                           "dispositions": dict(Counter(row["disposition"] for row in inventory))}
    csv_stream = io.StringIO(newline="")
    writer = csv.DictWriter(csv_stream, fieldnames=list(inventory[0]))
    writer.writeheader()
    writer.writerows(inventory)
    outputs = {
        ASSESSMENT / "screen.json": (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(),
        ASSESSMENT / "records.jsonl": "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                                              for row in records).encode(),
        SCREENED_INVENTORY: csv_stream.getvalue().encode("utf-8-sig"),
    }
    for path, content in outputs.items():
        if args.check:
            if not path.is_file() or path.read_bytes() != content:
                raise SystemExit(f"Screening differs: {path.relative_to(ROOT)}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    print(f"{'Checked' if args.check else 'Screened'} {len(records)} records and {len(inventory)} dataset entries.")


if __name__ == "__main__":
    main()
