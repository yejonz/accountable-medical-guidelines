import json

import pytest

from medical_guidelines import cli
from medical_guidelines.decision import evaluate
from medical_guidelines.extraction import build_record, load_cases, load_gold_assertions
from medical_guidelines.models import Modality, REVIEW_STATUS_PROVISIONAL
from medical_guidelines.rules import get_rule
from medical_guidelines.verbalize import verbalize

CASES = load_cases()
PAIRS = [(cid, rid) for cid, c in CASES.items() for rid in sorted(c.expected)]


def test_core_handoff_cases_present():
    assert {"A", "B", "C", "D", "E", "F"} <= set(CASES)


@pytest.mark.parametrize("case_id,rule_id", PAIRS)
def test_fixture_expectations(case_id, rule_id):
    want = CASES[case_id].expected[rule_id]
    r = evaluate(get_rule(rule_id), build_record(CASES[case_id]))
    assert r.status.value == want["status"]
    got_claims = {c.claim_id: c.status.value for c in r.claims}
    for cid, st in want["claims"].items():
        assert got_claims[cid] == st, cid
    assert sorted(u.predicate_id for u in r.unresolved_predicates) == want["unresolved_predicates"]
    assert sorted(c.predicate_id for c in r.conflicts) == want["conflicted_predicates"]
    if "conflict_resolution_statuses" in want:
        assert sorted(x.status.value for x in r.conflict_resolutions) == want["conflict_resolution_statuses"]
        robust = r.conflict_robust_status.value if r.conflict_robust_status else None
        assert robust == want["conflict_robust_status"]


def test_case_b_and_c_are_minimal_edits_of_a():
    a, b, c = (next(n.text for n in CASES[k].notes) for k in "ABC")
    assert "Multidisciplinary oncology assessment" not in b
    assert "would otherwise be recommended" in c and "not otherwise" not in c
    assert len(a) > len(b)


def test_all_gold_evidence_matches_note_text():
    gold = load_gold_assertions()
    for cid, case in CASES.items():
        notes = {n.note_id: n.text for n in case.notes}
        for a in gold[cid]:
            for e in a.evidence:
                assert notes[e.note_id][e.offset_start : e.offset_end] == e.quote


def test_case_k_gold_avoids_family_history_and_negated_sentence():
    case = CASES["K"]
    text = case.notes[0].text
    fam_start = text.index("Family history:")
    fam_end = text.index(".", fam_start) + 1
    neg_start = text.index("No evidence of distant metastasis")
    neg_end = text.index(".", neg_start) + 1
    for a in load_gold_assertions()["K"]:
        for e in a.evidence:
            assert e.offset_end <= fam_start or e.offset_start >= fam_end, a.assertion_id
            assert e.offset_end <= neg_start or e.offset_start >= neg_end, a.assertion_id


def test_case_c_mentions_2_1_only_as_unevaluated_context():
    r = evaluate(get_rule("ASCO-2.2"), build_record(CASES["C"]))
    assert "2.1" in r.interpretation and "NOT evaluated" in r.interpretation


def test_report_provenance_and_review_flags():
    r = evaluate(get_rule("ASCO-2.2"), build_record(CASES["A"]))
    assert r.review_status == REVIEW_STATUS_PROVISIONAL
    assert r.source["paraphrase_is_not_a_quotation"] is True
    assert r.source["verbatim_verified"] is False
    assert r.source_version == "ASCO 2026.1.0"
    assert r.solver["backend"] == "z3"
    assert {f.predicate_id for f in r.evidence_trace} == set(get_rule("ASCO-2.2").predicates())
    assert any("hr_positive" in a and "interpreted" in a for a in r.assumptions)


def test_modalities_are_distinct():
    assert get_rule("ASCO-2.2").modality is Modality.MAY_OFFER
    assert get_rule("ASCO-2.3").modality is Modality.SHOULD_NOT_ROUTINELY_OFFER


FORBIDDEN_POSITIVE = ["should be offered", "must be offered", "is recommended to receive", "treatment_recommended"]


@pytest.mark.parametrize("case_id,rule_id", PAIRS)
def test_verbalization_never_upgrades_modality(case_id, rule_id):
    r = evaluate(get_rule(rule_id), build_record(CASES[case_id]))
    text = verbalize(r)
    low = text.lower()
    for phrase in FORBIDDEN_POSITIVE:
        assert phrase not in low
    assert r.status.value in text
    assert "not a treatment recommendation" in low


def test_2_2_applicable_text_is_permissive():
    text = verbalize(evaluate(get_rule("ASCO-2.2"), build_record(CASES["A"])))
    assert "MAY be offered" in text and "not a mandate" in text


def test_2_3_exception_text_disclaims_positive_recommendation():
    for cid in ("E", "L"):
        r = evaluate(get_rule("ASCO-2.3"), build_record(CASES[cid]))
        assert "exception clause" in r.interpretation
        assert "does NOT mean the guideline positively recommends" in r.interpretation


def test_cli_json(capsys):
    assert cli.main(["--case", "A", "--rule", "ASCO-2.2"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "APPLICABLE"
    assert out["statement_modality"] == "MAY_OFFER"
    assert out["review_status"] == REVIEW_STATUS_PROVISIONAL


def test_cli_all_has_no_mismatches(capsys):
    assert cli.main(["--all"]) == 0
    assert "MISMATCH" not in capsys.readouterr().out
