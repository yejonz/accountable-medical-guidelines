"""Three-way guideline applicability decision procedure.

For grounded patient facts S and a claim formula phi:

    SAT(S & phi)  SAT(S & ~phi)   label
    True          False           APPLICABLE
    False         True            NOT_APPLICABLE
    True          True            UNDETERMINED
    False         False           INCONSISTENT

Before that, (1) contradictory observed assertions are detected at the
assertion layer and any claim that mentions a conflicted predicate is labelled
CONFLICT (never decided by picking a side), and (2) SAT(S) is checked with
tracked assertions so solver-level inconsistency is reported with an unsat core
instead of exploding into an arbitrary conclusion.

This policy deliberately differs from VERDICT's permissive screening policy.
"""

from __future__ import annotations

import itertools

import z3

from . import formula as F
from .grounding import GroundedRecord, ground
from .models import (
    AssertionStatus,
    ClaimResult,
    ConditionResult,
    ConditionStatus,
    ConflictResolutionOutcome,
    ConflictSide,
    ConflictView,
    ConsistencyCheck,
    DecisionReport,
    DecisionStatus,
    EvidenceRef,
    GroundedFactView,
    ObservationKind,
    PatientRecord,
    UnresolvedPredicate,
)
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import PRIMARY, Rule
from .smt import Z3Compiler, check, z3_version

S = DecisionStatus

_CONDITION_STATUS = {
    S.APPLICABLE: ConditionStatus.ESTABLISHED,
    S.NOT_APPLICABLE: ConditionStatus.REFUTED,
    S.UNDETERMINED: ConditionStatus.UNDETERMINED,
    S.CONFLICT: ConditionStatus.CONFLICT,
    S.INCONSISTENT: ConditionStatus.INCONSISTENT,
}


def three_way(solver: z3.Solver, phi: z3.BoolRef) -> tuple[DecisionStatus, bool, bool]:
    sat_with = check(solver, phi)
    sat_without = check(solver, z3.Not(phi))
    if sat_with and not sat_without:
        status = S.APPLICABLE
    elif sat_without and not sat_with:
        status = S.NOT_APPLICABLE
    elif sat_with and sat_without:
        status = S.UNDETERMINED
    else:
        status = S.INCONSISTENT
    return status, sat_with, sat_without


class _Engine:
    def __init__(self, g: GroundedRecord, registry: PredicateRegistry):
        self.g = g
        self.registry = registry
        self.c = Z3Compiler(registry)
        self.domain = self.c.domain_constraints()

    def base_solver(self, extra_facts: dict | None = None) -> z3.Solver:
        s = z3.Solver()
        s.add(*self.domain)
        for pid, fact in self.g.facts.items():
            s.add(self.c.value_expr(pid, fact.value))
        for pid, value in (extra_facts or {}).items():
            s.add(self.c.value_expr(pid, value))
        return s

    def consistency_raw(self) -> ConsistencyCheck:
        """SAT over every value-bearing assertion, *including* conflicting ones."""
        s = z3.Solver()
        s.add(*self.domain)
        tracked = {}
        for a in self.g.record.assertions:
            excluded_ids = {e.assertion_id for e in self.g.excluded}
            if a.value is None or a.assertion_id in excluded_ids:
                continue
            lit = z3.Bool(f"track::{a.assertion_id}")
            tracked[str(lit)] = a.assertion_id
            s.assert_and_track(self.c.value_expr(a.predicate_id, a.value), lit)
        sat = s.check() == z3.sat
        core = () if sat else tuple(sorted(tracked[str(x)] for x in s.unsat_core()))
        return ConsistencyCheck(scope="all value-bearing assertions (before conflict separation)", satisfiable=sat,
                                unsat_core_assertion_ids=core)

    def consistency_grounded(self) -> ConsistencyCheck:
        s = z3.Solver()
        s.add(*self.domain)
        tracked = {}
        for pid, fact in self.g.facts.items():
            lit = z3.Bool(f"fact::{pid}")
            tracked[str(lit)] = fact
            s.assert_and_track(self.c.value_expr(pid, fact.value), lit)
        sat = s.check() == z3.sat
        core: tuple[str, ...] = ()
        if not sat:
            core = tuple(sorted(a.assertion_id for x in s.unsat_core() for a in tracked[str(x)].assertions))
        return ConsistencyCheck(scope="grounded non-conflicted facts S", satisfiable=sat, unsat_core_assertion_ids=core)

    def decide(self, f: F.Formula, conditions: dict[str, F.Formula], grounded_ok: bool):
        preds = F.predicates_in(f, conditions)
        if any(p in self.g.conflicts for p in preds):
            return S.CONFLICT, None, None
        if not grounded_ok:
            return S.INCONSISTENT, None, None
        return three_way(self.base_solver(), self.c.formula(f, conditions))


def _ev_refs(assertions) -> tuple[EvidenceRef, ...]:
    return tuple(
        EvidenceRef(
            assertion_id=a.assertion_id,
            note_id=e.note_id,
            section=e.section,
            quote=e.quote,
            offset_start=e.offset_start,
            offset_end=e.offset_end,
        )
        for a in assertions
        for e in a.evidence
    )


def _pick_interpretation(rule: Rule, claim_status: dict[str, DecisionStatus]) -> str:
    status = dict(claim_status)
    status[PRIMARY] = claim_status[rule.primary_claim]
    for interp in rule.interpretations:
        if all(status.get(cid) is st for cid, st in interp.when.items()):
            return interp.text
    return "No interpretation template matched; see structured fields."


def evaluate(
    rule: Rule,
    record: PatientRecord,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
    enabled_policies: frozenset[str] = frozenset(),
) -> DecisionReport:
    g = ground(record, registry, enabled_policies)
    eng = _Engine(g, registry)
    conds = rule.condition_formulas

    raw = eng.consistency_raw()
    grounded = eng.consistency_grounded()

    claim_results, claim_status = [], {}
    for cl in rule.claims:
        st, sw, swo = eng.decide(cl.formula, conds, grounded.satisfiable)
        claim_status[cl.id] = st
        claim_results.append(
            ClaimResult(
                claim_id=cl.id,
                description=cl.description,
                formula=F.render(cl.formula),
                status=st,
                sat_with_claim=sw,
                sat_without_claim=swo,
            )
        )

    cond_results = []
    for cd in rule.conditions:
        st, _, _ = eng.decide(cd.formula, conds, grounded.satisfiable)
        cond_results.append(
            ConditionResult(
                condition_id=cd.id,
                description=cd.description,
                formula=F.render(cd.formula),
                predicates=F.predicates_in(cd.formula),
                status=_CONDITION_STATUS[st],
            )
        )

    primary = rule.claim(rule.primary_claim)
    primary_status = claim_status[primary.id]
    rule_preds = rule.predicates()

    # Hypothetical outcomes under each way of resolving conflicts (never evidence).
    resolutions = []
    if primary_status is S.CONFLICT:
        relevant = [g.conflicts[p] for p in F.predicates_in(primary.formula, conds) if p in g.conflicts]
        phi = eng.c.formula(primary.formula, conds)
        for combo in itertools.product(*[c.sides for c in relevant]):
            assignment = {c.predicate_id: v for c, (v, _) in zip(relevant, combo)}
            support = tuple(a.assertion_id for _, group in combo for a in group)
            st, _, _ = three_way(eng.base_solver(assignment), phi)
            resolutions.append(
                ConflictResolutionOutcome(assignment=assignment, supporting_assertion_ids=support, status=st)
            )

    robust = None
    if resolutions and len({r.status for r in resolutions}) == 1:
        robust = resolutions[0].status

    unresolved = []
    for pid in rule_preds:
        if pid in g.facts or pid in g.conflicts:
            continue
        markers = g.unresolved_markers.get(pid, [])
        unresolved.append(
            UnresolvedPredicate(
                predicate_id=pid,
                reason="ASSERTED_UNRESOLVED" if markers else "NO_ASSERTION",
                assertion_ids=tuple(a.assertion_id for a in markers),
            )
        )

    conflicts = tuple(
        ConflictView(
            predicate_id=pid,
            sides=tuple(ConflictSide(value=v, assertion_ids=tuple(a.assertion_id for a in grp), evidence=_ev_refs(grp))
                        for v, grp in c.sides),
        )
        for pid, c in g.conflicts.items()
        if pid in rule_preds
    )

    trace = tuple(
        GroundedFactView(
            predicate_id=pid,
            value=fact.value,
            status=fact.status,
            observation_kinds=tuple(sorted({a.observation_kind for a in fact.assertions if a.observation_kind},
                                           key=lambda k: k.value)),
            derivations=tuple(a.derivation for a in fact.assertions if a.derivation),
            assertion_ids=tuple(a.assertion_id for a in fact.assertions),
            evidence=_ev_refs(fact.assertions),
        )
        for pid in rule_preds
        if (fact := g.facts.get(pid)) is not None
    )

    assumptions = [
        "Missing predicates are left unconstrained in Z3 (no default values; absence of evidence is not False).",
        f"Imputation policies enabled: {sorted(enabled_policies) or 'none'}.",
        "Rule formalization is a manually curated paraphrase pending clinical validation.",
    ]
    for fv in trace:
        if ObservationKind.INTERPRETED in fv.observation_kinds:
            assumptions.append(
                f"{fv.predicate_id}={fv.value!r} is an interpreted observation: " + "; ".join(fv.derivations)
            )
        if fv.status is AssertionStatus.IMPUTED:
            assumptions.append(f"{fv.predicate_id}={fv.value!r} is IMPUTED under an enabled policy, not observed.")

    return DecisionReport(
        rule_id=rule.rule_id,
        patient_id=record.patient_id,
        status=primary_status,
        primary_claim=primary.id,
        statement_modality=rule.modality,
        statement_paraphrase=rule.source.paraphrase,
        interpretation=_pick_interpretation(rule, claim_status),
        claims=tuple(claim_results),
        checked_conditions=tuple(cond_results),
        unresolved_predicates=tuple(unresolved),
        conflicts=conflicts,
        conflict_resolutions=tuple(resolutions),
        conflict_robust_status=robust,
        evidence_trace=trace,
        excluded_assertions=tuple(g.excluded),
        consistency_checks=(raw, grounded),
        assumptions=tuple(assumptions),
        related_context=rule.related_context,
        source=rule.source.to_dict(),
        source_version=rule.source.version,
        review_status=rule.review_status,
        open_questions=rule.open_questions,
        solver={"backend": "z3", "version": z3_version(), "policy": "three-way SAT(S&phi)/SAT(S&~phi)"},
    )
