"""Shared predicate registry (initial proposal from the implementation handoff, §3).

Both the guideline formalization and patient extraction use these IDs.
Domains contain clinical values only; there is deliberately no ``UNKNOWN``.
"""

from __future__ import annotations

from .models import Predicate, PredicateType

STAGES = ("I", "II", "III", "IV")
MENOPAUSAL_STATUSES = ("PRE", "POST")

PREDICATES: tuple[Predicate, ...] = (
    Predicate(
        id="cancer_stage",
        type=PredicateType.ENUM,
        domain=STAGES,
        definition="Overall breast cancer stage group (substages such as IIA normalize to II).",
        caveats="Must be explicitly documented; never inferred from age or other demographics.",
        extraction_guidance="Look for an explicit stage statement for the patient's own cancer.",
    ),
    Predicate(
        id="hr_positive",
        type=PredicateType.BOOL,
        definition="Hormone-receptor-positive disease (ER and/or PR positive).",
        caveats="Mapping ER/PR assay percentages to HR status needs a clinically reviewed convention.",
        extraction_guidance="Use ER/PR results for the patient's tumor; record the assay text as evidence.",
    ),
    Predicate(
        id="her2_negative",
        type=PredicateType.BOOL,
        definition="HER2-negative disease.",
        caveats="Interpretation of IHC/ISH results needs a clinically reviewed convention.",
        extraction_guidance="Use HER2 IHC/ISH results for the patient's tumor, not family history.",
    ),
    Predicate(
        id="menopausal_status",
        type=PredicateType.ENUM,
        domain=MENOPAUSAL_STATUSES,
        definition="Documented menopausal status of the patient.",
        caveats="Never inferred from age alone; no default category when undocumented.",
        extraction_guidance="Use an explicit statement of the patient's menopausal status.",
    ),
    Predicate(
        id="adjuvant_chemo_recommended",
        type=PredicateType.BOOL,
        definition="Documented clinician judgment that adjuvant chemotherapy would otherwise be recommended.",
        caveats=(
            "External clinician judgment in v1; NOT derived from stage or receptor data. "
            "Absence of a chemotherapy recommendation is not evidence that it is not recommended."
        ),
        extraction_guidance="Requires an explicit oncology assessment statement.",
    ),
    Predicate(
        id="in_clinical_trial",
        type=PredicateType.BOOL,
        definition="Patient is enrolled in / being treated within a clinical trial.",
        extraction_guidance="Requires explicit documentation of trial enrollment status.",
    ),
    Predicate(
        id="chemo_contraindicated",
        type=PredicateType.BOOL,
        definition="A clear contraindication to chemotherapy is specifically documented.",
        caveats="Not mere uncertainty, hesitancy, or patient preference.",
        extraction_guidance="Requires explicit clinician documentation either way.",
    ),
)


class PredicateRegistry:
    def __init__(self, predicates: tuple[Predicate, ...] = PREDICATES):
        self._by_id = {p.id: p for p in predicates}
        if len(self._by_id) != len(predicates):
            raise ValueError("duplicate predicate IDs in registry")

    def __getitem__(self, pid: str) -> Predicate:
        try:
            return self._by_id[pid]
        except KeyError:
            raise KeyError(f"unknown predicate ID {pid!r}") from None

    def __contains__(self, pid: str) -> bool:
        return pid in self._by_id

    def __iter__(self):
        return iter(self._by_id.values())

    def ids(self) -> tuple[str, ...]:
        return tuple(self._by_id)


DEFAULT_REGISTRY = PredicateRegistry()
