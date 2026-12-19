"""Validate an Adaption dataset export for PortReady and write a clean training file.

Usage: python -I tools/validate_dataset.py <export.jsonl|.json|.csv> <clean_out.jsonl> [--testset eval/testset_v1.jsonl]
Keeps rows whose completion is valid JSON matching the schema, uses an official code, and does not
duplicate a held-out test prompt. Prints a report of rejection reasons and label distributions.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from portready_schema import build_prompt, extract_json, load_codes, norm, schema_errors  # noqa: E402

PROMPT_COLS = ["enhanced_prompt", "prompt", "input"]
COMPLETION_COLS = ["enhanced_completion", "completion", "output"]


def read_rows(path):
    p = Path(path)
    if p.suffix == ".csv":
        with p.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    text = p.read_text(encoding="utf-8").strip()
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def pick(row, cols):
    for c in cols:
        if row.get(c):
            return row[c]
    return None


def main():
    src, out = sys.argv[1], sys.argv[2]
    test_prompts = set()
    if "--testset" in sys.argv:
        tp = sys.argv[sys.argv.index("--testset") + 1]
        test_prompts = {norm(json.loads(l)["prompt"]) for l in Path(tp).read_text(encoding="utf-8").splitlines() if l.strip()}
    codes = load_codes()
    rows = read_rows(src)
    reasons, kept, seen = Counter(), [], set()
    dist = {k: Counter() for k in ("urgency", "category", "responsible", "root_cause_category")}
    for r in rows:
        prompt, comp = pick(r, PROMPT_COLS), pick(r, COMPLETION_COLS)
        if not prompt or not comp:
            reasons["missing_columns"] += 1
            continue
        key = norm(prompt)
        if key in seen:
            reasons["duplicate_prompt"] += 1
            continue
        if key in test_prompts:
            reasons["overlaps_testset"] += 1
            continue
        obj = extract_json(comp)
        errs = schema_errors(obj, codes)
        if errs:
            for e in set(errs):
                reasons[e] += 1
            continue
        seen.add(key)
        obj["psc_code_title"] = codes[str(obj["psc_code"]).strip()]  # normalise to official title
        kept.append({"prompt": build_prompt(prompt), "finding": prompt.strip(),
                     "completion": json.dumps(obj, ensure_ascii=False)})
        for k in dist:
            v = obj[k] if k != "category" else str(obj["psc_code"])[:2]
            dist[k][v] += 1
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for k in kept:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"rows in: {len(rows)}  kept: {len(kept)}  ({len(kept) / max(1, len(rows)):.1%})")
    print("rejections (a row can have several reasons):", dict(reasons.most_common()))
    for k, c in dist.items():
        print(f"{k}:", dict(c.most_common()))


if __name__ == "__main__":
    main()
