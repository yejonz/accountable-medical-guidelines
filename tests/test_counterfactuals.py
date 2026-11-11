import itertools

import pytest

from medical_guidelines import domains
from medical_guidelines.counterfactuals import COUNTERFACTUAL_POLICY, apply_edits, strict_counterfactual
from medical_guidelines.decision import evaluate
from medical_guidelines.extraction import build_record, load_cases
from medical_guidelines.grounding import ground
from medical_guidelines.models import CounterfactualOutcome as O, DecisionStatus as S
from medical_guidelines.registry import DEFAULT_REGISTRY
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3, RULES

from .helpers import FULL_2_2, make_record, replace

CASES = load_cases()


def rec(cid):
    return build_record(CASES[cid])


def edit_sets(cf):
    return {frozenset((e.predicate_id, e.new_value) for e in es.edits) for es in cf.minimal_edit_sets}


def test_case_a_all_single_edit_alternatives_verified():
    cf = strict_counterfactual(ASCO_2_2, rec("A"))
    assert cf.outcome is O.FOUND
    assert (cf.original_result, cf.target_result) == (S.APPLICABLE, S.NOT_APPLICABLE)
    assert edit_sets(cf) == {
        frozenset({("menopausal_status", "PRE")}),
        frozenset({("cancer_stage", "IV")}),
        frozenset({("hr_positive", False)}),
        frozenset({("her2_negative", False)}),
        frozenset({("adjuvant_chemo_recommended", True)}),
    }
    assert all(es.total_cost == 1 and es.verified_flip and es.rechecked_result is S.NOT_APPLICABLE
               for es in cf.minimal_edit_sets)
    assert cf.verified_flip


def test_edits_carry_old_values_and_source_links():
    cf = strict_counterfactual(ASCO_2_2, rec("A"), weights={"menopausal_status": 1})
    (es,) = cf.minimal_edit_sets
    (e,) = es.edits
    assert (e.predicate_id, e.old_value, e.new_value) == ("menopausal_status", "POST", "PRE")
    assert e.source_assertion_ids == ("A-meno",)
    assert e.evidence[0].quote == "postmenopausal"


def test_two_observed_facts_must_change():
    """Handoff further-test 4."""
    facts = replace(replace(FULL_2_2, "hr_positive", False), "adjuvant_chemo_recommended", True)
    cf = strict_counterfactual(ASCO_2_2, make_record(*facts))
    assert cf.outcome is O.FOUND
    (es,) = cf.minimal_edit_sets
    assert es.total_cost == 2
    assert {(e.predicate_id, e.new_value) for e in es.edits} == {("hr_positive", True),
                                                                 ("adjuvant_chemo_recommended", False)}
    assert es.verified_flip and es.rechecked_result is S.APPLICABLE


def test_weights_select_cheapest_edit_and_omitted_predicates_are_not_editable():
    w = {"menopausal_status": 5, "adjuvant_chemo_recommended": 2}
    cf = strict_counterfactual(ASCO_2_2, rec("A"), weights=w)
    assert edit_sets(cf) == {frozenset({("adjuvant_chemo_recommended", True)})}
    assert cf.minimal_edit_sets[0].total_cost == 2


def test_no_editable_predicates_is_infeasible():
    cf = strict_counterfactual(ASCO_2_2, rec("A"), weights={})
    assert cf.outcome is O.INFEASIBLE
    assert not cf.verified_flip


def test_undetermined_baseline_is_not_eligible():
    """UNDETERMINED -> APPLICABLE must never count as a strict counterfactual."""
    cf = strict_counterfactual(ASCO_2_2, rec("B"))
    assert cf.outcome is O.NOT_ELIGIBLE
    assert cf.minimal_edit_sets == () and not cf.verified_flip


def test_conflict_baseline_is_not_eligible():
    assert strict_counterfactual(ASCO_2_2, rec("F")).outcome is O.NOT_ELIGIBLE


def test_satisfying_assignment_is_not_enough_when_unknowns_remain():
    """Case G: HR false, chemo unknown. Editing HR->True admits a model of phi,
    but does NOT make 2.2 determinately APPLICABLE, so no strict flip exists."""
    cf = strict_counterfactual(ASCO_2_2, rec("G"))
    assert cf.outcome is O.INFEASIBLE
    assert cf.blocking_unresolved_predicates == ("adjuvant_chemo_recommended",)
    naive = evaluate(ASCO_2_2, apply_edits(rec("G"), {"hr_positive": True}), enabled_policies=frozenset({COUNTERFACTUAL_POLICY}))
    assert naive.status is S.UNDETERMINED


def test_2_3_exception_flip():
    cf = strict_counterfactual(ASCO_2_3, rec("E"))
    assert edit_sets(cf) == {frozenset({("chemo_contraindicated", False)})}
    assert cf.verified_flip


def test_2_3_applicable_has_six_single_edit_alternatives():
    cf = strict_counterfactual(ASCO_2_3, rec("D"))
    assert len(cf.minimal_edit_sets) == 6 and cf.verified_flip


def test_subclaim_counterfactual():
    cf = strict_counterfactual(ASCO_2_3, rec("E"), claim_id="exception_engaged")
    assert (cf.original_result, cf.target_result) == (S.APPLICABLE, S.NOT_APPLICABLE)
    assert edit_sets(cf) == {frozenset({("chemo_contraindicated", False)}), frozenset({("menopausal_status", "POST")}),
                             frozenset({("cancer_stage", "IV")}), frozenset({("hr_positive", False)}),
                             frozenset({("her2_negative", False)})}


def test_counterfactual_edits_are_not_evidence_without_policy():
    edited = apply_edits(rec("A"), {"menopausal_status": "PRE"})
    a = next(x for x in edited.assertions if x.predicate_id == "menopausal_status")
    assert a.status.value == "IMPUTED" and a.policy_id == COUNTERFACTUAL_POLICY and not a.evidence
    assert evaluate(ASCO_2_2, edited).status is S.UNDETERMINED  # edit ignored unless explicitly enabled


@pytest.mark.parametrize("bad", [{"hr_positive": 0}, {"hr_positive": -1}, {"hr_positive": 1.5}, {"nope": 1}])
def test_weight_validation(bad):
    with pytest.raises((ValueError, KeyError)):
        strict_counterfactual(ASCO_2_2, rec("A"), weights=bad)


def _brute_force_min_cost(rule, record):
    """Independent check: enumerate every edit of the known relevant facts."""
    g = ground(record)
    base = evaluate(rule, record).status
    target = {S.APPLICABLE: S.NOT_APPLICABLE, S.NOT_APPLICABLE: S.APPLICABLE}[base]
    known = [p for p in rule.predicates() if p in g.facts]
    best = None
    for k in range(1, len(known) + 1):
        for subset in itertools.combinations(known, k):
            alts = [[v for v in domains.values(DEFAULT_REGISTRY, p) if v != g.facts[p].value] for p in subset]
            for combo in itertools.product(*alts):
                edited = apply_edits(record, dict(zip(subset, combo)))
                if evaluate(rule, edited, enabled_policies=frozenset({COUNTERFACTUAL_POLICY})).status is target:
                    best = k
                    break
            if best:
                return best
    return None


DETERMINATE_PAIRS = [
    (cid, rid) for cid in CASES for rid in RULES
    if CASES[cid].expected.get(rid, {}).get("status") in ("APPLICABLE", "NOT_APPLICABLE")
]


@pytest.mark.parametrize("case_id,rule_id", DETERMINATE_PAIRS)
def test_maxsmt_matches_brute_force_and_always_verifies(case_id, rule_id):
    rule, record = RULES[rule_id], rec(case_id)
    cf = strict_counterfactual(rule, record)
    expected = _brute_force_min_cost(rule, record)
    if expected is None:
        assert cf.outcome is O.INFEASIBLE
    else:
        assert cf.outcome is O.FOUND
        assert {es.total_cost for es in cf.minimal_edit_sets} == {expected}
        assert all(es.verified_flip for es in cf.minimal_edit_sets)
