"""Assemble the final PortReady training file from merged parts.

Usage: python -I tools/build_train.py <out.jsonl> --parts merged_v1.jsonl merged_v2.jsonl
       [--reasons data/relabel/reasons_out.jsonl] [--cap 90] [--testset eval/testset_v1.jsonl]
- applies rewritten urgency_reason / inspector_wording where provided
- caps rows per psc_code (keeps variety; v2 rows are preferred because they cover rarer cases)
- drops near-duplicates of held-out test findings
- writes {"prompt": build_prompt(finding), "completion": json-string, "finding": ..., "id": ...}
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portready_schema import build_prompt, load_codes, norm, schema_errors  # noqa: E402


CONTRADICTION = re.compile(
    r"clear grounds? for detention|(is|are|constitutes?) a detainable|a detainable (deficiency|marpol)|"
    r"liable for detention|detainable (marpol )?violation", re.I)


def arg_list(flag):
    if flag not in sys.argv:
        return []
    i = sys.argv.index(flag) + 1
    out = []
    while i < len(sys.argv) and not sys.argv[i].startswith("--"):
        out.append(sys.argv[i])
        i += 1
    return out


def main():
    out_path = sys.argv[1]
    parts = arg_list("--parts")
    reasons = {}
    for p in arg_list("--reasons"):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                o = json.loads(line)
                reasons[o["id"]] = o
    cap = int(arg_list("--cap")[0]) if arg_list("--cap") else 10**9
    test = set()
    for p in arg_list("--testset"):
        test |= {norm(json.loads(l)["prompt"].split("| Finding:")[-1]) for l in open(p, encoding="utf-8") if l.strip()}
    codes = load_codes()
    rows = []
    for pi, p in enumerate(parts):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                r["_pref"] = len(parts) - pi  # later parts first when capping
                rows.append(r)
    random.seed(13)
    random.shuffle(rows)
    rows.sort(key=lambda r: -r["_pref"])
    per_code, seen, kept, stats = defaultdict(int), set(), [], Counter()
    for r in rows:
        c = r["completion"]
        if r["id"] in reasons:
            c["urgency_reason"] = reasons[r["id"]]["urgency_reason"]
            c["inspector_wording"] = reasons[r["id"]]["inspector_wording"]
        f = norm(r["finding"].split("| Finding:")[-1])
        if f in test:
            stats["test_overlap"] += 1
            continue
        if f in seen:
            stats["duplicate"] += 1
            continue
        if schema_errors(c, codes):
            stats["schema"] += 1
            continue
        if c["urgency"] != "STOP_DETAINABLE" and CONTRADICTION.search(c["urgency_reason"]) \
                and not re.search(r"\bnot\b[^.]{0,30}detain", c["urgency_reason"], re.I):
            stats["reason_contradicts_urgency"] += 1  # text says detainable, label says otherwise
            continue
        if per_code[c["psc_code"]] >= cap:
            stats["capped"] += 1
            continue
        seen.add(f)
        per_code[c["psc_code"]] += 1
        kept.append(r)
    random.shuffle(kept)
    with open(out_path, "w", encoding="utf-8") as fo:
        for r in kept:
            fo.write(json.dumps({"id": r["id"], "prompt": build_prompt(r["finding"]), "finding": r["finding"],
                                 "completion": json.dumps(r["completion"], ensure_ascii=False)}, ensure_ascii=False) + "\n")
    print("kept", len(kept), "dropped", dict(stats))
    print("urgency", dict(Counter(json.loads(json.dumps(r["completion"]))["urgency"] for r in kept)))
    print("categories", dict(sorted(Counter(r["completion"]["psc_code"][:2] for r in kept).items())))
    print("distinct codes", len(per_code), "max per code", max(per_code.values()))


if __name__ == "__main__":
    main()
