# PortReady-Qwen3.5-4B
> Code, data, evaluation and docs. **Model weights (LoRA adapter):** [Hugging Face: Ashfaque94/PortReady-Qwen3.5-4B](https://huggingface.co/Ashfaque94/PortReady-Qwen3.5-4B). Licence: Apache-2.0.

**From a problem found on board to fixed and documented, offline.** PortReady reads a ship crew's free-text pre-arrival self-inspection finding and returns, as one JSON object:
1. **Urgency** for Port State Control (PSC): `STOP_DETAINABLE` / `FIX_BEFORE_ARRIVAL` / `FIX_WITHIN_14_DAYS` / `OBSERVATION`, with the reason
2. **Fix plan**: steps, the **rank responsible**, spares or tools, the verification test, the evidence to keep
3. **Close-out paperwork**: a draft **ISM Code non-conformity record** (immediate cause, root cause, corrective action, *preventive* action, verification) + who to notify (company DPA, flag, class, PSC before arrival)
4. **Fleet coding**: the official harmonised **Paris/Tokyo MoU deficiency code** and title, for consistent trend analysis ashore

Built for the HackCulture × Adaption **Adaptive Intelligence Challenge** with Adaption's Adaptive Data (Invent a Dataset), AutoScientist and Visualize.

## Why a small open model (and not a frontier chatbot)
- **Offline at sea:** ships run on expensive, limited satellite links. A 4B model runs on the ship's office laptop
- **Sensitive data:** inspection findings affect vetting, charters and insurance; they stay on board
- **Niche standards:** general models invent deficiency codes. See the "invalid code" metric below
- **Consistency for audits:** pinned weights give the same answer for the same finding

## Results (held-out, never trained on)
**Adaption AutoScientist win rate vs base `Qwen/Qwen3.5-4B`: 83.1%** (target 75%; iteration 1: 61.9%)

Task metrics on the held-out set (`eval/score.py`, base vs PortReady):

| Metric | Base Qwen3.5-4B | PortReady |
|---|---|---|
| Valid JSON % | 99.2 | 100.0 |
| Full schema valid % | 0.0 | 14.2 |
| Urgency exact % | 47.5 | 67.5 |
| Urgency within one level % | 84.2 | 100.0 |
| Detainable (STOP) F1 % | 53.1 | 53.7 |
| Under-triage % (lower is better) | 4.2 | 16.7 |
| PSC code exact % | 0.0 | 15.8 |
| PSC code acceptable % | 0.0 | 19.2 |
| PSC code exact %, with title-to-code lookup | 5.0 | 44.2 |
| PSC code acceptable %, with title-to-code lookup | 5.0 | 47.5 |
| Category % | 1.7 | 75.8 |
| Invalid/invented code % (lower is better) | 100.0 | 6.7 |
| Responsible rank % | 47.5 | 75.8 |
| Root-cause category % | 49.2 | 85.8 |

How to read this table:
- **What clearly improved:** urgency (67.5% exact vs 47.5%; 100% within one level), the responsible rank (75.8% vs 47.5%), root cause (85.8% vs 49.2%), the deficiency category (75.8% vs 1.7%), and real codes instead of invented ones (6.7% invalid vs 100%). The base model never produced a code from the official list.
- **Code lookup:** PortReady usually names the right item (the title) but often gets the five-digit number wrong. A deterministic lookup from the predicted title to the official list (`repair_code` in `tools/portready_schema.py`) raises exact codes from 15.8% to 44.2%. Use it in production.
- **Detainable findings, the main weakness:** when PortReady says `STOP_DETAINABLE` it was right 11 times out of 11 (precision 100%), but it caught only 11 of the 30 detainable findings. The other 19 became `FIX_BEFORE_ARRIVAL`, one level too low. The base model's lower under-triage (4.2%) comes from calling 69% of all findings detainable. Use the conservative policy below on board.
- **Full schema validity** is low (14.2%) almost entirely because of the title-vs-code mismatch above. All other fields pass the checker.

**Optional conservative policy (recommended on board).** `conservative_urgency()` in `tools/portready_schema.py` escalates any `FIX_BEFORE_ARRIVAL` on emergency systems (04), fire safety (07) or life-saving appliances (11) to `STOP_DETAINABLE` and adds the company DPA to `notify`, until an officer confirms. Together with `repair_code()`, on the same predictions (`python -I eval/score.py --conservative ...`):

| PortReady | Raw output | With repair_code + conservative policy |
|---|---|---|
| Detainable recall | 37% (11/30) | **67%** (20/30) |
| Detainable precision | 100% | 54% |
| Detainable F1 | 53.7% | **59.7%** |
| Under-triage (lower is better) | 16.7% | **9.2%** |
| Urgency exact | 67.5% | 62.5% |
| PSC code exact | 15.8% | **44.2%** |
| Full schema valid | 14.2% | **44.2%** |

The three categories are the classic detention areas, but we chose this policy *after* seeing the test results, so treat these numbers as indicative, not as an independent result. Both helpers are deterministic, so you can audit them in a few lines of code.

Robustness check: re-running PortReady one finding at a time (no batch padding; private notebook `portready-eval-unbatched-check`) gave the same picture within ±3.4 points: urgency 65.8%, STOP F1 53.7%, responsible 79.2%, invalid code 4.2% (`eval/preds_portready_unbatched.jsonl`).

Test set: 120 hand-written findings across 16 PSC categories (30 detainable / 40 fix-before-arrival / 30 fix-within-14-days / 20 observation), written independently of the training data. Same prompt, greedy decoding, for both models. Scorer: `eval/score.py`.

## Example
Input:
```
Ship: bulk carrier | Next port: Rotterdam | Finding: emergency fire pump started but no water at hydrant no.5, pressure gauge zero
```
Output (greedy decoding, from the last cell of the Kaggle notebook, unedited):
```json
{
  "urgency": "STOP_DETAINABLE",
  "urgency_reason": "Inoperative emergency fire pump poses immediate risk to vessel safety and firefighting capability.",
  "psc_code": "04102",
  "psc_code_title": "Emergency fire pump and its pipes",
  "category": "04 Emergency systems",
  "convention": "SOLAS Ch. II-2",
  "responsible": "CHIEF_ENGINEER",
  "fix_steps": [
    "Isolate and depressurize the emergency fire pump system",
    "Inspect suction and discharge valves for leakage or misalignment",
    "Check pump priming and verify water flow from hydrant no.5",
    "Test pump operation under load and record pressure readings",
    "Conduct full system functional test with Master's approval"
  ],
  "spares_or_tools": [
    "Pipe wrenches",
    "Valve handwheels",
    "Pressure gauge calibration kit",
    "Leak detection spray",
    "Fire pump test logbook"
  ],
  "verification_test": "Run emergency fire pump for 10 minutes and confirm steady pressure at hydrant no.5 exceeds minimum required rating.",
  "evidence_to_keep": [
    "Pressure test record",
    "Pump operation log entry",
    "Photographs of hydrant no.5 and gauge",
    "Chief Engineer's statement of fact"
  ],
  "root_cause_category": "EQUIPMENT_WEAR_OR_FAILURE",
  "ism_report": {
    "immediate_cause": "Emergency fire pump failed to build pressure due to suction line blockage or valve leakage.",
    "root_cause": "Pre-arrival inspection checklist did not include functional pressure testing of emergency fire pump at hydrants.",
    "corrective_action": "Repair suction line leak, prime pump, and restore full system pressure.",
    "preventive_action": "Update PMS to include mandatory weekly pressure verification at all hydrants during engine room rounds.",
    "verification": "Superintendent to review updated PMS and verify completion during next port call."
  },
  "notify": [
    "COMPANY_DPA",
    "FLAG_STATE",
    "CLASS_SOCIETY",
    "PSC_BEFORE_ARRIVAL"
  ],
  "inspector_wording": "Emergency fire pump inoperative; no water flow or pressure observed at hydrant no.5."
}
```
A similar test-set finding (T010: the pump failed to start, with air in the suction) got the right code, rank, fix plan and ISM report but was rated `FIX_BEFORE_ARRIVAL`. That is the under-triage weakness described above.

## How to use
```python
from transformers import AutoModelForImageTextToText, AutoTokenizer  # Qwen3.5 = ConditionalGeneration class
from peft import PeftModel
import sys; sys.path.insert(0, "tools")
from portready_schema import build_prompt, extract_json, load_codes, repair_code, conservative_urgency

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-4B")
base = AutoModelForImageTextToText.from_pretrained("Qwen/Qwen3.5-4B", torch_dtype="auto", device_map="auto")
model = PeftModel.from_pretrained(base, "Ashfaque94/PortReady-Qwen3.5-4B")
msgs = [{"role": "user", "content": build_prompt("Ship: oil tanker | Next port: Rotterdam | Finding: 15ppm alarm not working")}]
x = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", enable_thinking=False).to(model.device)
raw = tok.decode(model.generate(x, max_new_tokens=900, do_sample=False)[0, x.shape[1]:], skip_special_tokens=True)
result = conservative_urgency(repair_code(extract_json(raw), load_codes()))  # recommended post-processing
print(result)
```

## Training
- **Data:** 2,356 instruction pairs (`data/train_v1.jsonl`), 121 official codes across 16 PSC categories; urgency 16% detainable / 52% fix-before-arrival / 26% within-14-days / 7% observation
  1. **Invent a Dataset** (Adaption): 2,000 general findings (`data/invent_prompt_v1.txt`) + 800 minor/observation findings to balance urgency
  2. **Validation found the raw labels unreliable:** 55% "detainable", <1% minor; many generic or invented codes (e.g. `15106`, which does not exist); 10% broken JSON; 3 unrelated non-maritime prompts in the export
  3. **Expert relabelling** of every structured field (urgency, code, rank, root cause, notify) under written rules (`data/relabel_guidelines.md`); free-text fix plans and ISM drafts kept from Invent. Rows whose urgency moved by 2+ levels were dropped (their free text was written for another severity); 187 downgraded reasons were rewritten
  4. **Balancing:** max 90 rows per code (the raw data was 22% emergency fire pump + 15 ppm alarm), test-set overlap removed
  5. **Adaption quality grade:** raw Invent output **B (8.0)** → curated set **A (10.0)**
  6. **Adaptive Data pass, run and then deliberately not used for training:** we ran Adaptive Data (dedup, checklist verification, a blueprint saying the labels are frozen, hallucination mitigation) on the curated set.
     - Its checklist scored the output **98.2%**, and the grade stayed A (10.0 → 9.8; completion quality +1.9%).
     - Our validator showed it **rewrote the expert labels in 2,263 of 2,356 rows** despite the blueprint: urgency re-inflated to 45% detainable (from 16%), **454 invalid codes**, 1,914 code/category mismatches.
     - AutoScientist was therefore trained on the verified pre-adaptation file.
     - Lesson for structured-output tasks: generic quality scores do not check domain label correctness, so validate labels with a deterministic checker after every LLM data step.
- **Validation:** every row checked by `tools/validate_dataset.py`: valid JSON, all fields, code exists in the official list with its official title, STOP items always notify the company DPA, held-out prompts excluded
- **AutoScientist (Tiny, `Qwen/Qwen3.5-4B`):** 2 iterations, target win rate 0.75. Iteration 1 (lr 1e-5, 1 epoch) reached a **0.619** win rate; iteration 2 reached **0.831** vs the base model and was kept
- **Best config:** LoRA r=16, α=32, dropout 0.1, target modules q/k/v/o/gate/up/down_proj, lr 1e-4 cosine (min ratio 0.1, warmup 3%), 4 epochs, batch 8, weight decay 0.01, loss on completions only. 84 steps; train loss 1.19 → 0.63, eval loss 0.738 → 0.710 (`trainer_state.json`)
- **Base model:** Adaption's export named `togethercomputer/Qwen3.5-4B` as the base. We repointed `adapter_config.json` to the public **`Qwen/Qwen3.5-4B`** after checking that all 128 LoRA target modules match the public checkpoint's tensor names and shapes (checksums in `SHA256SUMS`)
- Run id `f70d64c9-9140-402d-8dd4-ef3cc7fabdc7`

## Data sources
- Paris MoU *Overview of Deficiency Codes*, 1 July 2024 (public): the label space (`data/paris-mou-deficiency-codes-2024-07.txt`)
- Synthetic findings generated with Adaption's Invent a Dataset. **No real ship, crew or company data**

## Limitations and safety
- **Decision support, not an official PSC determination.** Inspectors decide; masters and companies remain responsible under the ISM Code
- **Under-triage of detainable findings:** 19 of 30 detainable test findings were rated one level lower (see Results). Never use PortReady to downgrade a finding an officer considers serious
- Synthetic training data; urgency boundaries (e.g. "fix before arrival" vs "detainable") are judgement calls and vary by port state and inspector
- Code list as of July 2024; regional MoUs and the USCG use their own variations
- English only (the maritime working language)

## Reproduce
```bash
# 1. clean an Adaption export and check it against the official code list
python -I tools/validate_dataset.py export.jsonl clean.jsonl --testset eval/testset_v1.jsonl
# 2. after relabelling: merge labels into completions, then build the training file
python -I tools/merge_relabels.py parsed.json relabel_dir batch merged.jsonl --max-jump 1
python -I tools/build_train.py data/train_v1.jsonl --parts merged_v1.jsonl merged_v2.jsonl --cap 90 --testset eval/testset_v1.jsonl
# 3. evaluate base vs adapted (GPU): notebooks/portready_eval_kaggle.py, then
python -I eval/score.py eval/testset_v1.jsonl preds_base.jsonl preds_portready.jsonl
```
