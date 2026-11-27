import pytest

from medical_guidelines.decision import evaluate
from medical_guidelines.extraction import GoldFixtureExtractor, build_record, load_cases
from medical_guidelines.models import DecisionStatus as S
from medical_guidelines.policies import POLICIES, apply_imputation, evaluate_with_policies
from medical_guidelines.policy_analysis import run_policy_analysis
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3, RULES
from medical_guidelines.verbalize import check_faithfulness, verbalize

CASES = load_cases()
PROBES = load_cases(filename="policy_probes.jsonl")
PGX = GoldFixtureExtractor(gold_file="policy_probes_gold.jsonl")


def rec(cid):
    return build_record(CASES[cid]) if cid in CASES else build_record(PROBES[cid], PGX)


def st(cid, rule, policies=()):
    return evaluate_with_policies(rule, rec(cid), policies).status


def test_no_policies_equals_plain_evaluate():
    for cid in CASES:
        for rule in RULES.values():
            assert evaluate_with_policies(rule, rec(cid)).status is evaluate(rule, rec(cid)).status


@pytest.mark.parametrize("policy,expected_flips", [
    ("MENOPAUSE_AGE_60", {("H", "ASCO-2.2"), ("H", "ASCO-2.3"), ("AC", "ASCO-2.2"), ("AC", "ASCO-2.3")}),
    ("PERIMENOPAUSAL_AS_PRE", {("AB", "ASCO-2.2")}),
    ("TRIAL_ABSENT_MEANS_NOT_ENROLLED", {("M", "ASCO-2.3")}),
    ("CONTRAINDICATION_ABSENT_MEANS_NONE", set()),
    ("MENOPAUSE_BILATERAL_OOPHORECTOMY", set()),
    ("CONFLICT_ROBUST_HEADLINE", {("I", "ASCO-2.3"), ("T", "ASCO-2.2"), ("T", "ASCO-2.3")}),
])
def test_each_policy_changes_exactly_the_expected_benchmark_decisions(policy, expected_flips):
    flips = {(cid, rid) for cid in CASES for rid, r in RULES.items()
             if st(cid, r) is not st(cid, r, [policy])}
    assert flips == expected_flips


def test_imputed_fact_is_labelled_with_policy_and_evidence():
    r = rec("H")
    a = apply_imputation(r, ["MENOPAUSE_AGE_60"]).assertions[-1]
    assert (a.status.value, a.value, a.policy_id) == ("IMPUTED", "POST", "MENOPAUSE_AGE_60")
    assert a.evidence[0].quote == "63-year-old"
    report = evaluate_with_policies(ASCO_2_2, r, ["MENOPAUSE_AGE_60"])
    text = verbalize(report)
    assert "assumed under policy MENOPAUSE_AGE_60" in text
    assert check_faithfulness(text, report) == []


def test_imputation_without_enabling_is_ignored():
    r = apply_imputation(rec("H"), ["MENOPAUSE_AGE_60"])
    assert evaluate(ASCO_2_2, r).status is S.UNDETERMINED


@pytest.mark.parametrize("cid,policy", [
    ("P1", "MENOPAUSE_AGE_60"),            # age 58: below threshold
    ("P2", "MENOPAUSE_AGE_60"),            # documented PRE beats age 62
    ("A", "MENOPAUSE_AGE_60"),             # documented POST: nothing to impute
    ("P7", "CONTRAINDICATION_ABSENT_MEANS_NONE"),  # ambiguous mention blocks the default
    ("D", "TRIAL_ABSENT_MEANS_NOT_ENROLLED"),       # trial status documented
])
def test_policies_do_not_fire_when_they_should_not(cid, policy):
    r = rec(cid)
    assert apply_imputation(r, [policy]) is r


def test_policy_never_overrides_observation_even_if_forced():
    # Inject an imputed contradiction directly: grounding must keep the observation.
    r = rec("A")
    from medical_guidelines.models import Assertion
    forced = r.model_copy(update={"assertions": r.assertions + (Assertion(
        assertion_id="x", predicate_id="menopausal_status", status="IMPUTED", value="PRE",
        policy_id="MENOPAUSE_AGE_60"),)})
    assert evaluate(ASCO_2_2, forced, enabled_policies=frozenset({"MENOPAUSE_AGE_60"})).status is S.APPLICABLE


def test_oophorectomy_policy_on_probe():
    assert st("P5", ASCO_2_2) is S.UNDETERMINED
    assert st("P5", ASCO_2_2, ["MENOPAUSE_BILATERAL_OOPHORECTOMY"]) is S.APPLICABLE


def test_robust_headline_keeps_conflict_evidence_and_skips_pivotal_conflicts():
    t = evaluate_with_policies(ASCO_2_2, rec("T"), ["CONFLICT_ROBUST_HEADLINE"])
    assert t.status is S.APPLICABLE and [c.predicate_id for c in t.conflicts] == ["cancer_stage"]
    assert any("still needs review" in a for a in t.assumptions)
    assert st("F", ASCO_2_2, ["CONFLICT_ROBUST_HEADLINE"]) is S.CONFLICT  # pivotal: unchanged


def test_combination_needed_for_ab_2_3():
    three = ["PERIMENOPAUSAL_AS_PRE", "TRIAL_ABSENT_MEANS_NOT_ENROLLED", "CONTRAINDICATION_ABSENT_MEANS_NONE"]
    assert st("AB", ASCO_2_3, three) is S.APPLICABLE
    for i in range(3):
        assert st("AB", ASCO_2_3, three[:i] + three[i + 1:]) is S.UNDETERMINED


def test_unknown_policy_rejected():
    with pytest.raises(KeyError):
        evaluate_with_policies(ASCO_2_2, rec("A"), ["NOT_A_POLICY"])


def test_policy_analysis_summary():
    res = run_policy_analysis()
    assert res["n_decisions"] == 58 and res["robust_decisions"] == 48
    assert res["n_combinations"] == 2 ** len(POLICIES)
    ba = res["baseline_agreement"]
    assert (ba["default_policies"], ba["best"]) == (48, 58)
