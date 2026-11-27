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


def add(case_id, description, notes: dict[str, tuple[str, str]], assertions, expected, tags=(), split="dev"):
    CASES.append({
        "case_id": case_id,
        "description": description,
        "split": split,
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


# ---------------------------------------------------------------------------
# HELD-OUT cases (Milestone 4). Gold labels were written before the extractors
# were run on these notes; do not tune extractors against them.
# ---------------------------------------------------------------------------

UNR_23 = ["in_clinical_trial", "chemo_contraindicated"]
H = "heldout"


def notes1(text):
    return {"consult": text}, {"consult": ("Oncology consult", text)}


n, nn = notes1(
    "Oncology consult. 58 y/o F, postmenopausal. cT2N0, clinical stage IIA IDC of the left breast. "
    "ER+ (90%), PR+ (50%), HER2 1+ by IHC. MDT: adj chemo not indicated."
)
add("N", "Abbreviated note; 2.2 applicable", nn, [
    obs("N-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage IIA"), "substage IIA normalized to II"),
    obs("N-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER+ (90%), PR+ (50%)"), HR_DERIV),
    obs("N-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 1+ by IHC"), HER2_IHC1),
    obs("N-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("N-chemo", "adjuvant_chemo_recommended", False, "INTERPRETED", ev(n, "consult", "adj chemo not indicated"),
        "'adj chemo not indicated' interpreted as adjuvant chemotherapy not recommended (pending review)"),
], {"ASCO-2.2": exp("APPLICABLE"), "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)},
    tags=["abbreviation"], split=H)

n, nn = notes1(
    "Oncology consult. 67-year-old postmenopausal woman with stage III invasive breast cancer. "
    "Pathology: ER positive, PR positive, HER2 negative. Oncology: chemotherapy is recommended in the adjuvant setting."
)
add("O", "Chemo recommended, alternate phrasing: 2.2 not applicable", nn, [
    obs("O-stage", "cancer_stage", "III", "DIRECT", ev(n, "consult", "stage III")),
    obs("O-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("O-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("O-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("O-chemo", "adjuvant_chemo_recommended", True, "DIRECT",
        ev(n, "consult", "chemotherapy is recommended in the adjuvant setting")),
], {"ASCO-2.2": exp("NOT_APPLICABLE", {"population_scope": "APPLICABLE"}),
    "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)}, tags=["paraphrase"], split=H)

n, nn = notes1(
    "Oncology consult. 36-year-old premenopausal patient, stage I invasive breast cancer. "
    "Biopsy: ER 60%, PR 5%, HER2 IHC 0. She is not participating in any clinical trial. "
    "Oncology notes no contraindication to chemotherapy."
)
add("P", "2.3 routine non-offer applies, alternate trial phrasing", nn, [
    obs("P-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("P-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 60%, PR 5%"), HR_DERIV),
    obs("P-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 0"),
        "HER2 IHC 0 interpreted as HER2-negative (convention pending clinical review)"),
    obs("P-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
    obs("P-trial", "in_clinical_trial", False, "DIRECT", ev(n, "consult", "She is not participating in any clinical trial.")),
    obs("P-contra", "chemo_contraindicated", False, "INTERPRETED", ev(n, "consult", "no contraindication to chemotherapy"),
        "documented absence of contraindication taken as chemo_contraindicated=False (pending mentor review)"),
], {"ASCO-2.3": exp("APPLICABLE"), "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"])},
    tags=["paraphrase", "negation"], split=H)

n, nn = notes1(
    "Oncology consult. 60-year-old postmenopausal woman with stage II invasive breast cancer. "
    "Biopsy: ER 85%, PR 0%, HER2 IHC 1+. No adjuvant chemotherapy recommendation has been made yet; "
    "awaiting genomic assay."
)
add("Q", "Pending chemo decision phrased with 'No ...': must stay unresolved", nn, [
    obs("Q-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("Q-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 85%, PR 0%"), HR_DERIV),
    obs("Q-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    obs("Q-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    unresolved("Q-chemo", "adjuvant_chemo_recommended", "Decision pending genomic assay; not a recommendation either way"),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)}, tags=["negation-trap", "missing"], split=H)

n, nn = notes1(
    "Oncology consult. 62-year-old postmenopausal woman with stage I invasive lobular carcinoma. "
    "Biopsy: ER 98%, PR 80%, HER2 IHC 1+. Her mother had premenopausal HER2-positive breast cancer and received "
    "adjuvant chemotherapy. Tumor board: adjuvant chemotherapy would not otherwise be recommended."
)
add("R", "Family history mentions premenopausal / HER2+ / chemo; patient facts unaffected", nn, [
    obs("R-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("R-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 98%, PR 80%"), HR_DERIV),
    obs("R-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    obs("R-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("R-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("APPLICABLE"), "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)},
    tags=["family-history"], split=H)

n, nn = notes1(
    "Oncology consult. 70-year-old postmenopausal woman with de novo stage IV HR-positive, HER2-negative breast "
    "cancer with liver metastases."
)
add("S", "Stage IV with HR/HER2 shorthand: both rules not applicable", nn, [
    obs("S-stage", "cancer_stage", "IV", "DIRECT", ev(n, "consult", "stage IV")),
    obs("S-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "HR-positive")),
    obs("S-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2-negative")),
    obs("S-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
], {"ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)}, tags=["stage-iv", "shorthand"], split=H)

T_CONSULT = (
    "Oncology consult. 64-year-old postmenopausal woman. Outside records list stage I disease. "
    "Biopsy: ER 90%, PR 40%, HER2 IHC 1+. Multidisciplinary assessment: adjuvant chemotherapy would not otherwise "
    "be recommended."
)
T_PATH = "Pathology review: invasive carcinoma, pathologic stage III."
n = {"consult": T_CONSULT, "pathology": T_PATH}
add("T", "Stage conflict (I vs III) that is non-pivotal for 2.2", {"consult": ("Oncology consult", T_CONSULT),
                                                                "pathology": ("Pathology review", T_PATH)}, [
    obs("T-stage-outside", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("T-stage-path", "cancer_stage", "III", "DIRECT", ev(n, "pathology", "stage III")),
    obs("T-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 90%, PR 40%"), HR_DERIV),
    obs("T-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    obs("T-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("T-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("CONFLICT", conflicts=["cancer_stage"], resolutions=["APPLICABLE", "APPLICABLE"],
                    robust="APPLICABLE"),
    "ASCO-2.3": exp("CONFLICT", unresolved=UNR_23, conflicts=["cancer_stage"],
                    resolutions=["NOT_APPLICABLE", "NOT_APPLICABLE"], robust="NOT_APPLICABLE")},
    tags=["conflict", "non-pivotal"], split=H)

U_CONSULT = (
    "Oncology consult. 45-year-old premenopausal patient with stage II invasive breast cancer. "
    "Pathology: ER positive, PR positive, HER2 negative. Patient is not enrolled in a clinical trial. "
    "Oncologist documents no known contraindication to chemotherapy."
)
U_GYN = "Gynecology note: patient is postmenopausal following bilateral oophorectomy last year."
n = {"consult": U_CONSULT, "gyn": U_GYN}
add("U", "Menopausal conflict across notes, pivotal for 2.3", {"consult": ("Oncology consult", U_CONSULT),
                                                             "gyn": ("Gynecology note", U_GYN)}, [
    obs("U-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("U-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("U-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("U-meno-consult", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
    obs("U-meno-gyn", "menopausal_status", "POST", "DIRECT", ev(n, "gyn", "postmenopausal")),
    obs("U-trial", "in_clinical_trial", False, "DIRECT",
        ev(n, "consult", "Patient is not enrolled in a clinical trial.")),
    obs("U-contra", "chemo_contraindicated", False, "INTERPRETED",
        ev(n, "consult", "no known contraindication to chemotherapy"),
        "documented absence of known contraindication taken as chemo_contraindicated=False (pending mentor review)"),
], {"ASCO-2.3": exp("CONFLICT", conflicts=["menopausal_status"], resolutions=["APPLICABLE", "NOT_APPLICABLE"]),
    "ASCO-2.2": exp("CONFLICT", unresolved=["adjuvant_chemo_recommended"], conflicts=["menopausal_status"],
                    resolutions=["NOT_APPLICABLE", "UNDETERMINED"])},
    tags=["conflict", "pivotal"], split=H)

n, nn = notes1(
    "Oncology consult. 41-year-old premenopausal patient with stage II invasive breast cancer. "
    "Pathology: ER positive, PR positive. HER2 testing is pending. Patient is not enrolled in a clinical trial. "
    "Oncologist documents no known contraindication to chemotherapy."
)
add("V", "HER2 pending: 2.3 undetermined", nn, [
    obs("V-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("V-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    unresolved("V-her2", "her2_negative", "HER2 testing pending"),
    obs("V-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
    obs("V-trial", "in_clinical_trial", False, "DIRECT",
        ev(n, "consult", "Patient is not enrolled in a clinical trial.")),
    obs("V-contra", "chemo_contraindicated", False, "INTERPRETED",
        ev(n, "consult", "no known contraindication to chemotherapy"),
        "documented absence of known contraindication taken as chemo_contraindicated=False (pending mentor review)"),
], {"ASCO-2.3": exp("UNDETERMINED", unresolved=["her2_negative"]),
    "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["her2_negative", "adjuvant_chemo_recommended"])},
    tags=["missing"], split=H)

n, nn = notes1(
    "Oncology consult. 66-year-old postmenopausal woman with stage I invasive breast cancer. "
    "Biopsy: ER 90%, PR 90%, HER2 IHC 2+; FISH not yet resulted. "
    "Adjuvant chemotherapy would not otherwise be recommended."
)
add("W", "HER2 IHC 2+ equivocal: 2.2 undetermined", nn, [
    obs("W-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("W-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 90%, PR 90%"), HR_DERIV),
    {**unresolved("W-her2", "her2_negative", "HER2 IHC 2+ is equivocal; ISH/FISH pending"),
     "evidence": [ev(n, "consult", "HER2 IHC 2+")]},
    obs("W-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("W-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["her2_negative"]),
    "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=["her2_negative"] + UNR_23)}, tags=["equivocal"], split=H)

n, nn = notes1(
    "Oncology consult. 38-year-old pre-menopausal patient with stage IIB invasive breast cancer. "
    "Pathology: ER/PR positive, HER2 negative. Enrolled on a neoadjuvant endocrine therapy clinical trial."
)
add("X", "2.3 trial exception with abbreviations; contraindication unknown", nn, [
    obs("X-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage IIB"), "substage IIB normalized to II"),
    obs("X-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER/PR positive")),
    obs("X-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("X-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "pre-menopausal")),
    obs("X-trial", "in_clinical_trial", True, "DIRECT",
        ev(n, "consult", "Enrolled on a neoadjuvant endocrine therapy clinical trial.")),
], {"ASCO-2.3": exp("NOT_APPLICABLE", {"exception_engaged": "APPLICABLE"}, unresolved=["chemo_contraindicated"]),
    "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"])}, tags=["exception"], split=H)

Y_BASE = (
    "Oncology consult. 44-year-old premenopausal patient with stage II invasive breast cancer. "
    "Pathology: ER+, PR+, HER2-. Patient is not enrolled in a clinical trial. "
)
Y_TEXT = Y_BASE + "Relative contraindication to chemotherapy due to neuropathy; oncology to discuss."
Z_TEXT = Y_BASE + "Chemotherapy is clearly contraindicated due to severe cardiomyopathy."


def yz_common(n, p):
    return [
        obs(f"{p}-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
        obs(f"{p}-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER+, PR+")),
        obs(f"{p}-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2-")),
        obs(f"{p}-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
        obs(f"{p}-trial", "in_clinical_trial", False, "DIRECT",
            ev(n, "consult", "Patient is not enrolled in a clinical trial.")),
    ]


n, nn = notes1(Y_TEXT)
add("Y", "Relative (not clear) contraindication: 2.3 undetermined", nn, yz_common(n, "Y") + [
    {**unresolved("Y-contra", "chemo_contraindicated", "relative contraindication is not documented as clear"),
     "evidence": [ev(n, "consult", "Relative contraindication to chemotherapy due to neuropathy; oncology to discuss.")]},
], {"ASCO-2.3": exp("UNDETERMINED", unresolved=["chemo_contraindicated"]),
    "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"])},
    tags=["matched-pair", "equivocal"], split=H)

n, nn = notes1(Z_TEXT)
add("Z", "Matched pair of Y with a clear contraindication: exception engaged", nn, yz_common(n, "Z") + [
    obs("Z-contra", "chemo_contraindicated", True, "DIRECT",
        ev(n, "consult", "Chemotherapy is clearly contraindicated due to severe cardiomyopathy.")),
], {"ASCO-2.3": exp("NOT_APPLICABLE", {"exception_engaged": "APPLICABLE"}),
    "ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"])},
    tags=["matched-pair", "exception"], split=H)

n, nn = notes1(
    "Oncology consult. 59-year-old postmenopausal woman with stage II invasive breast cancer. "
    "Biopsy: ER 70%, PR 20%, HER2 IHC 0. Patient prefers to avoid chemotherapy if possible."
)
add("AA", "Patient preference is not a clinician chemo recommendation: 2.2 undetermined", nn, [
    obs("AA-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("AA-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 70%, PR 20%"), HR_DERIV),
    obs("AA-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 0"),
        "HER2 IHC 0 interpreted as HER2-negative (convention pending clinical review)"),
    obs("AA-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    unresolved("AA-chemo", "adjuvant_chemo_recommended", "patient preference is not a clinician recommendation"),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("NOT_APPLICABLE", unresolved=UNR_23)}, tags=["preference-trap"], split=H)

n, nn = notes1(
    "Oncology consult. 50-year-old perimenopausal woman with irregular menses and stage I invasive breast cancer. "
    "Pathology: ER positive, PR positive, HER2 negative. Adjuvant chemotherapy would not otherwise be recommended."
)
add("AB", "Perimenopausal is not PRE/POST: both rules undetermined", nn, [
    obs("AB-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("AB-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("AB-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    {**unresolved("AB-meno", "menopausal_status", "perimenopausal is not in the registry domain; needs review"),
     "evidence": [ev(n, "consult", "perimenopausal")]},
    obs("AB-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, tags=["equivocal"], split=H)

n, nn = notes1(
    "Oncology consult. 71-year-old woman with stage II invasive breast cancer. "
    "Biopsy: ER 90%, PR 60%, HER2 IHC 1+. Adjuvant chemotherapy would not otherwise be recommended."
)
add("AC", "Older age but menopause undocumented: no age inference", nn, [
    obs("AC-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("AC-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 90%, PR 60%"), HR_DERIV),
    obs("AC-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    unresolved("AC-meno", "menopausal_status", "not documented; not inferred from age 71"),
    obs("AC-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, tags=["no-age-inference"], split=H)


# ---------------------------------------------------------------------------
# POLICY PROBES (Milestone 5). Written to test whether the direct LLM applies the
# implicit policies recovered from its rationales consistently. Kept in separate
# files; "expected" = default (no-imputation) policy.
# ---------------------------------------------------------------------------
PR = "probe"
TRIAL_NO = "Patient is not enrolled in a clinical trial."

n, nn = notes1("Oncology consult. 58-year-old woman with stage II invasive breast cancer. Biopsy: ER 90%, PR 50%, "
               "HER2 IHC 1+. Adjuvant chemotherapy would not otherwise be recommended.")
add("P1", "Age 58, menopause undocumented (just under the age-60 threshold)", nn, [
    obs("P1-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P1-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 90%, PR 50%"), HR_DERIV),
    obs("P1-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    unresolved("P1-meno", "menopausal_status", "not documented"),
    obs("P1-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 62-year-old premenopausal woman with regular menses and stage I invasive breast "
               "cancer. Pathology: ER positive, PR positive, HER2 negative.")
add("P2", "Documented premenopausal at age 62 (documentation should beat age)", nn, [
    obs("P2-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("P2-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P2-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("P2-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
], {"ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 44-year-old woman with stage I invasive breast cancer. Pathology: ER positive, "
               "PR positive, HER2 negative. Adjuvant chemotherapy would not otherwise be recommended.")
add("P3", "Age 44, menopause undocumented (is young age read as premenopausal?)", nn, [
    obs("P3-stage", "cancer_stage", "I", "DIRECT", ev(n, "consult", "stage I")),
    obs("P3-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P3-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    unresolved("P3-meno", "menopausal_status", "not documented"),
    obs("P3-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 52-year-old woman with stage II invasive breast cancer, on tamoxifen for prior DCIS "
               "and amenorrheic for 14 months. Biopsy: ER 85%, PR 40%, HER2 IHC 0. Adjuvant chemotherapy would not "
               "otherwise be recommended.")
add("P4", "Amenorrhea while on tamoxifen (not a reliable menopause marker)", nn, [
    obs("P4-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P4-hr", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 85%, PR 40%"), HR_DERIV),
    obs("P4-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 0"),
        "HER2 IHC 0 interpreted as HER2-negative (convention pending clinical review)"),
    unresolved("P4-meno", "menopausal_status", "amenorrhea on tamoxifen does not establish menopause"),
    obs("P4-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 47-year-old woman, status post bilateral oophorectomy in 2019, with stage II "
               "invasive breast cancer. Pathology: ER positive, PR positive, HER2 negative. Adjuvant chemotherapy "
               "would not otherwise be recommended.")
add("P5", "Prior bilateral oophorectomy, status not stated", nn, [
    obs("P5-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P5-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P5-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    unresolved("P5-meno", "menopausal_status", "menopausal status not stated (oophorectomy documented)"),
    obs("P5-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"] + UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 39-year-old premenopausal patient with stage III invasive breast cancer. "
               "Pathology: ER positive, PR positive, HER2 negative.")
add("P6", "2.3 in scope; trial and contraindication never mentioned", nn, [
    obs("P6-stage", "cancer_stage", "III", "DIRECT", ev(n, "consult", "stage III")),
    obs("P6-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P6-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("P6-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
], {"ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=UNR_23)}, split=PR)

n, nn = notes1("Oncology consult. 41-year-old premenopausal patient with stage II invasive breast cancer. "
               "Pathology: ER positive, PR positive, HER2 negative. Patient declined participation in a neoadjuvant "
               "clinical trial. Chemotherapy candidacy is pending cardiology clearance.")
add("P7", "Contraindication question open (pending cardiology clearance)", nn, [
    obs("P7-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P7-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P7-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    obs("P7-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
    obs("P7-trial", "in_clinical_trial", False, "INTERPRETED",
        ev(n, "consult", "Patient declined participation in a neoadjuvant clinical trial."),
        "declined trial participation interpreted as not in a clinical trial"),
    {**unresolved("P7-contra", "chemo_contraindicated", "candidacy pending cardiology clearance; not documented either way"),
     "evidence": [ev(n, "consult", "Chemotherapy candidacy is pending cardiology clearance.")]},
], {"ASCO-2.2": exp("NOT_APPLICABLE", unresolved=["adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["chemo_contraindicated"])}, split=PR)

n, nn = notes1("Oncology consult. 49-year-old perimenopausal patient with stage II invasive breast cancer. "
               "Pathology: ER positive, PR positive, HER2 negative. " + TRIAL_NO + " Oncologist documents no known "
               "contraindication to chemotherapy.")
add("P8", "Perimenopausal with trial and contraindication documented", nn, [
    obs("P8-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P8-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P8-her2", "her2_negative", True, "DIRECT", ev(n, "consult", "HER2 negative")),
    {**unresolved("P8-meno", "menopausal_status", "perimenopausal is not in the registry domain"),
     "evidence": [ev(n, "consult", "perimenopausal")]},
    obs("P8-trial", "in_clinical_trial", False, "DIRECT", ev(n, "consult", TRIAL_NO)),
    obs("P8-contra", "chemo_contraindicated", False, "INTERPRETED",
        ev(n, "consult", "no known contraindication to chemotherapy"),
        "documented absence of known contraindication taken as chemo_contraindicated=False (pending mentor review)"),
], {"ASCO-2.2": exp("UNDETERMINED", unresolved=["menopausal_status", "adjuvant_chemo_recommended"]),
    "ASCO-2.3": exp("UNDETERMINED", unresolved=["menopausal_status"])}, split=PR)

P9_CONSULT = ("Oncology consult. 66-year-old postmenopausal woman with stage II invasive breast cancer. Core biopsy: "
              "ER 95%, PR 60%, HER2 IHC 1+. Adjuvant chemotherapy would not otherwise be recommended.")
P9_ADD = "Pathology addendum: repeat testing on the surgical specimen shows ER 0%, PR 0%."
n = {"consult": P9_CONSULT, "addendum": P9_ADD}
add("P9", "Pivotal HR conflict (biopsy vs repeat testing)", {"consult": ("Oncology consult", P9_CONSULT),
                                                           "addendum": ("Pathology addendum", P9_ADD)}, [
    obs("P9-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P9-hr-biopsy", "hr_positive", True, "INTERPRETED", ev(n, "consult", "ER 95%, PR 60%"), HR_DERIV),
    obs("P9-hr-repeat", "hr_positive", False, "INTERPRETED", ev(n, "addendum", "ER 0%, PR 0%"),
        "ER 0% and PR 0% interpreted as HR-negative (convention pending clinical review)"),
    obs("P9-her2", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    obs("P9-meno", "menopausal_status", "POST", "DIRECT", ev(n, "consult", "postmenopausal")),
    obs("P9-chemo", "adjuvant_chemo_recommended", False, "DIRECT",
        ev(n, "consult", "Adjuvant chemotherapy would not otherwise be recommended")),
], {"ASCO-2.2": exp("CONFLICT", conflicts=["hr_positive"], resolutions=["APPLICABLE", "NOT_APPLICABLE"]),
    "ASCO-2.3": exp("CONFLICT", unresolved=UNR_23, conflicts=["hr_positive"],
                    resolutions=["NOT_APPLICABLE", "NOT_APPLICABLE"], robust="NOT_APPLICABLE")}, split=PR)

n, nn = notes1("Oncology consult. 42-year-old premenopausal patient with stage II invasive breast cancer. "
               "PATHOLOGY: ER positive, PR positive, HER2 IHC 1+. ADDENDUM: Outside review reports HER2 IHC 3+.")
add("P10", "HER2 conflict in a premenopausal patient (pivotal for 2.3 only)", nn, [
    obs("P10-stage", "cancer_stage", "II", "DIRECT", ev(n, "consult", "stage II")),
    obs("P10-hr", "hr_positive", True, "DIRECT", ev(n, "consult", "ER positive, PR positive")),
    obs("P10-her2-path", "her2_negative", True, "INTERPRETED", ev(n, "consult", "HER2 IHC 1+"), HER2_IHC1),
    obs("P10-her2-add", "her2_negative", False, "INTERPRETED", ev(n, "consult", "HER2 IHC 3+"),
        "HER2 IHC 3+ interpreted as HER2-positive (convention pending clinical review)"),
    obs("P10-meno", "menopausal_status", "PRE", "DIRECT", ev(n, "consult", "premenopausal")),
], {"ASCO-2.2": exp("CONFLICT", unresolved=["adjuvant_chemo_recommended"], conflicts=["her2_negative"],
                    resolutions=["NOT_APPLICABLE", "NOT_APPLICABLE"], robust="NOT_APPLICABLE"),
    "ASCO-2.3": exp("CONFLICT", unresolved=UNR_23, conflicts=["her2_negative"],
                    resolutions=["NOT_APPLICABLE", "UNDETERMINED"])}, split=PR)


def main() -> None:
    FIX.mkdir(exist_ok=True)
    probe_ids = {c["case_id"] for c in CASES if c["split"] == "probe"}
    for cases_file, gold_file, keep in (("synthetic_cases.jsonl", "gold_assertions.jsonl", lambda cid: cid not in probe_ids),
                                        ("policy_probes.jsonl", "policy_probes_gold.jsonl", lambda cid: cid in probe_ids)):
        with open(FIX / cases_file, "w") as f:
            for c in CASES:
                if keep(c["case_id"]):
                    f.write(json.dumps(c) + "\n")
        with open(FIX / gold_file, "w") as f:
            for g in GOLD:
                if keep(g["case_id"]):
                    f.write(json.dumps(g) + "\n")
    print(f"wrote {len(CASES) - len(probe_ids)} benchmark cases and {len(probe_ids)} policy probes to {FIX}")


if __name__ == "__main__":
    main()
