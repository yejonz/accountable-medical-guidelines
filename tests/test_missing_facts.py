from medical_guidelines.counterfactuals import strict_counterfactual
from medical_guidelines.extraction import build_record, load_cases
from medical_guidelines.missing_facts import analyze_missing_facts
from medical_guidelines.models import CounterfactualOutcome, DecisionStatus as S, MissingFactOutcome as O
from medical_guidelines.pipeline import analyze
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3

from .helpers import make_record

CASES = load_cases()


def rec(cid):
    return build_record(CASES[cid])


def singles(mf):
    return {(s.predicate_id, s.value): s.resulting_status for s in mf.single_fact_resolutions}


def test_case_b_chemo_fact_resolves_either_way():
    mf = analyze_missing_facts(ASCO_2_2, rec("B"))
    assert mf.outcome is O.ANALYZED and mf.kind == "UNCERTAINTY_RESOLUTION"
    assert singles(mf) == {("adjuvant_chemo_recommended", False): S.APPLICABLE,
                           ("adjuvant_chemo_recommended", True): S.NOT_APPLICABLE}
    assert mf.sufficient_question_sets == (("adjuvant_chemo_recommended",),)
    assert set(mf.reachable_results) == {S.APPLICABLE, S.NOT_APPLICABLE}
    assert all(c.hypothetical for c in mf.completions) and len(mf.completions) == 2


def test_resolutions_are_scored_separately_from_counterfactuals():
    """Handoff further-test 5: the two completions are uncertainty resolutions, not known-fact flips."""
    r = analyze(ASCO_2_2, rec("B"))
    assert r.counterfactuals[0].outcome is CounterfactualOutcome.NOT_ELIGIBLE
    assert r.counterfactuals[0].minimal_edit_sets == ()
    assert r.missing_facts.kind == "UNCERTAINTY_RESOLUTION"
    assert len(r.missing_facts.completions) == 2


def test_case_h_menopause_resolves_2_2():
    mf = analyze_missing_facts(ASCO_2_2, rec("H"))
    assert singles(mf) == {("menopausal_status", "PRE"): S.NOT_APPLICABLE,
                           ("menopausal_status", "POST"): S.APPLICABLE}


def test_case_h_2_3_needs_all_three_facts_to_always_settle():
    mf = analyze_missing_facts(ASCO_2_3, rec("H"))
    assert mf.sufficient_question_sets == (("menopausal_status", "in_clinical_trial", "chemo_contraindicated"),)
    assert singles(mf)[("menopausal_status", "POST")] is S.NOT_APPLICABLE
    assert singles(mf)[("menopausal_status", "PRE")] is S.UNDETERMINED
    assert len(mf.completions) == 8


def test_case_m_trial_status_settles_2_3():
    mf = analyze_missing_facts(ASCO_2_3, rec("M"))
    assert singles(mf) == {("in_clinical_trial", False): S.APPLICABLE, ("in_clinical_trial", True): S.NOT_APPLICABLE}


def test_determinate_result_reports_irrelevant_unknowns():
    mf = analyze_missing_facts(ASCO_2_2, rec("G"))
    assert mf.outcome is O.NOT_NEEDED
    assert mf.irrelevant_unresolved_predicates == ("adjuvant_chemo_recommended",)


def test_conflict_not_eligible():
    assert analyze_missing_facts(ASCO_2_2, rec("F")).outcome is O.NOT_ELIGIBLE


def test_empty_record_completions_and_sufficient_set():
    mf = analyze_missing_facts(ASCO_2_2, make_record())
    assert len(mf.completions) == 2 * 4 * 2 * 2 * 2
    assert len(mf.sufficient_question_sets) == 1 and len(mf.sufficient_question_sets[0]) == 5
    assert sum(c.status is S.APPLICABLE for c in mf.completions) == 3  # stage I/II/III x all-true


def test_every_completion_is_determinate():
    for cid in ("B", "H", "M"):
        for rule in (ASCO_2_2, ASCO_2_3):
            mf = analyze_missing_facts(rule, rec(cid))
            assert all(c.status in (S.APPLICABLE, S.NOT_APPLICABLE) for c in mf.completions)


def test_pipeline_cli_report_includes_both_tasks():
    r = analyze(ASCO_2_2, rec("A"))
    assert r.counterfactuals[0].verified_flip
    assert r.missing_facts.outcome is O.NOT_NEEDED
    assert strict_counterfactual(ASCO_2_2, rec("A")).kind == "STRICT_KNOWN_FACT_EDIT"
