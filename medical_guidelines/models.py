"""Typed data model: predicates, patient assertions, evidence, decisions.

Design notes
------------
* Every patient assertion references a predicate ID from the shared registry
  (``registry.py``). There is no second, patient-side vocabulary.
* "Unknown" is never a clinical value. Missing knowledge is represented by the
  *absence* of a grounded fact (the SMT variable stays unconstrained), with
  ``UNRESOLVED`` carried as metadata only.
* ``CONFLICT`` is a *derived* status: input assertions are ``OBSERVED``,
  ``IMPUTED`` or ``UNRESOLVED``; the grounding layer marks a predicate as
  conflicted when observed assertions disagree. Both sides are preserved.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

REVIEW_STATUS_PROVISIONAL = "PROVISIONAL_PENDING_CLINICAL_VALIDATION"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------------------
# Predicate registry
# ---------------------------------------------------------------------------


class PredicateType(str, Enum):
    BOOL = "BOOL"
    ENUM = "ENUM"


class Predicate(_Strict):
    id: str
    type: PredicateType
    domain: Optional[tuple[str, ...]] = None  # required for ENUM
    definition: str
    caveats: str = ""
    extraction_guidance: str = ""

    @model_validator(mode="after")
    def _check_domain(self) -> "Predicate":
        if self.type is PredicateType.ENUM:
            if not self.domain or len(set(self.domain)) != len(self.domain):
                raise ValueError(f"{self.id}: ENUM predicate needs a non-empty unique domain")
            if any(v.upper() == "UNKNOWN" for v in self.domain):
                raise ValueError(f"{self.id}: 'UNKNOWN' is an epistemic status, not a clinical value")
        elif self.domain is not None:
            raise ValueError(f"{self.id}: BOOL predicate must not declare a domain")
        return self

    def validate_value(self, value: object) -> None:
        if self.type is PredicateType.BOOL:
            if not isinstance(value, bool):
                raise ValueError(f"{self.id}: expected bool, got {value!r}")
        else:
            if not isinstance(value, str) or value not in (self.domain or ()):
                raise ValueError(f"{self.id}: {value!r} not in domain {self.domain}")


# ---------------------------------------------------------------------------
# Patient records and assertions
# ---------------------------------------------------------------------------


class Note(_Strict):
    note_id: str
    note_type: str
    text: str


class Evidence(_Strict):
    note_id: str
    quote: str
    offset_start: int = Field(ge=0)
    offset_end: int = Field(ge=0)
    section: Optional[str] = None

    @model_validator(mode="after")
    def _check_offsets(self) -> "Evidence":
        if self.offset_end <= self.offset_start:
            raise ValueError("offset_end must be > offset_start")
        if self.offset_end - self.offset_start != len(self.quote):
            raise ValueError(f"offset span length does not match quote length for {self.quote!r}")
        return self


class AssertionStatus(str, Enum):
    OBSERVED = "OBSERVED"
    IMPUTED = "IMPUTED"  # only under an explicitly enabled named policy
    UNRESOLVED = "UNRESOLVED"  # looked for, not documented; metadata only


class ObservationKind(str, Enum):
    DIRECT = "DIRECT"  # note states the registry value (modulo trivial normalization)
    INTERPRETED = "INTERPRETED"  # requires a clinical convention (e.g. HER2 IHC 1+ -> negative)


AssertionValue = Union[bool, str]


class Assertion(_Strict):
    assertion_id: str
    predicate_id: str
    status: AssertionStatus
    value: Optional[AssertionValue] = None
    observation_kind: Optional[ObservationKind] = None
    evidence: tuple[Evidence, ...] = ()
    derivation: Optional[str] = None
    policy_id: Optional[str] = None

    @model_validator(mode="after")
    def _check_status(self) -> "Assertion":
        s = self.status
        if s is AssertionStatus.UNRESOLVED:
            if self.value is not None:
                raise ValueError(f"{self.assertion_id}: UNRESOLVED assertion must not carry a value")
        else:
            if self.value is None:
                raise ValueError(f"{self.assertion_id}: {s.value} assertion needs a value")
        if s is AssertionStatus.OBSERVED:
            if not self.evidence:
                raise ValueError(f"{self.assertion_id}: OBSERVED assertion needs evidence spans")
            if self.observation_kind is None:
                raise ValueError(f"{self.assertion_id}: OBSERVED assertion needs observation_kind")
            if self.observation_kind is ObservationKind.INTERPRETED and not self.derivation:
                raise ValueError(f"{self.assertion_id}: INTERPRETED observation needs a derivation")
        if s is AssertionStatus.IMPUTED and not self.policy_id:
            raise ValueError(f"{self.assertion_id}: IMPUTED assertion needs a policy_id")
        return self


class PatientRecord(_Strict):
    patient_id: str
    notes: tuple[Note, ...]
    assertions: tuple[Assertion, ...]

    def note(self, note_id: str) -> Note:
        for n in self.notes:
            if n.note_id == note_id:
                return n
        raise KeyError(note_id)


# ---------------------------------------------------------------------------
# Decision outputs
# ---------------------------------------------------------------------------


class DecisionStatus(str, Enum):
    APPLICABLE = "APPLICABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNDETERMINED = "UNDETERMINED"
    INCONSISTENT = "INCONSISTENT"  # SAT(S) false at the solver level
    CONFLICT = "CONFLICT"  # contradictory observed assertions on a relevant predicate


class ConditionStatus(str, Enum):
    """Truth status of a single named condition under the evidence (not an applicability label)."""

    ESTABLISHED = "ESTABLISHED"  # true in every model of S
    REFUTED = "REFUTED"  # false in every model of S
    UNDETERMINED = "UNDETERMINED"
    CONFLICT = "CONFLICT"
    INCONSISTENT = "INCONSISTENT"


class Modality(str, Enum):
    MAY_OFFER = "MAY_OFFER"  # ASCO 2.2 (permissive)
    SHOULD_NOT_ROUTINELY_OFFER = "SHOULD_NOT_ROUTINELY_OFFER"  # ASCO 2.3 (qualified negative)


class EvidenceRef(_Strict):
    assertion_id: str
    note_id: str
    section: Optional[str]
    quote: str
    offset_start: int
    offset_end: int


class GroundedFactView(_Strict):
    """A fact the solver actually asserted, with its provenance."""

    predicate_id: str
    value: AssertionValue
    status: AssertionStatus
    observation_kinds: tuple[ObservationKind, ...]
    derivations: tuple[str, ...]
    assertion_ids: tuple[str, ...]
    evidence: tuple[EvidenceRef, ...]


class ConflictSide(_Strict):
    value: AssertionValue
    assertion_ids: tuple[str, ...]
    evidence: tuple[EvidenceRef, ...]


class ConflictView(_Strict):
    predicate_id: str
    sides: tuple[ConflictSide, ...]
    note: str = "Contradictory observations preserved; no source was preferred or discarded."


class UnresolvedPredicate(_Strict):
    predicate_id: str
    reason: Literal["NO_ASSERTION", "ASSERTED_UNRESOLVED"]
    assertion_ids: tuple[str, ...] = ()


class ExcludedAssertion(_Strict):
    assertion_id: str
    predicate_id: str
    reason: str


class ConditionResult(_Strict):
    condition_id: str
    description: str
    formula: str
    predicates: tuple[str, ...]
    status: ConditionStatus


class ClaimResult(_Strict):
    claim_id: str
    description: str
    formula: str
    status: DecisionStatus
    sat_with_claim: Optional[bool]  # SAT(S & phi); None when not checked (conflict)
    sat_without_claim: Optional[bool]  # SAT(S & ~phi)


class ConflictResolutionOutcome(_Strict):
    """Hypothetical: the claim's status if the conflict were resolved one way.

    These are *not* evidence and never set the primary status.
    """

    hypothetical: Literal[True] = True
    assignment: dict[str, AssertionValue]
    supporting_assertion_ids: tuple[str, ...]
    status: DecisionStatus


class ConsistencyCheck(_Strict):
    scope: str
    satisfiable: bool
    unsat_core_assertion_ids: tuple[str, ...] = ()


class CounterfactualOutcome(str, Enum):
    FOUND = "FOUND"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"  # baseline is not a determinate APPLICABLE / NOT_APPLICABLE
    INFEASIBLE = "INFEASIBLE"  # no allowed edit of known facts forces the opposite determinate result


class Edit(_Strict):
    predicate_id: str
    old_value: AssertionValue
    new_value: AssertionValue
    cost: int
    source_assertion_ids: tuple[str, ...]
    evidence: tuple[EvidenceRef, ...]


class EditSet(_Strict):
    edits: tuple[Edit, ...]
    total_cost: int
    rechecked_result: DecisionStatus
    verified_flip: bool


class StrictCounterfactual(_Strict):
    """Task A: minimum-cost edits to KNOWN facts forcing the opposite determinate result.

    A logical sensitivity check of the formalization, not a suggestion to change
    a patient's attributes.
    """

    kind: Literal["STRICT_KNOWN_FACT_EDIT"] = "STRICT_KNOWN_FACT_EDIT"
    rule_id: str
    claim_id: str
    outcome: CounterfactualOutcome
    original_result: DecisionStatus
    target_result: Optional[DecisionStatus] = None
    edit_weights: dict[str, int] = Field(default_factory=dict)
    # All minimum-cost edit sets (alternatives), each independently re-verified.
    minimal_edit_sets: tuple[EditSet, ...] = ()
    blocking_unresolved_predicates: tuple[str, ...] = ()
    explanation: str = ""
    disclaimer: str = (
        "Artificial logical sensitivity check of the rule formalization; not a suggestion to change "
        "any patient attribute."
    )

    @property
    def verified_flip(self) -> bool:
        return bool(self.minimal_edit_sets) and all(e.verified_flip for e in self.minimal_edit_sets)


class MissingFactOutcome(str, Enum):
    ANALYZED = "ANALYZED"  # baseline UNDETERMINED
    NOT_NEEDED = "NOT_NEEDED"  # baseline determinate: remaining unknowns cannot change it
    NOT_ELIGIBLE = "NOT_ELIGIBLE"  # conflict / inconsistency


class SingleFactResolution(_Strict):
    predicate_id: str
    value: AssertionValue
    resulting_status: DecisionStatus
    resolves: bool


class Completion(_Strict):
    hypothetical: Literal[True] = True
    assignment: dict[str, AssertionValue]
    status: DecisionStatus


class MissingFactAnalysis(_Strict):
    """Task B: which unknowns, if learned, could settle an UNDETERMINED result.

    Learning an unknown is NOT an edit of observed evidence and NOT a
    strict APPLICABLE <-> NOT_APPLICABLE counterfactual.
    """

    kind: Literal["UNCERTAINTY_RESOLUTION"] = "UNCERTAINTY_RESOLUTION"
    rule_id: str
    claim_id: str
    outcome: MissingFactOutcome
    original_result: DecisionStatus
    unresolved_predicates: tuple[str, ...]
    irrelevant_unresolved_predicates: tuple[str, ...] = ()
    single_fact_resolutions: tuple[SingleFactResolution, ...] = ()
    # Minimal sets of predicates whose values, whatever they turn out to be, always settle the claim.
    sufficient_question_sets: tuple[tuple[str, ...], ...] = ()
    completions: tuple[Completion, ...] = ()
    reachable_results: tuple[DecisionStatus, ...] = ()
    explanation: str = ""


class DecisionReport(_Strict):
    rule_id: str
    patient_id: str
    status: DecisionStatus
    primary_claim: str
    statement_modality: Modality
    statement_paraphrase: str
    interpretation: str
    claims: tuple[ClaimResult, ...]
    checked_conditions: tuple[ConditionResult, ...]
    unresolved_predicates: tuple[UnresolvedPredicate, ...]
    conflicts: tuple[ConflictView, ...]
    conflict_resolutions: tuple[ConflictResolutionOutcome, ...]
    # Set only when every hypothetical resolution gives the same status. Informational:
    # the headline status stays CONFLICT so contradictory evidence is always reviewed.
    conflict_robust_status: Optional[DecisionStatus] = None
    evidence_trace: tuple[GroundedFactView, ...]
    excluded_assertions: tuple[ExcludedAssertion, ...]
    consistency_checks: tuple[ConsistencyCheck, ...]
    assumptions: tuple[str, ...]
    counterfactuals: tuple[StrictCounterfactual, ...] = ()
    missing_facts: Optional[MissingFactAnalysis] = None
    related_context: tuple[str, ...]
    source: dict
    source_version: str
    review_status: str
    open_questions: tuple[str, ...]
    solver: dict
