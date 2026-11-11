"""Author the synthetic fixtures and write them to fixtures/*.jsonl.

All notes are fictional and written for software testing only.
Evidence offsets are computed from quotes here so the JSONL always carries
exact character offsets; the loader re-verifies them.

Run:  python scripts/build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures"

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def ev(notes: dict[str, str], note_id: str, quote: str, section: str | None = None, occurrence: int = 0) -> dict:
    text = notes[note_id]
    start = -1
    for _ in range(occurrence + 1):
        start = text.find(quote, start + 1)
        if start < 0:
            raise ValueError(f"quote {quote!r} not found in note {note_id}")
    if occurrence == 0 and text.find(quote, start + 1) >= 0:
        raise ValueError(f"quote {quote!r} is ambiguous in note {note_id}; pass occurrence=")
    return {"note_id": note_id, "section": section, "quote": quote,
            "offset_start": start, "offset_end": start + len(quote)}


def obs(aid, pid, value, kind, evidence, derivation=None) -> dict:
    return {"assertion_id": aid, "predicate_id": pid, "status": "OBSERVED", "value": value,
            "observation_kind": kind, "evidence": evidence if isinstance(evidence, list) else [evidence],
            "derivation": derivation, "policy_id": None}


def unresolved(aid, pid, derivation) -> dict:
    return {"assertion_id": aid, "predicate_id": pid, "status": "UNRESOLVED", "value": None,
            "observation_kind": None, "evidence": [], "derivation": derivation, "policy_id": None}


HR_DERIV = "ER/PR >= 1% interpreted as HR-positive (convention pending clinical review)"
HER2_IHC1 = "HER2 IHC 1+ interpreted as HER2-negative (convention pending clinical review)"

# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

A_TEXT = (
    "Oncology consult, 2026-10-15. 63-year-old woman with stage IIA invasive breast carcinoma. "
    "Biopsy: ER 95%, PR 70%, HER2 IHC 1+. Menopause: postmenopausal, last menstrual period approximately "
    "12 years ago. Multidisciplinary oncology assessment: adjuvant chemotherapy would not otherwise be "
    "recommended. Neoadjuvant endocrine therapy under discussion."
)
A_CHEMO_SENTENCE = (
    "Multidisciplinary oncology assessment: adjuvant chemotherapy would not otherwise be recommended. "
)
B_TEXT = A_TEXT.replace(A_CHEMO_SENTENCE, "")
C_TEXT = A_TEXT.replace(A_CHEMO_SENTENCE, "Adjuvant chemotherapy would otherwise be recommended. ")
assert B_TEXT != A_TEXT and C_TEXT != A_TEXT

D_TEXT = (
    "Oncology consult. 43-year-old premenopausal patient with stage II invasive breast cancer. "
    "Pathology: ER positive, PR positive, HER2 negative. Patient is not enrolled in a clinical trial. "
    "Oncologist explicitly documents no known contraindication to chemotherapy."
)
E_TEXT = D_TEXT.replace(
    "Oncologist explicitly documents no known contraindication to chemotherapy.",
    "A clear contraindication to chemotherapy is documented by oncology.",
)
assert E_TEXT != D_TEXT

F_SPECIALIST = "Later specialist note: menopausal status is premenopausal."

G_TEXT = (
    "Oncology consult, 2026-09-02. 66-year-old woman with stage I invasive breast carcinoma. "
    "Biopsy: ER 0%, PR 0%, HER2 IHC 1+. Menopause: postmenopausal."
)

H_TEXT = (
    "Oncology consult. 63-year-old woman with stage IIA invasive breast carcinoma. "
    "Biopsy: ER 95%, PR 70%, HER2 IHC 1+. Multidisciplinary oncology assessment: adjuvant chemotherapy "
    "would not otherwise be recommended."
)

I_TEXT = (
    "PATHOLOGY: Core biopsy, left breast: invasive ductal carcinoma, ER 90%, PR 60%, HER2 IHC 1+. "
    "Clinical stage IIB. "
    "ADDENDUM: Outside laboratory review reports HER2 IHC 3+. "
    "ASSESSMENT: Postmenopausal patient. Adjuvant chemotherapy would not otherwise be recommended per tumor board."
)

J_TEXT = (
    "Oncology consult. 39-year-old premenopausal patient with stage IV breast cancer with bone metastases. "
    "Pathology: ER positive, PR positive, HER2 negative."
)

K_TEXT = (
    "Oncology consult. 58-year-old postmenopausal woman with stage IA invasive breast carcinoma. "
    "Pathology: ER 80%, PR 40%, HER2 IHC 0. No evidence of distant metastasis on staging imaging. "
    "Family history: sister diagnosed with HER2-positive breast cancer while premenopausal. "
    "Tumor board: adjuvant chemotherapy would not otherwise be recommended."
)

L_TEXT = (
    "Oncology consult. 45-year-old premenopausal patient with stage III invasive breast cancer. "
    "Pathology: ER positive, PR negative, HER2 negative. Patient is enrolled in a neoadjuvant endocrine "
    "therapy clinical trial. No contraindication to chemotherapy documented by oncology."
)

M_TEXT = (
    "Oncology consult. 41-year-old premenopausal patient with stage I invasive breast cancer. "
    "Pathology: ER positive, PR positive, HER2 negative. Oncologist documents no contraindication to chemotherapy."
)


def case_a_assertions(notes, nid="consult", prefix="A") -> list[dict]:
    return [
        obs(f"{prefix}-stage", "cancer_stage", "II", "DIRECT", ev(notes, nid, "stage IIA"),
            "substage IIA normalized to stage group II"),
        obs(f"{prefix}-hr", "hr_positive", True, "INTERPRETED", ev(notes, nid, "ER 95%, PR 70%"), HR_DERIV),
        obs(f"{prefix}-her2", "her2_negative", True, "INTERPRETED", ev(notes, nid, "HER2 IHC 1+"), HER2_IHC1),
        obs(f"{prefix}-meno", "menopausal_status", "POST", "DIRECT", ev(notes, nid, "postmenopausal")),
    ]


def case_d_assertions(notes, prefix="D") -> list[dict]:
    return [
        obs(f"{prefix}-stage", "cancer_stage", "II", "DIRECT", ev(notes, "consult", "stage II")),
        obs(f"{prefix}-hr", "hr_positive", True, "DIRECT", ev(notes, "consult", "ER positive, PR positive")),
        obs(f"{prefix}-her2", "her2_negative", True, "DIRECT", ev(notes, "consult", "HER2 negative")),
        obs(f"{prefix}-meno", "menopausal_status", "PRE", "DIRECT", ev(notes, "consult", "premenopausal")),
        obs(f"{prefix}-trial", "in_clinical_trial", False, "DIRECT",
            ev(notes, "consult", "Patient is not enrolled in a clinical trial.")),
    ]


CASES: list[dict] = []
GOLD: list[dict] = []


def add(case_id, description, notes: dict[str, tuple[str, str]], assertions, expected, tags=()):
    CASES.append({
        "case_id": case_id,
        "description": description,
        "tags": list(tags),
        "notes": [{"note_id": k, "note_type": t, "text": txt} for k, (t, txt) in notes.items()],
        "expected": expected,
    })
    GOLD.append({"case_id": case_id, "assertions": assertions})


def exp(status, claims=None, unresolved=(), conflicts=(), resolutions=None, robust=None):
    out = {"status": status, "claims": claims or {}, "unresolved_predicates": sorted(unresolved),
           "conflicted_predicates": sorted(conflicts)}
    if resolutions is not None:
        out["conflict_resolution_statuses"] = sorted(resolutions)
        out["conflict_robust_status"] = robust
    return out


# ---------------------------------------------------------------------------
# Cases A-F (handoff section 6)
# ---------------------------------------------------------------------------

n = {"consult": A_TEXT}
add("A", "2.2 clearly applicable", {"consult": ("Oncology consult", A_TEXT)},
    case_a_assertions(n) + [
        obs("A-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
            ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
    ],
    {
        "ASCO-2.2": exp("APPLICABLE", {"population_scope": "APPLICABLE", "statement_applies": "APPLICABLE"}),
        "ASCO-2.3": exp("NOT_APPLICABLE", {"population_scope": "NOT_APPLICABLE",
                                           "routine_non_offer_condition": "UNDETERMINED"},
                        unresolved=["in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["handoff-core"])

n = {"consult": B_TEXT}
add("B", "Case A with the chemotherapy assessment removed (no statement that chemo IS recommended)",
    {"consult": ("Oncology consult", B_TEXT)},
    case_a_assertions(n) + [
        unresolved("B-chemo", "adjuvant_chemo_recommended", "No oncology assessment of adjuvant chemotherapy in note"),
    ],
    {
        "ASCO-2.2": exp("UNDETERMINED", {"population_scope": "APPLICABLE", "statement_applies": "UNDETERMINED"},
                        unresolved=["adjuvant_chemo_recommended"]),
        "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=["in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["handoff-core", "missing"])

n = {"consult": C_TEXT}
add("C", "Case A with chemotherapy positively recommended", {"consult": ("Oncology consult", C_TEXT)},
    case_a_assertions(n) + [
        obs("C-chemo", "adjuvant_chemo_recommended", True, "DIRECT",
            ev(n, "consult", "Adjuvant chemotherapy would otherwise be recommended")),
    ],
    {
        "ASCO-2.2": exp("NOT_APPLICABLE", {"population_scope": "APPLICABLE", "statement_applies": "NOT_APPLICABLE"}),
        "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=["in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["handoff-core"])

n = {"consult": D_TEXT}
add("D", "2.3 routine non-offer statement in scope", {"consult": ("Oncology consult", D_TEXT)},
    case_d_assertions(n) + [
        obs("D-contra", "chemo_contraindicated", False, "INTERPRETED",
            ev(n, "consult", "no known contraindication to chemotherapy"),
            "Explicit oncologist documentation of no known contraindication taken as chemo_contraindicated=False "
            "(pending mentor review)"),
    ],
    {
        "ASCO-2.3": exp("APPLICABLE", {"population_scope": "APPLICABLE", "routine_non_offer_condition": "APPLICABLE",
                                       "statement_applies": "APPLICABLE", "exception_engaged": "NOT_APPLICABLE"}),
        "ASCO-2.2": exp("NOT_APPLICABLE", {"population_scope": "NOT_APPLICABLE"},
                        unresolved=["adjuvant_chemo_recommended"]),
    }, tags=["handoff-core"])

n = {"consult": E_TEXT}
add("E", "Case D with a clear chemotherapy contraindication (exception engaged)",
    {"consult": ("Oncology consult", E_TEXT)},
    case_d_assertions(n) + [
        obs("E-contra", "chemo_contraindicated", True, "DIRECT",
            ev(n, "consult", "A clear contraindication to chemotherapy is documented by oncology.")),
    ],
    {
        "ASCO-2.3": exp("NOT_APPLICABLE", {"population_scope": "APPLICABLE",
                                           "routine_non_offer_condition": "NOT_APPLICABLE",
                                           "statement_applies": "NOT_APPLICABLE", "exception_engaged": "APPLICABLE"}),
        "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    }, tags=["handoff-core", "exception"])

n = {"consult": A_TEXT, "specialist": F_SPECIALIST}
add("F", "Case A plus a later specialist note stating premenopausal (conflict)",
    {"consult": ("Oncology consult", A_TEXT), "specialist": ("Specialist note", F_SPECIALIST)},
    case_a_assertions(n, prefix="F") + [
        obs("F-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
            ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
        obs("F-meno-specialist", "menopausal_status", "PRE", "DIRECT", ev(n, "specialist", "premenopausal")),
    ],
    {
        "ASCO-2.2": exp("CONFLICT", {"population_scope": "CONFLICT", "statement_applies": "CONFLICT"},
                        conflicts=["menopausal_status"], resolutions=["APPLICABLE", "NOT_APPLICABLE"]),
        "ASCO-2.3": exp("CONFLICT", {"routine_non_offer_condition": "UNDETERMINED"},
                        unresolved=["in_clinical_trial", "chemo_contraindicated"],
                        conflicts=["menopausal_status"], resolutions=["NOT_APPLICABLE", "UNDETERMINED"]),
    }, tags=["handoff-core", "conflict"])

# ---------------------------------------------------------------------------
# Further tests (handoff section 6, "useful further tests")
# ---------------------------------------------------------------------------

n = {"consult": G_TEXT}
add("G", "HR-negative plus missing chemotherapy assessment: 2.2 still NOT_APPLICABLE",
    {"consult": ("Oncology consult", G_TEXT)},
    [
        obs("G-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
        obs("G-hr", "hr_positive", False, "INTERPRETED", ev(n, "consult", "ER 0%, PR 0%"),
            "ER 0% and PR 0% interpreted as HR-negative (convention pending clinical review)"),
        obs("G-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
        obs("G-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    ],
    {
        "ASCO-2.2": exp("NOT_APPLICABLE", {"population_scope": "NOT_APPLICABLE", "statement_applies": "NOT_APPLICABLE"},
                        unresolved=["adjuvant_chemo_recommended"]),
        "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=["in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["unknown-vs-false"])

n = {"consult": H_TEXT}
add("H", "Chemo not recommended but menopausal status undocumented (age must not be used): UNDETERMINED",
    {"consult": ("Oncology consult", H_TEXT)},
    [
        obs("H-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage IIA"),
            "substage IIA normalized to stage group II"),
        obs("H-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 95%, PR 70%"), HR_DERIV),
        obs("H-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
        obs("H-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
            ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
        unresolved("H-meno", "menopausal_status", "Menopausal status not documented; not inferred from age 63"),
    ],
    {
        "ASCO-2.2": exp("UNDETERMINED", {"population_scope": "UNDETERMINED"}, unresolved=["menopausal_status"]),
        "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status", "in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["missing", "no-age-inference"])

n = {"consult": I_TEXT}
add("I", "Contradictory HER2 results in separate sections: CONFLICT", {"consult": ("Consult with addendum", I_TEXT)},
    [
        obs("I-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage IIB", "CLINICAL"),
            "substage IIB normalized to stage group II"),
        obs("I-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 90%, PR 60%", "PATHOLOGY"), HR_DERIV),
        obs("I-her2-path", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+", "PATHOLOGY"),
            HER2_IHC1),
        obs("I-her2-addendum", "her2_negative", False, "INTERPRETED", ev(n, "consult", "HER2 IHC 3+", "ADDENDUM"),
            "HER2 IHC 3+ interpreted as HER2-positive (convention pending clinical review)"),
        obs("I-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "Postmenopausal", "ASSESSMENT")),
        obs("I-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
            ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended", "ASSESSMENT")),
    ],
    {
        "ASCO-2.2": exp("CONFLICT", conflicts=["her2_negative"], resolutions=["APPLICABLE", "NOT_APPLICABLE"]),
        # Postmenopausal => 2.3 is out of scope under either HER2 reading: conflict is non-pivotal,
        # but the headline status stays CONFLICT (conservative policy, pending mentor review).
        "ASCO-2.3": exp("CONFLICT", unresolved=["in_clinical_trial", "chemo_contraindicated"],
                        conflicts=["her2_negative"], resolutions=["NOT_APPLICABLE", "NOT_APPLICABLE"],
                        robust="NOT_APPLICABLE"),
    }, tags=["conflict"])

n = {"consult": J_TEXT}
add("J", "2.3 with a false scope predicate (stage IV) and unknown exception: NOT_APPLICABLE, not undetermined",
    {"consult": ("Oncology consult", J_TEXT)},
    [
        obs("J-stage", "cancer_stage", "IV", "DIRECT", ev(n, "consult", "stage IV")),
        obs("J-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
        obs("J-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
        obs("J-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
    ],
    {
        "ASCO-2.3": exp("NOT_APPLICABLE", {"population_scope": "NOT_APPLICABLE",
                                           "routine_non_offer_condition": "UNDETERMINED",
                                           "exception_engaged": "NOT_APPLICABLE"},
                        unresolved=["in_clinical_trial", "chemo_contraindicated"]),
        "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    }, tags=["unknown-vs-false"])

n = {"consult": K_TEXT}
add("K", "Negated finding and family history present; gold labels use only the patient's own facts",
    {"consult": ("Oncology consult", K_TEXT)},
    [
        obs("K-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage IA"),
            "substage IA normalized to stage group I"),
        obs("K-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 80%, PR 40%"), HR_DERIV),
        obs("K-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 0"),
            "HER2 IHC 0 interpreted as HER2-negative (convention pending clinical review)"),
        obs("K-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal woman")),
        obs("K-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
            ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
    ],
    {
        "ASCO-2.2": exp("APPLICABLE"),
        "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=["in_clinical_trial", "chemo_contraindicated"]),
    }, tags=["negation", "family-history", "extractor-trap"])

n = {"consult": L_TEXT}
add("L", "2.3 in scope, patient enrolled in a clinical trial (trial exception engaged)",
    {"consult": ("Oncology consult", L_TEXT)},
    [
        obs("L-stage", "cancer_stage", "III", "DIRECT", ev(n, "consult", "stage III")),
        obs("L-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER positive, PR negative"),
            "ER positive with PR negative interpreted as HR-positive (convention pending clinical review)"),
        obs("L-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
        obs("L-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
        obs("L-trial", "in_clinical_trial", True, "DIRECT",
            ev(n, "consult", "Patient is enrolled in a neoadjuvant endocrine therapy clinical trial.")),
        obs("L-contra", "chemo_contraindicated", False, "INTERPRETED",
            ev(n, "consult", "No contraindication to chemotherapy documented by oncology."),
            "Oncology documents no contraindication; taken as chemo_contraindicated=False (pending mentor review)"),
    ],
    {
        "ASCO-2.3": exp("NOT_APPLICABLE", {"population_scope": "APPLICABLE",
                                           "routine_non_offer_condition": "NOT_APPLICABLE",
                                           "exception_engaged": "APPLICABLE"}),
        "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    }, tags=["exception"])

n = {"consult": M_TEXT}
add("M", "2.3 in scope, no contraindication, trial status undocumented: UNDETERMINED (no False default)",
    {"consult": ("Oncology consult", M_TEXT)},
    [
        obs("M-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
        obs("M-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
        obs("M-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
        obs("M-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
        obs("M-contra", "chemo_contraindicated", False, "INTERPRETED",
            ev(n, "consult", "Oncologist documents no contraindication to chemotherapy."),
            "Oncologist documents no contraindication; taken as chemo_contraindicated=False (pending mentor review)"),
    ],
    {
        "ASCO-2.3": exp("UNDETERMINED", {"population_scope": "APPLICABLE",
                                         "routine_non_offer_condition": "UNDETERMINED",
                                         "exception_engaged": "UNDETERMINED"},
                        unresolved=["in_clinical_trial"]),
        "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    }, tags=["unknown-vs-false", "missing"])


def main() -> None:
    FIX.mkdir(exist_ok=True)
    with open(FIX / "synthetic_cases.jsonl", "w") as f:
        for c in CASES:
            f.write(json.dumps(c) + "\n")
    with open(FIX / "gold_assertions.jsonl", "w") as f:
        for g in GOLD:
            f.write(json.dumps(g) + "\n")
    print(f"wrote {len(CASES)} cases to {FIX}")


if __name__ == "__main__":
    main()
