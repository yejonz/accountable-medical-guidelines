import os

import pytest

from medical_guidelines.decision import evaluate
from medical_guidelines.extract_llm import LLMExtractor, response_schema
from medical_guidelines.extraction import build_record, load_cases
from medical_guidelines.extraction_eval import evaluate_extractor
from medical_guidelines.llm import FakeLLMClient
from medical_guidelines.models import DecisionStatus as S
from medical_guidelines.pipeline import analyze
from medical_guidelines.registry import DEFAULT_REGISTRY
from medical_guidelines.rules import ASCO_2_2, ASCO_2_3, RULES
from medical_guidelines.verbalize import check_faithfulness, explain, verbalize

CASES = load_cases()


def item(pid, value, quote, note_id="consult", kind="DIRECT", derivation="", status="OBSERVED"):
    return {"predicate_id": pid, "status": status, "value": value, "note_id": note_id, "quote": quote,
            "observation_kind": kind, "derivation": derivation}


CASE_A_ITEMS = [
    item("cancer_stage", "II", "stage IIA"),
    item("hr_positive", "true", "ER 95%, PR 70%", kind="INTERPRETED", derivation="ER/PR >= 1%"),
    item("her2_negative", "true", "HER2 IHC 1+", kind="INTERPRETED", derivation="IHC 1+ is negative"),
    item("menopausal_status", "post", "postmenopausal"),
    item("adjuvant_chemo_recommended", "false", "adjuvant chemotherapy would not otherwise be recommended"),
    item("in_clinical_trial", "", "", kind="NONE", status="UNRESOLVED"),
]


def test_schema_restricts_predicates_to_registry():
    enum = response_schema(DEFAULT_REGISTRY)["properties"]["assertions"]["items"]["properties"]["predicate_id"]["enum"]
    assert enum == list(DEFAULT_REGISTRY.ids())


def test_valid_output_gets_code_computed_offsets():
    ex = LLMExtractor(FakeLLMClient({"assertions": CASE_A_ITEMS}))
    rec = build_record(CASES["A"], ex)  # build_record re-validates every evidence span
    assert ex.last_rejections == []
    assert evaluate(ASCO_2_2, rec).status is S.APPLICABLE
    trial = [a for a in rec.assertions if a.predicate_id == "in_clinical_trial"]
    assert [a.status.value for a in trial] == ["UNRESOLVED"]


@pytest.mark.parametrize("bad,reason", [
    (item("menopausal_status", "POST", "documented postmenopausal for 12 years"), "not found verbatim"),
    (item("menopausal_status", "PERI", "postmenopausal"), "invalid value"),
    (item("hr_positive", "maybe", "ER 95%, PR 70%"), "invalid value"),
    (item("not_a_predicate", "true", "stage IIA"), "unknown predicate"),
    (item("cancer_stage", "II", "stage IIA", note_id="nope"), "not found verbatim"),
])
def test_invalid_items_are_rejected_not_used(bad, reason):
    ex = LLMExtractor(FakeLLMClient({"assertions": [bad]}))
    rec = build_record(CASES["A"], ex)
    assert len(ex.last_rejections) == 1 and reason in ex.last_rejections[0].reason
    assert all(a.status.value == "UNRESOLVED" for a in rec.assertions)
    assert evaluate(ASCO_2_2, rec).status is S.UNDETERMINED


def test_ambiguous_quote_rejected():
    from medical_guidelines.models import Note
    ex = LLMExtractor(FakeLLMClient({"assertions": [item("menopausal_status", "PRE", "premenopausal")]}))
    notes = (Note(note_id="consult", note_type="t", text="Sister premenopausal at diagnosis. Patient premenopausal."),)
    ex.extract("x", notes, DEFAULT_REGISTRY)
    assert "ambiguous" in ex.last_rejections[0].reason


def test_llm_conflict_sides_preserved():
    items = [item("menopausal_status", "POST", "postmenopausal"),
             item("menopausal_status", "PRE", "premenopausal", note_id="specialist")] + CASE_A_ITEMS[:3]
    rec = build_record(CASES["F"], LLMExtractor(FakeLLMClient({"assertions": items})))
    assert evaluate(ASCO_2_2, rec).status is S.CONFLICT


def test_fake_llm_scored_by_extraction_eval():
    ex = LLMExtractor(FakeLLMClient({"assertions": CASE_A_ITEMS}))
    r = evaluate_extractor(ex, {"A": CASES["A"]})
    assert r.slot_accuracy == 1.0 and r.decision_agreement == 1.0


# --- explanations -------------------------------------------------------------


@pytest.mark.parametrize("cid", sorted(CASES))
def test_template_explanations_pass_faithfulness(cid):
    for rule in RULES.values():
        rep = analyze(rule, build_record(CASES[cid]))
        assert check_faithfulness(verbalize(rep), rep) == []


def rep(cid, rule):
    return analyze(rule, build_record(CASES[cid]))


GOOD_A = ('Status: APPLICABLE\nThe patient is documented as "postmenopausal" with "stage IIA" disease; '
          'per the paraphrased guideline neoadjuvant endocrine therapy may be offered.\n'
          'Educational prototype on synthetic data; not medical advice.')


def test_faithful_llm_explanation_accepted():
    e = explain(rep("A", ASCO_2_2), FakeLLMClient(text_response=GOOD_A))
    assert e.source == "llm" and e.violations == ()


@pytest.mark.parametrize("cid,rule,text,violation", [
    ("A", ASCO_2_2, GOOD_A.replace("Status: APPLICABLE", "Status: NOT_APPLICABLE"), "solver status"),
    ("A", ASCO_2_2, GOOD_A.replace("Status: APPLICABLE\n", ""), "missing"),
    ("A", ASCO_2_2, GOOD_A.replace("may be offered", "should be offered"), "should"),
    ("A", ASCO_2_2, GOOD_A + "\nThe patient should start letrozole.", "directive"),
    ("A", ASCO_2_2, GOOD_A.replace('"stage IIA"', '"stage IIA, grade 2"'), "quoted text"),
    ("E", ASCO_2_3, "Status: NOT_APPLICABLE\nBecause chemo is contraindicated, neoadjuvant endocrine therapy "
                    "should be offered.", "directive"),
    ("B", ASCO_2_2, "Status: UNDETERMINED\nadjuvant_chemo_recommended = false, so it is pending.", "unresolved"),
])
def test_unfaithful_llm_explanation_falls_back_to_template(cid, rule, text, violation):
    report = rep(cid, rule)
    e = explain(report, FakeLLMClient(text_response=text))
    assert e.source == "template_fallback"
    assert any(violation in v for v in e.violations), e.violations
    assert e.text == verbalize(report)


def test_quoting_other_report_fields_is_allowed():
    text = GOOD_A + '\nEvidence is from note "consult"; see "ASCO 1.1-1.2".'
    assert explain(rep("A", ASCO_2_2), FakeLLMClient(text_response=text)).source == "llm"


def test_2_3_routine_non_offer_wording_allowed():
    text = ("Status: APPLICABLE\nPer the paraphrased guideline, neoadjuvant endocrine therapy should not routinely "
            "be offered outside a clinical trial.\nEducational prototype on synthetic data; not medical advice.")
    assert explain(rep("D", ASCO_2_3), FakeLLMClient(text_response=text)).source == "llm"


@pytest.mark.skipif(os.environ.get("RUN_LIVE_LLM") != "1", reason="live API test; set RUN_LIVE_LLM=1")
def test_live_llm_extractor_case_a():  # pragma: no cover
    from medical_guidelines.llm import AnthropicClient
    ex = LLMExtractor(AnthropicClient())
    r = evaluate_extractor(ex, {"A": CASES["A"]})
    assert r.decision_agreement == 1.0


@pytest.mark.parametrize("extra,accepted", [
    ('\nThe modality is "may be offered." It is not a "should" or "must."', True),   # punctuation, modality words
    ('\nSee the "Population Scope" claim; this is "Permissive, not a mandate."', True),  # case / underscores
    ('\nThis does **not** mean the guideline positively recommends neoadjuvant therapy.', True),  # markdown
    ('\nThe note says "stage IV".', False),                                             # fabricated short quote
    ('\nIt requires "adjuvant chemotherapy not otherwise recommended".', False),         # paraphrase in quotes
])
def test_checker_normalization(extra, accepted):
    e = explain(rep("A", ASCO_2_2), FakeLLMClient(text_response=GOOD_A + extra))
    assert (e.source == "llm") is accepted, e.violations
