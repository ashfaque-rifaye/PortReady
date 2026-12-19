"""Merge expert relabels (structured fields) into generated completions (free-text fields).

Usage: python -I tools/merge_relabels.py <parsed.json> <relabel_dir> <prefix> <out.jsonl> [--max-jump N]
- parsed.json: [{"id", "prompt", "completion": {...}}] from the Adaption export
- relabel_dir/<prefix>_NN_out.jsonl: {"id", "urgency", "psc_code", "responsible", "root_cause_category", "notify", ...}
Structured fields come from the relabel; psc_code_title and category are set from the official list.
Rows whose urgency moved more than --max-jump levels (default 1) are dropped, because their free-text
urgency_reason / fix plan was written for a different severity.
"""
import glob
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portready_schema import KEYS, URGENCY, load_codes, schema_errors  # noqa: E402

CATEGORY_NAMES = {
    "01": "Certificates & Documentation", "02": "Structural condition", "03": "Water/Weathertight condition",
    "04": "Emergency systems", "05": "Radio communication", "06": "Cargo operations",
    "07": "Fire safety", "08": "Alarms", "09": "Working and living conditions (ILO 147)",
    "10": "Safety of navigation", "11": "Life saving appliances", "12": "Dangerous goods",
    "13": "Propulsion and auxiliary machinery", "14": "Pollution prevention", "15": "ISM",
    "16": "ISPS", "18": "MLC, 2006", "99": "Other",
}


def main():
    parsed_path, relabel_dir, prefix, out_path = sys.argv[1:5]
    max_jump = int(sys.argv[sys.argv.index("--max-jump") + 1]) if "--max-jump" in sys.argv else 1
    codes = load_codes()
    parsed = {r["id"]: r for r in json.load(open(parsed_path, encoding="utf-8"))}
    labels = {}
    for f in sorted(glob.glob(str(Path(relabel_dir) / f"{prefix}_*_out.jsonl"))):
        for line in open(f, encoding="utf-8"):
            if line.strip():
                o = json.loads(line)
                labels[o["id"]] = o
    stats, jumps, kept = Counter(), Counter(), []
    for rid, row in parsed.items():
        p = row["prompt"].strip()
        if not (p.startswith("Ship:") and "| Finding:" in p and "| Next port:" in p):
            stats["off_format_prompt"] += 1  # e.g. an unrelated, non-maritime task found in the export
            continue
        lab = labels.get(rid)
        if not lab:
            stats["no_label"] += 1
            continue
        c = dict(row["completion"])
        old = c.get("urgency")
        jump = abs(URGENCY.index(old) - URGENCY.index(lab["urgency"])) if old in URGENCY else 9
        jumps[jump] += 1
        if jump > max_jump:
            stats["urgency_jump_dropped"] += 1
            continue
        code = str(lab["psc_code"]).strip()
        c.update({
            "urgency": lab["urgency"],
            "psc_code": code,
            "psc_code_title": codes.get(code, ""),
            "category": f"{code[:2]} {CATEGORY_NAMES.get(code[:2], '')}".strip(),
            "responsible": lab["responsible"],
            "root_cause_category": lab["root_cause_category"],
            "notify": lab["notify"],
        })
        c = {k: c.get(k) for k in KEYS}  # fixed key order, drop extras
        errs = schema_errors(c, codes)
        if errs:
            for e in errs:
                stats["schema:" + e] += 1
            continue
        kept.append({"id": rid, "finding": row["prompt"], "completion": c})
    with open(out_path, "w", encoding="utf-8") as f:
        for k in kept:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"parsed {len(parsed)}  labelled {len(labels)}  kept {len(kept)}")
    print("urgency jump sizes (draft -> relabel):", dict(sorted(jumps.items())))
    print("dropped:", dict(stats))
    print("urgency:", dict(Counter(k["completion"]["urgency"] for k in kept)))
    print("category:", dict(sorted(Counter(k["completion"]["psc_code"][:2] for k in kept).items())))


if __name__ == "__main__":
    main()
