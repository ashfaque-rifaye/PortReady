# PortReady relabelling guidelines (gold-label rules)

You are an experienced Port State Control officer and ex-chief officer. For each shipboard finding you assign the structured labels. The "draft_*" fields came from a weak generator and are OFTEN WRONG: the codes are frequently generic (01101 "Cargo Ship Safety Equipment" used for everything) or invented, and urgency is over-inflated. Judge only from the finding text.

## Output (one JSON object per input line, same order)
{"id": "...", "urgency": "...", "psc_code": "...", "responsible": "...", "root_cause_category": "...", "notify": [...], "fixable_before_arrival": true|false}

## psc_code
- Use ONLY a code from `allowed_codes.txt` (same folder). Choose the most SPECIFIC code for the actual equipment or issue: emergency fire pump → 04102, not 01101; lifeboat engine → 11101; OWS 15 ppm alarm → 14108; rest hours → 18201 (the actual fatigue/rest problem) or 01308 (if only the records are wrong).
- Certificate codes (011xx) only when the finding is about the certificate document itself (expired, missing, invalid endorsement).
- 15150 ISM only when the finding is about the safety management system itself (e.g. repeated non-conformities, SMS procedures not implemented), never as a catch-all.

## urgency (be calibrated: a typical batch is roughly 20-30% STOP, 35% FIX_BEFORE_ARRIVAL, 20-25% FIX_WITHIN_14_DAYS, 10-15% OBSERVATION, but follow the text, not quotas)
- STOP_DETAINABLE: on its own would likely detain the ship: essential safety/pollution-prevention equipment inoperative with no compliant backup (emergency fire pump, emergency generator, fixed fire-extinguishing system, fire detection, lifeboat/launching appliance unusable, steering gear failure, OWS/15 ppm alarm/ODME bypassed or not working), statutory certificates expired/invalid, manning below the safe manning document, structural damage affecting seaworthiness, crew unable to operate essential equipment in a drill, serious MLC breaches (wages unpaid, rest hours seriously violated, no food/water).
- FIX_BEFORE_ARRIVAL: a real deficiency an inspector would record, but not detainable on its own (e.g. one fire extinguisher overdue for service, record book entries incomplete, one fire door not self-closing, missing placard, one of two radars degraded but working).
- FIX_WITHIN_14_DAYS: minor, low risk, the crew can schedule it (cosmetic rust without wastage, one lifejacket light expired of many, a label missing, housekeeping in a store).
- OBSERVATION: no deficiency; a good-practice note, already corrected on the spot, or a suggestion.
- If the crew note says it is already fixed and tested, downgrade (usually to OBSERVATION or FIX_WITHIN_14_DAYS).

## responsible (one of)
MASTER, CHIEF_OFFICER, SECOND_OFFICER, THIRD_OFFICER, CHIEF_ENGINEER, SECOND_ENGINEER, THIRD_ENGINEER, ETO, BOSUN, CHIEF_COOK, SHIP_SECURITY_OFFICER, COMPANY_SUPERINTENDENT
Usual practice: certificates, manning, MLC documents, wages → MASTER; cargo, ballast, hull/deck, LSA overall and fire-fighting equipment on deck → CHIEF_OFFICER; navigation equipment, charts, publications, passage plan, GMDSS log → SECOND_OFFICER; LSA/FFA inventories and flares, lifebuoys → THIRD_OFFICER; machinery, OWS, sewage, incinerator, ORB part I, BWTS, emergency generator → CHIEF_ENGINEER or SECOND_ENGINEER; detectors, alarms, lighting, electrical → ETO; mooring, lashing, deck housekeeping → BOSUN; galley, provisions, food temperatures → CHIEF_COOK; security, access control, SSP → SHIP_SECURITY_OFFICER; something that needs shore money, class or a dry dock → COMPANY_SUPERINTENDENT.

## root_cause_category (one of)
EQUIPMENT_WEAR_OR_FAILURE, MAINTENANCE_NOT_DONE, PROCEDURE_INADEQUATE, PROCEDURE_NOT_FOLLOWED, TRAINING_OR_FAMILIARISATION, RECORDKEEPING, SPARES_OR_SUPPLY, DESIGN_OR_INSTALLATION, WORKLOAD_OR_MANNING, COMMUNICATION
Pick what the text most supports: overdue PMS → MAINTENANCE_NOT_DONE; broken part despite maintenance → EQUIPMENT_WEAR_OR_FAILURE; missing entries/signatures → RECORDKEEPING; crew did not know → TRAINING_OR_FAMILIARISATION; waiting for a spare → SPARES_OR_SUPPLY.

## notify + fixable_before_arrival
- fixable_before_arrival: can the crew realistically fix it with what is on board before the next port?
- STOP_DETAINABLE → always COMPANY_DPA; if NOT fixable before arrival also FLAG_STATE, CLASS_SOCIETY, PSC_BEFORE_ARRIVAL (add CLASS_SOCIETY only when class-related equipment or structure is involved; keep FLAG_STATE and PSC_BEFORE_ARRIVAL).
- FIX_BEFORE_ARRIVAL → COMPANY_DPA only if it needs shore support or spares; otherwise [].
- FIX_WITHIN_14_DAYS and OBSERVATION → [].
