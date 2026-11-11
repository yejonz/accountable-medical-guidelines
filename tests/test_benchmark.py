import pytest

from medical_guidelines.baseline import BASELINE_SYSTEM, DirectLLMBaseline, baseline_prompt
from medical_guidelines.benchmark import run_benchmark, to_markdown
from medical_guidelines.extract_rules import RuleBasedExtractor
from medical_guidelines.extraction import load_cases
from medical_guidelines.llm import FakeLLMClient, LLMError
from medical_guidelines.models import DecisionStatus as S
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3

CASES = load_cases()


@pytest.fixture(scope="module")
def rules_result():
    return run_benchmark(CASES, extractor=RuleBasedExtractor())


def test_dataset_size_and_splits():
    splits = [c.split for c in CASES.values()]
    assert 20 <= len(CASES) <= 30
    assert splits.count("heldout") >= 15 and set(splits) == {"dev", "heldout"}


def test_gold_facts_reproduce_every_label(rules_result):
    for split in ("dev", "heldout"):
        s = rules_result["splits"][split]
        assert s["decision_accuracy_gold_facts"]["accuracy"] == 1.0
        assert s["conflict_handling"]["rate"] == 1.0
        assert s["missing_fact_resolution"]["rate"] == 1.0
        assert s["counterfactuals"]["verified_flip_rate"] == 1.0
        assert s["template_faithfulness"]["rate"] == 1.0


def test_rule_extractor_dev_perfect(rules_result):
    assert rules_result["splits"]["dev"]["decision_accuracy_end_to_end"]["accuracy"] == 1.0


def test_rule_extractor_heldout_errors_are_safe_omissions(rules_result):
    """Safety property on held-out data: extraction errors are omissions (-> UNDETERMINED),
    never fabricated or wrong values that would yield a wrong determinate result."""
    ho = rules_result["splits"]["heldout"]
    assert all(": MISSED " in e for e in ho["extraction"]["errors"])
    assert ho["extraction"]["evidence_precision"] == 1.0
    wrong = [r for r in rules_result["rows"] if r["split"] == "heldout" and r["attribution"]]
    assert wrong and all(r["attribution"] == "EXTRACTION" and r["extracted_status"] == "UNDETERMINED" for r in wrong)


def test_markdown_report_renders(rules_result):
    md = to_markdown(rules_result)
    assert "pending clinical review" in md and "| Metric | dev | heldout | all |" in md


# --- direct LLM baseline -----------------------------------------------------


def test_baseline_gets_same_excerpt_and_notes():
    case = CASES["A"]
    prompt = baseline_prompt(ASCO_2_2, case.notes)
    assert ASCO_2_2.source.paraphrase in prompt and case.notes[0].text in prompt
    assert all(label in BASELINE_SYSTEM for label in ("APPLICABLE", "NOT_APPLICABLE", "UNDETERMINED", "CONFLICT"))


def test_baseline_decision_and_quote_grounding():
    fake = FakeLLMClient({"status": "APPLICABLE", "rationale": "r",
                          "evidence_quotes": ["postmenopausal", "ER 95%, PR 70%", "invented quote"]})
    d = DirectLLMBaseline(fake).decide(ASCO_2_2, CASES["A"].notes)
    assert d.status is S.APPLICABLE
    assert d.quotes_grounded == [True, True, False]
    assert d.quote_grounding_rate == pytest.approx(2 / 3)


def test_baseline_invalid_label_and_api_error_recorded():
    d = DirectLLMBaseline(FakeLLMClient({"status": "YES", "rationale": "", "evidence_quotes": []})).decide(
        ASCO_2_3, CASES["D"].notes)
    assert d.status is None and "invalid label" in d.error

    def boom(system, user):
        raise LLMError("rate limited")

    d = DirectLLMBaseline(FakeLLMClient(boom)).decide(ASCO_2_3, CASES["D"].notes)
    assert d.status is None and "rate limited" in d.error


def test_benchmark_with_fake_baseline_scores_against_expected():
    fake = FakeLLMClient({"status": "APPLICABLE", "rationale": "", "evidence_quotes": []})
    res = run_benchmark(CASES, baseline=DirectLLMBaseline(fake))
    rows = res["rows"]
    n_app = sum(r["expected"] == "APPLICABLE" for r in rows)
    acc = res["splits"]["all"]["decision_accuracy_baseline"]
    assert acc["correct"] == n_app and acc["n"] == len(rows)
    assert "Direct LLM" in to_markdown(res)


def test_benchmark_with_fake_llm_explanations_counts_fallbacks():
    fake = FakeLLMClient(text_response="Status: APPLICABLE\nThe patient should start therapy.")
    sub = {k: CASES[k] for k in ("A", "B")}
    res = run_benchmark(sub, explain_client=fake)
    s = res["splits"]["all"]
    assert s["llm_explanations_accepted"] == 0 and s["llm_explanations_rejected"] == 4
