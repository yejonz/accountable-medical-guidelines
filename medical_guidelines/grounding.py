"""Assertion layer: validate patient assertions and group them into grounded facts.

* Evidence quotes are checked against the exact note text at the given offsets.
* Observed assertions that disagree on a predicate become a ``Conflict``;
  both sides are kept, none is preferred or discarded.
* ``UNRESOLVED`` assertions are metadata: they never produce a solver fact.
* ``IMPUTED`` assertions are used only when their named policy is explicitly
  enabled (none are enabled by default), and never override an observation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    Assertion,
    AssertionStatus,
    AssertionValue,
    ExcludedAssertion,
    PatientRecord,
)
from .registry import DEFAULT_REGISTRY, PredicateRegistry


class EvidenceError(ValueError):
    pass


@dataclass(frozen=True)
class GroundedFact:
    predicate_id: str
    value: AssertionValue
    status: AssertionStatus
    assertions: tuple[Assertion, ...]


@dataclass(frozen=True)
class Conflict:
    predicate_id: str
    sides: tuple[tuple[AssertionValue, tuple[Assertion, ...]], ...]

    @property
    def values(self) -> tuple[AssertionValue, ...]:
        return tuple(v for v, _ in self.sides)


@dataclass
class GroundedRecord:
    record: PatientRecord
    facts: dict[str, GroundedFact] = field(default_factory=dict)
    conflicts: dict[str, Conflict] = field(default_factory=dict)
    unresolved_markers: dict[str, list[Assertion]] = field(default_factory=dict)
    excluded: list[ExcludedAssertion] = field(default_factory=list)

    def is_known(self, pid: str) -> bool:
        return pid in self.facts


def validate_evidence(record: PatientRecord) -> None:
    notes = {n.note_id: n for n in record.notes}
    for a in record.assertions:
        for ev in a.evidence:
            if ev.note_id not in notes:
                raise EvidenceError(f"{a.assertion_id}: evidence cites unknown note {ev.note_id!r}")
            actual = notes[ev.note_id].text[ev.offset_start : ev.offset_end]
            if actual != ev.quote:
                raise EvidenceError(
                    f"{a.assertion_id}: quote {ev.quote!r} does not match note text {actual!r} "
                    f"at [{ev.offset_start}:{ev.offset_end}]"
                )


def ground(
    record: PatientRecord,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
    enabled_policies: frozenset[str] = frozenset(),
) -> GroundedRecord:
    ids = [a.assertion_id for a in record.assertions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{record.patient_id}: duplicate assertion IDs")
    validate_evidence(record)

    out = GroundedRecord(record=record)
    by_pred: dict[str, list[Assertion]] = {}
    for a in record.assertions:
        pred = registry[a.predicate_id]  # raises on unknown predicate IDs
        if a.value is not None:
            pred.validate_value(a.value)
        by_pred.setdefault(a.predicate_id, []).append(a)

    for pid, assertions in by_pred.items():
        observed = [a for a in assertions if a.status is AssertionStatus.OBSERVED]
        imputed = [a for a in assertions if a.status is AssertionStatus.IMPUTED]
        unresolved = [a for a in assertions if a.status is AssertionStatus.UNRESOLVED]

        usable_imputed = []
        for a in imputed:
            if a.policy_id not in enabled_policies:
                out.excluded.append(
                    ExcludedAssertion(
                        assertion_id=a.assertion_id,
                        predicate_id=pid,
                        reason=f"imputation policy {a.policy_id!r} is not enabled",
                    )
                )
            elif observed:
                out.excluded.append(
                    ExcludedAssertion(
                        assertion_id=a.assertion_id,
                        predicate_id=pid,
                        reason="imputation never overrides an observed assertion",
                    )
                )
            else:
                usable_imputed.append(a)

        used = observed or usable_imputed
        status = AssertionStatus.OBSERVED if observed else AssertionStatus.IMPUTED

        if used and unresolved:
            for a in unresolved:
                out.excluded.append(
                    ExcludedAssertion(
                        assertion_id=a.assertion_id,
                        predicate_id=pid,
                        reason="UNRESOLVED marker superseded by a value-bearing assertion for the same predicate",
                    )
                )
        elif unresolved:
            out.unresolved_markers[pid] = unresolved

        if not used:
            continue

        groups: dict[AssertionValue, list[Assertion]] = {}
        for a in used:
            # bool and str values never collide since each predicate has one type
            groups.setdefault(a.value, []).append(a)  # type: ignore[arg-type]
        if len(groups) == 1:
            (value, group), = groups.items()
            out.facts[pid] = GroundedFact(pid, value, status, tuple(group))
        else:
            out.conflicts[pid] = Conflict(pid, tuple((v, tuple(g)) for v, g in groups.items()))

    return out
