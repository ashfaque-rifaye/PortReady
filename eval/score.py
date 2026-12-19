"""Score PortReady predictions against the held-out test set.

Usage: python -I eval/score.py [--conservative] eval/testset_v1.jsonl preds_base.jsonl [preds_adapted.jsonl ...]
--conservative scores every file after repair_code + conservative_urgency (the optional safety policy).
Each predictions file: one JSON per line {"id": "T001", "output": "<raw model text>"}.
Prints a comparison table (and writes it as markdown next to the first predictions file).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from portready_schema import URGENCY, conservative_urgency, extract_json, load_codes, repair_code, schema_errors  # noqa: E402

SEVERITY = {u: i for i, u in enumerate(URGENCY)}  # 0 = most severe


def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def score(test, preds, codes, conservative=False):
    by_id = {p["id"]: p["output"] for p in preds}
    n = len(test)
    m = dict(json_valid=0, schema_valid=0, urgency=0, urgency_within1=0, stop_tp=0, stop_fp=0, stop_fn=0,
             under_triage=0, code_exact=0, code_acceptable=0, code_exact_fix=0, code_acceptable_fix=0, category=0, invalid_code=0,
             responsible=0, root_cause=0)
    for t in test:
        obj = extract_json(by_id.get(t["id"], ""))
        if conservative and isinstance(obj, dict):
            obj = conservative_urgency(repair_code(obj, codes))
        if not isinstance(obj, dict):
            m["invalid_code"] += 1
            if t["gold_urgency"] == "STOP_DETAINABLE":
                m["stop_fn"] += 1
            continue
        m["json_valid"] += 1
        if not schema_errors(obj, codes):
            m["schema_valid"] += 1
        u, g = obj.get("urgency"), t["gold_urgency"]
        if u == g:
            m["urgency"] += 1
        if u in SEVERITY and abs(SEVERITY[u] - SEVERITY[g]) <= 1:
            m["urgency_within1"] += 1
        if u in SEVERITY and SEVERITY[u] > SEVERITY[g]:
            m["under_triage"] += 1  # rated less severe than gold: the dangerous error
        is_stop, gold_stop = u == "STOP_DETAINABLE", g == "STOP_DETAINABLE"
        m["stop_tp"] += is_stop and gold_stop
        m["stop_fp"] += is_stop and not gold_stop
        m["stop_fn"] += gold_stop and not is_stop
        code = str(obj.get("psc_code", "")).strip()
        if code not in codes:
            m["invalid_code"] += 1
        m["code_exact"] += code == t["gold_code"]
        m["code_acceptable"] += code in t["acceptable_codes"]
        m["category"] += code[:2] == t["gold_category"]
        fixed = str(repair_code(obj, codes).get("psc_code", "")).strip()
        m["code_exact_fix"] += fixed == t["gold_code"]
        m["code_acceptable_fix"] += fixed in t["acceptable_codes"]
        m["responsible"] += obj.get("responsible") in t["acceptable_responsible"]
        m["root_cause"] += obj.get("root_cause_category") in t["acceptable_root_causes"]
    p = m["stop_tp"] / max(1, m["stop_tp"] + m["stop_fp"])
    r = m["stop_tp"] / max(1, m["stop_tp"] + m["stop_fn"])
    pct = lambda k: 100 * m[k] / n  # noqa: E731
    return {
        "Valid JSON %": pct("json_valid"),
        "Full schema valid %": pct("schema_valid"),
        "Urgency exact %": pct("urgency"),
        "Urgency within one level %": pct("urgency_within1"),
        "Detainable (STOP) F1 %": 100 * (2 * p * r / max(1e-9, p + r)),
        "Under-triage % (lower is better)": pct("under_triage"),
        "PSC code exact %": pct("code_exact"),
        "PSC code acceptable %": pct("code_acceptable"),
        "PSC code exact %, with title-to-code lookup": pct("code_exact_fix"),
        "PSC code acceptable %, with title-to-code lookup": pct("code_acceptable_fix"),
        "Category %": pct("category"),
        "Invalid/invented code % (lower is better)": pct("invalid_code"),
        "Responsible rank %": pct("responsible"),
        "Root-cause category %": pct("root_cause"),
    }


def main():
    args = sys.argv[1:]
    conservative = "--conservative" in args
    args = [a for a in args if a != "--conservative"]
    test = load_jsonl(args[0])
    codes = load_codes()
    names, results = [], []
    for pf in args[1:]:
        names.append(Path(pf).stem)
        results.append(score(test, load_jsonl(pf), codes, conservative))
    lines = ["| Metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for metric in results[0]:
        lines.append(f"| {metric} | " + " | ".join(f"{r[metric]:.1f}" for r in results) + " |")
    table = f"n = {len(test)} held-out findings\n\n" + "\n".join(lines)
    print(table)
    if conservative:
        table = "Conservative policy (repair_code + conservative_urgency)\n\n" + table
    Path(args[1]).with_name("results_conservative.md" if conservative else "results.md").write_text(table + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
