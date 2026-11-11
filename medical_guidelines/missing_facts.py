"""Task B: uncertainty resolution for UNDETERMINED results.

Learning an unknown fact is not an edit of observed evidence and is never
counted as a strict APPLICABLE <-> NOT_APPLICABLE counterfactual. This module
reports, for the claim's relevant unresolved predicates:

* single-fact resolutions: the status if only that one fact became known;
* sufficient question sets: minimal predicate sets whose answers, whatever they
  are, always settle the claim;
* every completion of the unknowns (small v1 schema) and its outcome.
"""

from __future__ import annotations

import itertools

from . import domains
from . import formula as F
from .decision import _Engine, three_way
from .grounding import ground
from .models import (
    Completion,
    DecisionStatus,
    MissingFactAnalysis,
    MissingFactOutcome,
    PatientRecord,
    SingleFactResolution,
)
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import Rule

S = DecisionStatus
DETERMINATE = (S.APPLICABLE, S.NOT_APPLICABLE)
MAX_COMPLETIONS = 4096


def analyze_missing_facts(
    rule: Rule,
    record: PatientRecord,
    claim_id: str | None = None,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
) -> MissingFactAnalysis:
    claim = rule.claim(claim_id or rule.primary_claim)
    g = ground(record, registry)
    eng = _Engine(g, registry)
    conds = rule.condition_formulas
    preds = F.predicates_in(claim.formula, conds)
    unknown = tuple(p for p in preds if p not in g.facts and p not in g.conflicts)
    common = dict(rule_id=rule.rule_id, claim_id=claim.id, unresolved_predicates=unknown)

    if any(p in g.conflicts for p in preds) or not eng.consistency_grounded().satisfiable:
        return MissingFactAnalysis(
            **common,
            outcome=MissingFactOutcome.NOT_ELIGIBLE,
            original_result=S.CONFLICT if any(p in g.conflicts for p in preds) else S.INCONSISTENT,
            explanation="Contradictory evidence must be reviewed before missing facts are analyzed.",
        )

    phi = eng.c.formula(claim.formula, conds)

    def status_with(extra: dict) -> S:
        return three_way(eng.base_solver(extra), phi)[0]

    original = status_with({})
    if original in DETERMINATE:
        return MissingFactAnalysis(
            **common,
            outcome=MissingFactOutcome.NOT_NEEDED,
            original_result=original,
            irrelevant_unresolved_predicates=unknown,
            reachable_results=(original,),
            explanation=(
                f"{claim.id} is already {original.value}; by the three-way check, no values of the remaining "
                f"unresolved predicates {list(unknown)} can change it."
                if unknown
                else f"{claim.id} is already {original.value} and every relevant predicate is known."
            ),
        )

    if domains.count_completions(registry, unknown) > MAX_COMPLETIONS:
        raise ValueError("too many completions to enumerate")

    singles = []
    for p in unknown:
        for v in domains.values(registry, p):
            st = status_with({p: v})
            singles.append(SingleFactResolution(predicate_id=p, value=v, resulting_status=st, resolves=st in DETERMINATE))

    completions = tuple(
        Completion(assignment=a, status=status_with(a)) for a in domains.completions(registry, unknown)
    )

    sufficient: list[tuple[str, ...]] = []
    for size in range(1, len(unknown) + 1):
        for subset in itertools.combinations(unknown, size):
            if any(set(s) <= set(subset) for s in sufficient):
                continue
            if all(status_with(a) in DETERMINATE for a in domains.completions(registry, subset)):
                sufficient.append(subset)

    relevant = {s.predicate_id for s in singles if s.resulting_status is not original} | {
        p for s in sufficient for p in s
    }
    reachable = tuple(st for st in DETERMINATE if any(c.status is st for c in completions))
    return MissingFactAnalysis(
        **common,
        outcome=MissingFactOutcome.ANALYZED,
        original_result=original,
        irrelevant_unresolved_predicates=tuple(p for p in unknown if p not in relevant),
        single_fact_resolutions=tuple(singles),
        sufficient_question_sets=tuple(sufficient),
        completions=completions,
        reachable_results=reachable,
        explanation=(
            f"{claim.id} is UNDETERMINED. Depending on the unresolved facts it could become "
            f"{' or '.join(r.value for r in reachable)}. These are uncertainty resolutions, not edits of "
            "observed evidence and not strict counterfactuals."
        ),
    )
