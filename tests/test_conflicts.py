from medical_guidelines.decision import evaluate
from medical_guidelines.extraction import build_record, load_cases
from medical_guidelines.models import DecisionStatus as S
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3

from .helpers import FULL_2_2, make_record, without


def test_case_f_conflict_preserves_both_sources():
    case = load_cases()["F"]
    r = evaluate(ASCO_2_2, build_record(case))
    assert r.status is S.CONFLICT
    (conflict,) = r.conflicts
    assert conflict.predicate_id == "menopausal_status"
    sides = {s.value: s for s in conflict.sides}
    assert set(sides) == {"POST", "PRE"}
    assert {e.note_id for e in sides["POST"].evidence} == {"consult"}
    assert {e.note_id for e in sides["PRE"].evidence} == {"specialist"}
    notes = {n.note_id: n.text for n in case.notes}
    for side in conflict.sides:
        for e in side.evidence:
            assert notes[e.note_id][e.offset_start : e.offset_end] == e.quote
    # Neither side was silently used as a fact.
    assert "menopausal_status" not in {f.predicate_id for f in r.evidence_trace}


def test_case_f_raw_solver_check_reports_unsat_core():
    r = evaluate(ASCO_2_2, build_record(load_cases()["F"]))
    raw, grounded = r.consistency_checks
    assert raw.satisfiable is False
    assert set(raw.unsat_core_assertion_ids) == {"F-meno", "F-meno-specialist"}
    assert grounded.satisfiable is True


def test_conflict_only_affects_claims_that_mention_the_predicate():
    r = evaluate(ASCO_2_3, build_record(load_cases()["F"]))
    by_id = {c.claim_id: c.status for c in r.claims}
    assert by_id["population_scope"] is S.CONFLICT
    assert by_id["routine_non_offer_condition"] is S.UNDETERMINED


def test_pivotal_conflict_has_no_robust_status():
    r = evaluate(ASCO_2_2, build_record(load_cases()["F"]))
    assert {x.status for x in r.conflict_resolutions} == {S.APPLICABLE, S.NOT_APPLICABLE}
    assert all(x.hypothetical for x in r.conflict_resolutions)
    assert r.conflict_robust_status is None


def test_non_pivotal_conflict_still_reported_as_conflict():
    facts = without(FULL_2_2, "her2_negative") + (("her2_negative", True, "n1"), ("her2_negative", False, "n2"))
    facts = tuple((p, False if p == "hr_positive" else v, *rest) for p, v, *rest in facts)
    r = evaluate(ASCO_2_2, make_record(*facts))
    assert r.status is S.CONFLICT
    assert r.conflict_robust_status is S.NOT_APPLICABLE


def test_duplicate_agreeing_assertions_corroborate_not_conflict():
    r = evaluate(ASCO_2_2, make_record(*FULL_2_2, ("menopausal_status", "POST", "n2")))
    assert r.status is S.APPLICABLE
    meno = next(f for f in r.evidence_trace if f.predicate_id == "menopausal_status")
    assert len(meno.evidence) == 2


def test_unresolved_marker_does_not_conflict_with_observation():
    r = evaluate(ASCO_2_2, make_record(*FULL_2_2, unresolved=["menopausal_status"]))
    assert r.status is S.APPLICABLE
    assert [e.predicate_id for e in r.excluded_assertions] == ["menopausal_status"]


def test_asserted_unresolved_reason_is_reported():
    r = evaluate(ASCO_2_2, make_record(*without(FULL_2_2, "adjuvant_chemo_recommended"),
                                       unresolved=["adjuvant_chemo_recommended"]))
    assert r.status is S.UNDETERMINED
    (u,) = r.unresolved_predicates
    assert u.reason == "ASSERTED_UNRESOLVED"


def test_imputation_disabled_by_default():
    rec = make_record(*without(FULL_2_2, "menopausal_status"), imputed=[("menopausal_status", "POST", "age_policy")])
    r = evaluate(ASCO_2_2, rec)
    assert r.status is S.UNDETERMINED
    assert "not enabled" in r.excluded_assertions[0].reason


def test_imputation_used_only_under_enabled_policy_and_labelled():
    rec = make_record(*without(FULL_2_2, "menopausal_status"), imputed=[("menopausal_status", "POST", "test_policy")])
    r = evaluate(ASCO_2_2, rec, enabled_policies=frozenset({"test_policy"}))
    assert r.status is S.APPLICABLE
    meno = next(f for f in r.evidence_trace if f.predicate_id == "menopausal_status")
    assert meno.status.value == "IMPUTED"
    assert any("IMPUTED" in a for a in r.assumptions)


def test_imputation_never_overrides_observation():
    rec = make_record(*FULL_2_2, imputed=[("menopausal_status", "PRE", "test_policy")])
    r = evaluate(ASCO_2_2, rec, enabled_policies=frozenset({"test_policy"}))
    assert r.status is S.APPLICABLE
    assert r.conflicts == ()
