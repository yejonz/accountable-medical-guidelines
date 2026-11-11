"""Task A: strict known-fact counterfactuals via Z3 MaxSMT (``z3.Optimize``).

Given a *determinate* baseline (APPLICABLE or NOT_APPLICABLE) for a claim phi,
find minimum-cost edits to already-known facts so the opposite result becomes
*determinate*. "Determinate" quantifies over every completion of the facts that
are still unknown, so we require

    target APPLICABLE:      forall u. phi(x', u)
    target NOT_APPLICABLE:  forall u. not phi(x', u)

The finite domain lets us expand the universal quantifier into one hard
constraint per completion of the relevant unknowns. Asking only for a model of
phi (or ~phi) is NOT sufficient: such an edit can leave the result UNDETERMINED.

Hard constraints: the rule formula, domain axioms, non-editable known facts.
Soft constraints: ``x'_p == old_p`` with weight ``cost(p)`` for each editable fact.

Every returned edit set is applied to a copy of the record (as labelled,
policy-gated counterfactual assertions) and re-run through the ordinary
decision procedure; ``verified_flip`` is true only if that re-check gives the
opposite determinate result.
"""

from __future__ import annotations

from typing import Mapping

import z3

from . import domains
from . import formula as F
from .decision import _ev_refs, evaluate
from .grounding import ground
from .models import (
    Assertion,
    AssertionStatus,
    CounterfactualOutcome,
    DecisionStatus,
    Edit,
    EditSet,
    PatientRecord,
    StrictCounterfactual,
)
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import Rule
from .smt import SolverUnknownError, Z3Compiler

S = DecisionStatus
COUNTERFACTUAL_POLICY = "COUNTERFACTUAL_EDIT"
OPPOSITE = {S.APPLICABLE: S.NOT_APPLICABLE, S.NOT_APPLICABLE: S.APPLICABLE}
MAX_COMPLETIONS = 4096


def default_weights(rule: Rule) -> dict[str, int]:
    """Uniform unit cost for every rule predicate. Pass explicit weights to change this."""
    return {p: 1 for p in rule.predicates()}


def _validate_weights(weights: Mapping[str, int], registry: PredicateRegistry) -> None:
    for pid, w in weights.items():
        registry[pid]
        if not isinstance(w, int) or isinstance(w, bool) or w <= 0:
            raise ValueError(f"edit weight for {pid} must be a positive int, got {w!r}")


def apply_edits(record: PatientRecord, edits: Mapping[str, object]) -> PatientRecord:
    """Copy of ``record`` with each edited predicate's assertions replaced by a
    clearly labelled counterfactual assertion (IMPUTED under COUNTERFACTUAL_EDIT)."""
    kept = [a for a in record.assertions if a.predicate_id not in edits]
    for pid, value in edits.items():
        kept.append(
            Assertion(
                assertion_id=f"counterfactual::{pid}",
                predicate_id=pid,
                status=AssertionStatus.IMPUTED,
                value=value,
                policy_id=COUNTERFACTUAL_POLICY,
                derivation="Artificial counterfactual edit for logical sensitivity analysis (not patient evidence)",
            )
        )
    return record.model_copy(update={"assertions": tuple(kept), "patient_id": record.patient_id + "::counterfactual"})


def strict_counterfactual(
    rule: Rule,
    record: PatientRecord,
    claim_id: str | None = None,
    weights: Mapping[str, int] | None = None,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
    max_alternatives: int = 10,
) -> StrictCounterfactual:
    claim = rule.claim(claim_id or rule.primary_claim)
    weights = dict(default_weights(rule) if weights is None else weights)
    _validate_weights(weights, registry)

    baseline = evaluate(rule, record, registry)
    original = next(c.status for c in baseline.claims if c.claim_id == claim.id)
    common = dict(rule_id=rule.rule_id, claim_id=claim.id, original_result=original, edit_weights=weights)

    if original not in OPPOSITE:
        return StrictCounterfactual(
            **common,
            outcome=CounterfactualOutcome.NOT_ELIGIBLE,
            explanation=(
                f"Baseline is {original.value}; strict counterfactuals require a determinate baseline. "
                "Use the missing-fact (uncertainty resolution) analysis instead."
                if original is S.UNDETERMINED
                else f"Baseline is {original.value}; no counterfactual is computed over contradictory evidence."
            ),
        )
    target = OPPOSITE[original]

    g = ground(record, registry)
    conds = rule.condition_formulas
    preds = F.predicates_in(claim.formula, conds)
    known = [p for p in preds if p in g.facts]
    unknown = [p for p in preds if p not in g.facts]
    editable = [p for p in known if p in weights]
    if domains.count_completions(registry, unknown) > MAX_COMPLETIONS:
        raise ValueError("too many unknown completions to expand the universal quantifier")

    c = Z3Compiler(registry)
    phi = c.formula(claim.formula, conds)
    body = phi if target is S.APPLICABLE else z3.Not(phi)

    opt = z3.Optimize()
    for p in known:
        if p in weights:
            opt.add(c.domain_constraint(p))
        else:
            opt.add(c.value_expr(p, g.facts[p].value))  # not editable: hard
    for completion in domains.completions(registry, unknown):
        opt.add(z3.substitute(body, *[(c.var(u), c.const(u, v)) for u, v in completion.items()]))
    for p in editable:
        opt.add_soft(c.value_expr(p, g.facts[p].value), weight=weights[p])

    edit_sets: list[EditSet] = []
    best_cost = None
    while len(edit_sets) < max_alternatives:
        r = opt.check()
        if r == z3.unknown:
            raise SolverUnknownError(opt.reason_unknown())
        if r == z3.unsat:
            break
        m = opt.model()
        new_values = {p: c.decode(p, m.eval(c.var(p), model_completion=True)) for p in editable}
        changed = {p: v for p, v in new_values.items() if v != g.facts[p].value}
        cost = sum(weights[p] for p in changed)
        if best_cost is None:
            best_cost = cost
        if cost > best_cost or not changed:
            break
        recheck = evaluate(rule, apply_edits(record, changed), registry, frozenset({COUNTERFACTUAL_POLICY}))
        rechecked = next(x.status for x in recheck.claims if x.claim_id == claim.id)
        edit_sets.append(
            EditSet(
                edits=tuple(
                    Edit(
                        predicate_id=p,
                        old_value=g.facts[p].value,
                        new_value=v,
                        cost=weights[p],
                        source_assertion_ids=tuple(a.assertion_id for a in g.facts[p].assertions),
                        evidence=_ev_refs(g.facts[p].assertions),
                    )
                    for p, v in changed.items()
                ),
                total_cost=cost,
                rechecked_result=rechecked,
                verified_flip=rechecked is target,
            )
        )
        # Block this predicate set (and its supersets) to enumerate alternative minimum edit sets.
        opt.add(z3.Or(*[c.value_expr(p, g.facts[p].value) for p in changed]))

    if not edit_sets:
        return StrictCounterfactual(
            **common,
            target_result=target,
            outcome=CounterfactualOutcome.INFEASIBLE,
            blocking_unresolved_predicates=tuple(unknown),
            explanation=(
                f"No edit of the editable known facts {editable} makes {claim.id} determinately {target.value}"
                + (f"; the result also depends on unresolved predicates {unknown}, which are not edited here."
                   if unknown else ".")
            ),
        )
    return StrictCounterfactual(
        **common,
        target_result=target,
        outcome=CounterfactualOutcome.FOUND,
        minimal_edit_sets=tuple(edit_sets),
        explanation=(
            f"{len(edit_sets)} minimum-cost edit set(s) of cost {best_cost} change {claim.id} from "
            f"{original.value} to {target.value}; each was re-checked with the ordinary decision procedure."
        ),
    )
