"""Cross-check the complete IC inventory against captured Hub evidence."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

from src.build import ROOT


INVENTORY = ROOT / "inventory"
OUTPUT = INVENTORY / "full-verification.csv"
SUMMARY = INVENTORY / "batches/full-verification.json"


def indexed(records, key):
    result = {}
    for row in records:
        value = row[key]
        if not value or value in result:
            raise ValueError(f"Missing or repeated {key}: {value}")
        result[value] = row
    return result


def read_csv(path, key):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return indexed(csv.DictReader(stream), key)


def read_snapshot(path):
    with path.open(encoding="utf-8") as stream:
        return indexed((json.loads(line) for line in stream if line.strip()), "id")


def digest_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""


LICENSE_LANGUAGE = re.compile(
    r"(?im)^\s{0,3}#{1,6}\s+(?:licen[cs]e|licensing|terms of use|许可证|授权)"
    r"|(?i:\b(?:licensed under|released under|distributed under|all rights reserved|"
    r"non[- ]commercial use|research use only|redistribution is)\b|仅限.{0,8}使用|禁止.{0,8}转载)"
)


def webpage_evidence(card, rights, read_docs, page_status, dataset):
    if card:
        lines = card.lstrip("\ufeff\r\n").splitlines()
        if lines and lines[0].strip() == "---":
            end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() in {"---", "..."}), None)
            if end is not None:
                lines = lines[end + 1:]
        cues = sum(bool(LICENSE_LANGUAGE.search(line)) for line in lines)
        if cues:
            body_status = "快照正文有许可或条款线索；需核对适用范围"
        else:
            body_status = "快照正文未检出许可声明"
    else:
        cues = 0
        body_status = "无正文快照，未判断"
    if dataset == "SKLP-EDA-LAB/SemSpec-RTL-107" and page_status == "browser_read":
        body_status = "当前网页正文未见授权声明"
    labels = {
        "browser_read": "浏览器已打开并查看",
        "page_read": "网页可读取",
        "tool_unavailable": "网页抓取失败，实际访问状态未确认",
        "unconfirmed": "本次网页访问未确认",
    }
    return {
        "网页访问结果": labels[page_status],
        "授权正文状态": body_status,
        "正文条款线索数": cues,
        "独立权利文件状态": "已读正文" if read_docs else
        "已列出，正文未取得" if rights["rights_files_total"] else "固定版清单未找到",
    }


def classify(source, evidence, screening, documents, unread):
    decision = source["入库判定"]
    gaps = []
    if decision == "已核验，仅评测":
        return "仅放行已逐项核验的独立评测", "许可与署名随评测包保留；禁止并入训练"
    if decision.startswith("已处理"):
        return "仅放行既有核验子集", "其余记录须补原件映射、逐项授权和验证回执"
    if decision.startswith(("整包排除", "排除或保留")):
        return "排除", source["判定依据或剩余核验"]
    if evidence["access"]:
        gaps.append("访问协议及训练、再发布权限")
    if unread:
        gaps.append("未读取权利文件正文")
    if not documents:
        gaps.append("独立许可或可验证的原始授权")
    else:
        gaps.append("权利文件对具体样本的覆盖范围")
    if decision.startswith("评测隔离"):
        gaps.append("逐题来源授权及隔离分区")
    if source["相关性"] != "IC 相关":
        gaps.append("数据范围和 IC 任务对应关系")
    if screening["disposition"] == "held_real_candidate":
        gaps.append("脱敏范围及会话去重")
    if screening["disposition"] == "held_bundle_rights":
        gaps.append("逐包 LICENSE.source 与 DRC/LVS 证据")
    gaps.append("原件路径、固定来源版本及逐项版权声明")
    return ("待访问条款" if evidence["access"] else "待补原件或授权"), "；".join(gaps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Directory with cards, rights-results and structures JSONL files")
    args = parser.parse_args()
    source_csv = INVENTORY / "hugging-face-ic-datasets.csv"
    screening_csv = INVENTORY / "evaluation-screen.csv"
    sources = read_csv(source_csv, "数据集 ID")
    screening = read_csv(screening_csv, "dataset")
    snapshot = {name: read_snapshot(args.snapshot / f"{name}.jsonl")
                for name in ("cards", "rights-results", "structures")}
    if any(set(table) != set(sources) for table in [screening, *snapshot.values()]):
        raise ValueError("Dataset IDs differ between inventory, screening and captured evidence")

    pages = json.loads((INVENTORY / "batches/page-access.json").read_text(encoding="utf-8"))
    if set(pages) != set(sources):
        raise ValueError("Webpage probe coverage differs from inventory")
    output = []
    totals = Counter()
    for name, source in sources.items():
        rights = snapshot["rights-results"][name]
        card = snapshot["cards"][name].get("card")
        structure = snapshot["structures"][name]
        revision = rights.get("revision") or ""
        if revision != source["固定审阅版本"] or revision != screening[name]["revision"] or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError(f"Pinned revision differs or is invalid: {name}")
        documents = indexed(rights["documents"], "path")
        if not set(documents) <= set(rights["rights_paths"]):
            raise ValueError(f"Rights document absent from captured paths: {name}")
        read_docs = {path: digest_text(value.get("text")) for path, value in documents.items() if value.get("text")}
        unread = max(rights["rights_files_total"] - len(read_docs), 0)
        decision, gaps = classify(source, rights, screening[name], read_docs, unread)
        totals.update({"reviewed": 1, "card_captured": bool(card), "rights_paths_found": bool(rights["rights_files_total"]),
                       "rights_documents_read": len(read_docs), "repositories_with_rights_text": bool(read_docs),
                       "gated": bool(rights["access"])})
        reviewers_note = source["判定依据或剩余核验"]
        output.append({
            "数据集 ID": name, "固定审阅版本": revision, "固定版本链接": f'{source["数据卡"].rstrip("/")}/tree/{revision}',
            "复核结果": decision, "待补证据": gaps, "逐数据集依据": reviewers_note,
            **webpage_evidence(card, rights, read_docs, pages[name], name),
            "评测赛道": screening[name]["track"], "评测准入": screening[name]["disposition"],
            "访问条件": source["访问条件"], "API 许可声明": str(rights.get("declared") or ""),
            "已识别许可原文": source["读取文件识别的许可文本"],
            "商用": source["商用"], "修改": source["修改"], "再发布": source["再发布"],
            "预训练适用性": source["预训练适用性"], "后训练适用性": source["后训练适用性"],
            "数据卡快照 SHA-256": digest_text(card), "列出权利文件数": rights["rights_files_total"],
            "已读权利文件及 SHA-256": json.dumps(read_docs, ensure_ascii=False, sort_keys=True),
            "数据结构状态": structure["status"], "已知分区和规模": source["Viewer 数据配置和分区"],
            "来源性质": source["证据产生方式"],
        })
    report = {
        "scope": "complete inventory against previously captured fixed-revision Hub evidence",
        "totals": dict(totals),
        "decisions": dict(Counter(row["复核结果"] for row in output)),
        "page_access_statuses": dict(Counter(row["网页访问结果"] for row in output)),
        "license_body_statuses": dict(Counter(row["授权正文状态"] for row in output)),
        "structure_statuses": dict(Counter(row["数据结构状态"] for row in output)),
        "inputs_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (source_csv, screening_csv, INVENTORY / "batches/page-access.json", *(args.snapshot / f"{n}.jsonl" for n in snapshot))},
    }
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    SUMMARY.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["totals"], ensure_ascii=False))


if __name__ == "__main__":
    main()
