"""Manually curated formalizations of ASCO Recommendations 2.2 and 2.3.

STATUS: PROVISIONAL. The statement texts below are *paraphrases* taken from the
project spec/handoff. They are NOT verbatim quotations of the guideline and
have not been compared against the official ASCO wording
(``verbatim_verified=False``). Clinical semantics require mentor/clinician review.

Each rule exposes:
* named **conditions** (reported individually in the trace),
* named **claims** (subclaims built from conditions, each decided three-way),
* one **primary claim** whose status is the rule's headline status,
* declarative **interpretations** chosen by claim outcomes, so the meaning of
  e.g. a 2.3 exception is never compressed into "treatment recommended".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from . import formula as F
from .formula import Eq, In, Ref, all_of, any_of
from .models import REVIEW_STATUS_PROVISIONAL, DecisionStatus, Modality
from .registry import DEFAULT_REGISTRY, PredicateRegistry

GUIDELINE = "ASCO Living Breast Cancer Guideline"
SOURCE_VERSION = "ASCO 2026.1.0"
DOI = "10.1200/JCO-26-02034"
SOURCE_URL = "https://ascopubs.org/doi/10.1200/JCO-26-02034"


@dataclass(frozen=True)
class SourceRef:
    guideline: str
    version: str
    doi: str
    url: str
    location: str  # e.g. "Table 6, Clinical Question 2, Recommendation 2.2"
    paraphrase: str
    verbatim_text: str | None = None
    verbatim_verified: bool = False

    def to_dict(self) -> dict:
        return {
            "guideline": self.guideline,
            "version": self.version,
            "doi": self.doi,
            "url": self.url,
            "location": self.location,
            "paraphrase": self.paraphrase,
            "paraphrase_is_not_a_quotation": True,
            "verbatim_text": self.verbatim_text,
            "verbatim_verified": self.verbatim_verified,
        }


@dataclass(frozen=True)
class Condition:
    id: str
    description: str
    formula: F.Formula


@dataclass(frozen=True)
class Claim:
    id: str
    description: str
    formula: F.Formula


PRIMARY = "__primary__"  # alias usable in Interpretation.when for the rule's primary claim


@dataclass(frozen=True)
class Interpretation:
    """Text used when every ``when`` claim has the given status (first match wins)."""

    when: Mapping[str, DecisionStatus]
    text: str


@dataclass(frozen=True)
class Rule:
    rule_id: str
    title: str
    source: SourceRef
    modality: Modality
    conditions: tuple[Condition, ...]
    claims: tuple[Claim, ...]
    primary_claim: str
    interpretations: tuple[Interpretation, ...]
    related_context: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()
    review_status: str = REVIEW_STATUS_PROVISIONAL
    _cond_map: dict = field(default_factory=dict, compare=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_cond_map", {c.id: c.formula for c in self.conditions})

    @property
    def condition_formulas(self) -> dict[str, F.Formula]:
        return dict(self._cond_map)

    def claim(self, claim_id: str) -> Claim:
        for c in self.claims:
            if c.id == claim_id:
                return c
        raise KeyError(claim_id)

    def predicates(self) -> tuple[str, ...]:
        out: list[str] = []
        for c in self.claims:
            for p in F.predicates_in(c.formula, self._cond_map):
                if p not in out:
                    out.append(p)
        return tuple(out)

    def validate(self, registry: PredicateRegistry = DEFAULT_REGISTRY) -> None:
        ids = [c.id for c in self.conditions] + [c.id for c in self.claims]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{self.rule_id}: duplicate condition/claim IDs")
        for c in self.conditions:
            if any(isinstance(x, Ref) for x in _walk(c.formula)):
                raise ValueError(f"{self.rule_id}: condition {c.id} must not reference other conditions")
            F.validate(c.formula, registry)
        for c in self.claims:
            F.validate(c.formula, registry, self._cond_map)
        self.claim(self.primary_claim)
        claim_ids = {c.id for c in self.claims} | {PRIMARY}
        for interp in self.interpretations:
            unknown = set(interp.when) - claim_ids
            if unknown:
                raise ValueError(f"{self.rule_id}: interpretation refers to unknown claims {unknown}")


def _walk(f: F.Formula):
    yield f
    if isinstance(f, (F.And, F.Or)):
        for a in f.args:
            yield from _walk(a)
    elif isinstance(f, F.Not):
        yield from _walk(f.arg)


A, NA, U, INC, CON = (
    DecisionStatus.APPLICABLE,
    DecisionStatus.NOT_APPLICABLE,
    DecisionStatus.UNDETERMINED,
    DecisionStatus.INCONSISTENT,
    DecisionStatus.CONFLICT,
)

_COMMON_FALLBACKS = (
    Interpretation(
        {PRIMARY: CON},
        "Contradictory patient evidence on a relevant predicate was found. No determination is made; "
        "both sources are shown and need human review.",
    ),
    Interpretation(
        {PRIMARY: INC},
        "The patient assertions are jointly inconsistent at the solver level. No determination is made.",
    ),
)

_STAGE_I_III = Condition("stage_I_to_III", "Stage I-III breast cancer", In("cancer_stage", ("I", "II", "III")))
_HR_POS = Condition("hr_positive", "HR-positive disease", Eq("hr_positive", True))
_HER2_NEG = Condition("her2_negative", "HER2-negative disease", Eq("her2_negative", True))


# ---------------------------------------------------------------------------
# ASCO 2.2
# ---------------------------------------------------------------------------

ASCO_2_2 = Rule(
    rule_id="ASCO-2.2",
    title="Neoadjuvant endocrine therapy for postmenopausal HR+/HER2- patients (permissive)",
    source=SourceRef(
        guideline=GUIDELINE,
        version=SOURCE_VERSION,
        doi=DOI,
        url=SOURCE_URL,
        location="Table 6, Clinical Question 2, Recommendation 2.2",
        paraphrase=(
            "For postmenopausal patients with stage I-III HR-positive, HER2-negative breast cancer for whom "
            "adjuvant chemotherapy would not otherwise be recommended, neoadjuvant endocrine therapy may be offered."
        ),
    ),
    modality=Modality.MAY_OFFER,
    conditions=(
        Condition("postmenopausal", "Documented postmenopausal status", Eq("menopausal_status", "POST")),
        _STAGE_I_III,
        _HR_POS,
        _HER2_NEG,
        Condition(
            "adjuvant_chemo_not_otherwise_recommended",
            "Documented clinician judgment that adjuvant chemotherapy would not otherwise be recommended",
            Eq("adjuvant_chemo_recommended", False),
        ),
    ),
    claims=(
        Claim(
            "population_scope",
            "Patient is in the 2.2 population (postmenopausal, stage I-III, HR+, HER2-)",
            all_of(Ref("postmenopausal"), Ref("stage_I_to_III"), Ref("hr_positive"), Ref("her2_negative")),
        ),
        Claim(
            "statement_applies",
            "The 2.2 permissive statement applies (population scope AND chemotherapy not otherwise recommended)",
            all_of(
                Ref("postmenopausal"),
                Ref("stage_I_to_III"),
                Ref("hr_positive"),
                Ref("her2_negative"),
                Ref("adjuvant_chemo_not_otherwise_recommended"),
            ),
        ),
    ),
    primary_claim="statement_applies",
    interpretations=(
        Interpretation(
            {"statement_applies": A},
            "ASCO 2.2 applies to this synthetic record: per the (paraphrased) guideline, neoadjuvant endocrine "
            "therapy MAY be offered. This is permissive, not a mandate, and not a patient-specific treatment "
            "recommendation.",
        ),
        Interpretation(
            {"statement_applies": NA, "population_scope": A},
            "ASCO 2.2 does not apply: the patient is in the 2.2 population, but the documented assessment does not "
            "satisfy 'adjuvant chemotherapy would not otherwise be recommended'. Recommendation 2.1 is related "
            "context but is NOT evaluated by this prototype.",
        ),
        Interpretation(
            {"statement_applies": NA},
            "ASCO 2.2 does not apply: at least one documented fact places the patient outside its conditions.",
        ),
        Interpretation(
            {"statement_applies": U},
            "Undetermined: the documented facts neither establish nor rule out ASCO 2.2. See unresolved predicates.",
        ),
        *_COMMON_FALLBACKS,
    ),
    related_context=(
        "ASCO 2.1 (neoadjuvant chemotherapy when adjuvant chemotherapy would otherwise be recommended) - "
        "related context only; not formalized or evaluated in v1.",
        "ASCO 1.1-1.2 (reasons for neoadjuvant therapy, relevant clinical considerations) - not formalized in v1.",
    ),
    open_questions=(
        "Verify paraphrase against the exact official ASCO 2026.1.0 wording.",
        "Confirm ER/PR and HER2 assay-to-status conventions used in gold assertions.",
        "Confirm that 'adjuvant chemotherapy would not otherwise be recommended' should be an external, "
        "documented clinician judgment rather than derived from tumor features.",
    ),
)


# ---------------------------------------------------------------------------
# ASCO 2.3
# ---------------------------------------------------------------------------

ASCO_2_3 = Rule(
    rule_id="ASCO-2.3",
    title="Neoadjuvant endocrine therapy for premenopausal HR+/HER2- patients (qualified recommendation against routine use)",
    source=SourceRef(
        guideline=GUIDELINE,
        version=SOURCE_VERSION,
        doi=DOI,
        url=SOURCE_URL,
        location="Table 6, Clinical Question 2, Recommendation 2.3",
        paraphrase=(
            "For premenopausal patients with stage I-III HR-positive, HER2-negative breast cancer, neoadjuvant "
            "endocrine therapy should not routinely be offered outside of a clinical trial unless chemotherapy is "
            "clearly contraindicated."
        ),
    ),
    modality=Modality.SHOULD_NOT_ROUTINELY_OFFER,
    conditions=(
        Condition("premenopausal", "Documented premenopausal status", Eq("menopausal_status", "PRE")),
        _STAGE_I_III,
        _HR_POS,
        _HER2_NEG,
        Condition("outside_clinical_trial", "Documented as not in a clinical trial", Eq("in_clinical_trial", False)),
        Condition(
            "no_clear_chemo_contraindication",
            "Documented absence of a clear chemotherapy contraindication",
            Eq("chemo_contraindicated", False),
        ),
    ),
    claims=(
        Claim(
            "population_scope",
            "Patient is in the 2.3 population (premenopausal, stage I-III, HR+, HER2-)",
            all_of(Ref("premenopausal"), Ref("stage_I_to_III"), Ref("hr_positive"), Ref("her2_negative")),
        ),
        Claim(
            "routine_non_offer_condition",
            "Neither qualification is engaged (outside a clinical trial AND no clear chemotherapy contraindication)",
            all_of(Ref("outside_clinical_trial"), Ref("no_clear_chemo_contraindication")),
        ),
        Claim(
            "statement_applies",
            "The 2.3 routine non-offer statement applies (population scope AND routine non-offer condition)",
            all_of(
                Ref("premenopausal"),
                Ref("stage_I_to_III"),
                Ref("hr_positive"),
                Ref("her2_negative"),
                Ref("outside_clinical_trial"),
                Ref("no_clear_chemo_contraindication"),
            ),
        ),
        Claim(
            "exception_engaged",
            "In scope AND a qualification is engaged (clinical trial OR clear chemotherapy contraindication). "
            "PENDING MENTOR REVIEW: does not imply a positive recommendation.",
            all_of(
                Ref("premenopausal"),
                Ref("stage_I_to_III"),
                Ref("hr_positive"),
                Ref("her2_negative"),
                any_of(Eq("in_clinical_trial", True), Eq("chemo_contraindicated", True)),
            ),
        ),
    ),
    primary_claim="statement_applies",
    interpretations=(
        Interpretation(
            {"statement_applies": A},
            "The ASCO 2.3 routine non-offer statement applies to this synthetic record: per the (paraphrased) "
            "guideline, neoadjuvant endocrine therapy should NOT ROUTINELY be offered outside a clinical trial. "
            "This is a qualified recommendation against routine use, not a prohibition and not a patient-specific "
            "treatment decision.",
        ),
        Interpretation(
            {"statement_applies": NA, "exception_engaged": A},
            "The ASCO 2.3 routine non-offer statement is NOT established: the patient is in the 2.3 population, but "
            "an exception clause (clinical trial and/or clear chemotherapy contraindication) is engaged. This does "
            "NOT mean the guideline positively recommends neoadjuvant endocrine therapy; the scope of the exception "
            "is pending mentor review.",
        ),
        Interpretation(
            {"statement_applies": NA, "population_scope": NA},
            "ASCO 2.3 does not apply: at least one documented fact places the patient outside the 2.3 population.",
        ),
        Interpretation(
            {"statement_applies": NA},
            "The ASCO 2.3 routine non-offer statement is not established for this record.",
        ),
        Interpretation(
            {"statement_applies": U, "population_scope": A},
            "Undetermined: the patient is in the 2.3 population, but whether an exception clause (clinical trial / "
            "clear chemotherapy contraindication) is engaged is not documented. See unresolved predicates.",
        ),
        Interpretation(
            {"statement_applies": U},
            "Undetermined: the documented facts neither establish nor rule out the 2.3 routine non-offer statement.",
        ),
        *_COMMON_FALLBACKS,
    ),
    related_context=("ASCO 2.2 (postmenopausal counterpart; permissive 'may be offered').",),
    open_questions=(
        "Verify paraphrase against the exact official ASCO 2026.1.0 wording.",
        "Confirm exact semantics of the clinical-trial / chemotherapy-contraindication exception: is it a "
        "carve-out from the routine non-offer statement only (current modeling) or something stronger?",
        "Should 'no known contraindication' be accepted as evidence that chemo_contraindicated = False?",
        "Is 'outside a clinical trial' about current enrollment, or about whether a trial is available/offered?",
    ),
)


RULES: dict[str, Rule] = {r.rule_id: r for r in (ASCO_2_2, ASCO_2_3)}

for _r in RULES.values():
    _r.validate()


def get_rule(rule_id: str) -> Rule:
    try:
        return RULES[rule_id]
    except KeyError:
        raise KeyError(f"unknown rule {rule_id!r}; available: {sorted(RULES)}") from None
