"""Shared schema + official PSC code list for PortReady (validator and scorer)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE_FILE = ROOT / "data" / "paris-mou-deficiency-codes-2024-07.txt"

URGENCY = ["STOP_DETAINABLE", "FIX_BEFORE_ARRIVAL", "FIX_WITHIN_14_DAYS", "OBSERVATION"]
RESPONSIBLE = ["MASTER", "CHIEF_OFFICER", "SECOND_OFFICER", "THIRD_OFFICER", "CHIEF_ENGINEER",
               "SECOND_ENGINEER", "THIRD_ENGINEER", "ETO", "BOSUN", "CHIEF_COOK",
               "SHIP_SECURITY_OFFICER", "COMPANY_SUPERINTENDENT"]
ROOT_CAUSES = ["EQUIPMENT_WEAR_OR_FAILURE", "MAINTENANCE_NOT_DONE", "PROCEDURE_INADEQUATE",
               "PROCEDURE_NOT_FOLLOWED", "TRAINING_OR_FAMILIARISATION", "RECORDKEEPING",
               "SPARES_OR_SUPPLY", "DESIGN_OR_INSTALLATION", "WORKLOAD_OR_MANNING", "COMMUNICATION"]
NOTIFY = ["COMPANY_DPA", "FLAG_STATE", "CLASS_SOCIETY", "PSC_BEFORE_ARRIVAL"]
ISM_KEYS = ["immediate_cause", "root_cause", "corrective_action", "preventive_action", "verification"]
KEYS = ["urgency", "urgency_reason", "psc_code", "psc_code_title", "category", "convention",
        "responsible", "fix_steps", "spares_or_tools", "verification_test", "evidence_to_keep",
        "root_cause_category", "ism_report", "notify", "inspector_wording"]

SYSTEM_PROMPT = (
    "You are PortReady, an offline assistant for ship crews preparing for Port State Control (PSC). "
    "Read the shipboard self-inspection finding and reply with ONLY one JSON object with keys: "
    + ", ".join(KEYS) + ". "
    "urgency is one of " + "|".join(URGENCY) + ". "
    "psc_code is the five-digit Paris/Tokyo MoU deficiency code and psc_code_title its official title. "
    "responsible is one of " + "|".join(RESPONSIBLE) + ". "
    "root_cause_category is one of " + "|".join(ROOT_CAUSES) + ". "
    "fix_steps has 2-5 imperative steps; spares_or_tools and evidence_to_keep are lists; "
    "ism_report has " + ", ".join(ISM_KEYS) + "; notify is a list from " + "|".join(NOTIFY) + "."
)


def build_prompt(finding_line):
    """The exact input text used for training AND evaluation (same for base and adapted models)."""
    return SYSTEM_PROMPT + "\n\n" + finding_line.strip()


def load_codes():
    """Return {code: title} from the official Paris MoU list (July 2024)."""
    codes = {}
    for line in CODE_FILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d{5})\s{2,}(.*\S)\s*$", line)
        if m:
            codes.setdefault(m.group(1), re.sub(r"\s+", " ", m.group(2)))
    return codes


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def extract_json(text):
    """Parse the first JSON object in a model output (tolerates code fences / chatter)."""
    if isinstance(text, dict):
        return text
    text = str(text).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except Exception:
                    return None
    return None


def schema_errors(obj, codes):
    """List of problems with one PortReady output object (empty list = valid)."""
    errs = []
    if not isinstance(obj, dict):
        return ["not_json_object"]
    for k in KEYS:
        if k not in obj:
            errs.append(f"missing:{k}")
    if obj.get("urgency") not in URGENCY:
        errs.append("bad_urgency")
    code = str(obj.get("psc_code", "")).strip()
    if code not in codes:
        errs.append("invalid_code")
    elif norm(obj.get("psc_code_title", ""))[:12] != norm(codes[code])[:12]:
        errs.append("title_mismatch")
    if code and not str(obj.get("category", "")).strip().startswith(code[:2]):
        errs.append("category_mismatch")
    if obj.get("responsible") not in RESPONSIBLE:
        errs.append("bad_responsible")
    if obj.get("root_cause_category") not in ROOT_CAUSES:
        errs.append("bad_root_cause")
    steps = obj.get("fix_steps")
    if not isinstance(steps, list) or not (2 <= len(steps) <= 5):
        errs.append("fix_steps_count")
    ism = obj.get("ism_report")
    if not isinstance(ism, dict) or any(not str(ism.get(k, "")).strip() for k in ISM_KEYS):
        errs.append("ism_incomplete")
    notify = obj.get("notify")
    if not isinstance(notify, list) or any(n not in NOTIFY for n in notify):
        errs.append("bad_notify")
    elif obj.get("urgency") == "STOP_DETAINABLE" and "COMPANY_DPA" not in notify:
        errs.append("stop_without_dpa")
    for k in ("spares_or_tools", "evidence_to_keep"):
        if k in obj and not isinstance(obj[k], list):
            errs.append(f"not_list:{k}")
    return errs


def repair_code(obj, codes):
    """Deterministic post-processing: if the predicted code's official title does not match the predicted
    title, but the title names exactly one official code (preferring the same two-digit category),
    replace the code with that one and copy its official title. Returns the (possibly) corrected object.
    The model tends to know WHICH item is deficient (the title) better than its five-digit number."""
    if not isinstance(obj, dict):
        return obj
    code, title = str(obj.get("psc_code", "")).strip(), norm(obj.get("psc_code_title", ""))
    if not title or (code in codes and norm(codes[code])[:12] == title[:12]):
        return obj
    cands = [c for c, t in codes.items() if norm(t) == title]
    if not cands and len(title) >= 8:
        cands = [c for c, t in codes.items() if norm(t)[:20] == title[:20]]
    same = [c for c in cands if c[:2] == code[:2]] or cands
    if len(set(same)) == 1:
        obj = dict(obj, psc_code=same[0], psc_code_title=codes[same[0]])
    return obj


CRITICAL_CATEGORIES = {"04", "07", "11"}  # emergency systems, fire safety, life-saving appliances


def conservative_urgency(obj):
    """Optional safety policy: treat FIX_BEFORE_ARRIVAL on emergency, fire-fighting or life-saving equipment
    as STOP_DETAINABLE until an officer reviews it. Trades some precision for fewer missed detentions."""
    if isinstance(obj, dict) and obj.get("urgency") == "FIX_BEFORE_ARRIVAL" \
            and str(obj.get("psc_code", ""))[:2] in CRITICAL_CATEGORIES:
        obj = dict(obj, urgency="STOP_DETAINABLE", urgency_reason=str(obj.get("urgency_reason", "")) +
                   " [Escalated by conservative policy: critical safety equipment, officer to confirm.]",
                   notify=sorted(set(obj.get("notify") or []) | {"COMPANY_DPA"}))
    return obj
