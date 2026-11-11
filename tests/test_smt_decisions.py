import pytest
import z3

from medical_guidelines.decision import evaluate, three_way
from medical_guidelines.models import ConditionStatus, DecisionStatus as S
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3
from medical_guidelines.smt import Z3Compiler

from .helpers import FULL_2_2, SCOPE_2_3, make_record, replace, without


def claim(report, cid):
    return next(c for c in report.claims if c.claim_id == cid)


def test_all_conditions_known_true_is_applicable():
    r = evaluate(ASCO_2_2, make_record(*FULL_2_2))
    assert r.status is S.APPLICABLE
    sa = claim(r, "statement_applies")
    assert (sa.sat_with_claim, sa.sat_without_claim) == (True, False)


@pytest.mark.parametrize(
    "pid,value",
    [
        ("menopausal_status", "PRE"),
        ("cancer_stage", "IV"),
        ("hr_positive", False),
        ("her2_negative", False),
        ("adjuvant_chemo_recommended", True),
    ],
)
def test_any_known_false_condition_is_not_applicable(pid, value):
    r = evaluate(ASCO_2_2, make_record(*replace(FULL_2_2, pid, value)))
    assert r.status is S.NOT_APPLICABLE
    sa = claim(r, "statement_applies")
    assert (sa.sat_with_claim, sa.sat_without_claim) == (False, True)


@pytest.mark.parametrize("pid", [p for p, _ in FULL_2_2])
def test_any_single_missing_condition_is_undetermined_not_false(pid):
    r = evaluate(ASCO_2_2, make_record(*without(FULL_2_2, pid)))
    assert r.status is S.UNDETERMINED
    assert [u.predicate_id for u in r.unresolved_predicates] == [pid]
    assert [u.reason for u in r.unresolved_predicates] == ["NO_ASSERTION"]
    # SAT(S & phi) alone would wrongly suggest applicability:
    assert claim(r, "statement_applies").sat_with_claim is True


def test_unknown_does_not_mask_a_known_false():
    """Handoff further-test 1: HR false + chemo missing -> NOT_APPLICABLE, not UNDETERMINED."""
    facts = replace(without(FULL_2_2, "adjuvant_chemo_recommended"), "hr_positive", False)
    r = evaluate(ASCO_2_2, make_record(*facts))
    assert r.status is S.NOT_APPLICABLE
    assert [u.predicate_id for u in r.unresolved_predicates] == ["adjuvant_chemo_recommended"]


def test_no_false_default_for_missing_boolean_in_2_3():
    """If missing in_clinical_trial defaulted to False, this would wrongly be APPLICABLE."""
    r = evaluate(ASCO_2_3, make_record(*SCOPE_2_3, ("chemo_contraindicated", False)))
    assert r.status is S.UNDETERMINED
    assert claim(r, "population_scope").status is S.APPLICABLE


def test_no_default_for_missing_enum():
    r = evaluate(ASCO_2_2, make_record(*without(FULL_2_2, "menopausal_status")))
    cond = next(c for c in r.checked_conditions if c.condition_id == "postmenopausal")
    assert cond.status is ConditionStatus.UNDETERMINED


def test_2_3_false_scope_not_promoted_to_unknown():
    """Handoff further-test 6."""
    facts = replace(SCOPE_2_3, "cancer_stage", "IV")
    r = evaluate(ASCO_2_3, make_record(*facts))
    assert r.status is S.NOT_APPLICABLE
    assert claim(r, "population_scope").status is S.NOT_APPLICABLE
    assert claim(r, "routine_non_offer_condition").status is S.UNDETERMINED
    assert claim(r, "exception_engaged").status is S.NOT_APPLICABLE


@pytest.mark.parametrize(
    "trial,contra,statement,exception",
    [
        (False, False, S.APPLICABLE, S.NOT_APPLICABLE),
        (True, False, S.NOT_APPLICABLE, S.APPLICABLE),
        (False, True, S.NOT_APPLICABLE, S.APPLICABLE),
        (True, True, S.NOT_APPLICABLE, S.APPLICABLE),
    ],
)
def test_2_3_exception_truth_table(trial, contra, statement, exception):
    r = evaluate(ASCO_2_3, make_record(*SCOPE_2_3, ("in_clinical_trial", trial), ("chemo_contraindicated", contra)))
    assert r.status is statement
    assert claim(r, "exception_engaged").status is exception
    assert claim(r, "population_scope").status is S.APPLICABLE


def test_one_exception_known_true_suffices_even_if_other_unknown():
    r = evaluate(ASCO_2_3, make_record(*SCOPE_2_3, ("chemo_contraindicated", True)))
    assert r.status is S.NOT_APPLICABLE
    assert claim(r, "exception_engaged").status is S.APPLICABLE


def test_empty_record_is_undetermined_for_both_rules():
    for rule in (ASCO_2_2, ASCO_2_3):
        r = evaluate(rule, make_record())
        assert r.status is S.UNDETERMINED
        assert {u.predicate_id for u in r.unresolved_predicates} == set(rule.predicates())


def test_three_way_inconsistent_label():
    s = z3.Solver()
    x = z3.Bool("x")
    s.add(x, z3.Not(x))
    assert three_way(s, z3.Bool("y"))[0] is S.INCONSISTENT


def test_enum_domain_excludes_non_clinical_values():
    """An unconstrained stage must range over I-IV only (no hidden 'UNKNOWN' value)."""
    c = Z3Compiler()
    s = z3.Solver()
    s.add(*c.domain_constraints())
    stage = c.var("cancer_stage")
    s.add(z3.And(*[stage != i for i in range(4)]))
    assert s.check() == z3.unsat


def test_stage_I_to_III_excludes_IV_only():
    for st, want in [("I", S.APPLICABLE), ("II", S.APPLICABLE), ("III", S.APPLICABLE), ("IV", S.NOT_APPLICABLE)]:
        r = evaluate(ASCO_2_2, make_record(*replace(FULL_2_2, "cancer_stage", st)))
        assert r.status is want, st
