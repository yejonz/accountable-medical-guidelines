import pytest

from medical_guidelines.decision import evaluate
from medical_guidelines.extract_rules import RuleBasedExtractor
from medical_guidelines.extraction import build_record, load_cases
from medical_guidelines.extraction_eval import evaluate_extractor
from medical_guidelines.grounding import ground
from medical_guidelines.models import DecisionStatus as S, Note, PatientRecord
from medical_guidelines.registry import DEFAULT_REGISTRY
from medical_guidelines.rules import ASCO_2_2

EX = RuleBasedExtractor()


def extract(text: str) -> PatientRecord:
    notes = (Note(note_id="n", note_type="t", text=text),)
    return PatientRecord(patient_id="x", notes=notes, assertions=EX.extract("x", notes, DEFAULT_REGISTRY))


def state(text: str) -> dict:
    g = ground(extract(text))
    out = {pid: f.value for pid, f in g.facts.items()}
    out.update({pid: "CONFLICT" for pid in g.conflicts})
    return out


def test_dev_fixtures_match_gold():
    """Development-set score: the extractor was written while looking at these fixtures."""
    dev = {cid: c for cid, c in load_cases().items() if c.split == "dev"}
    r = evaluate_extractor(EX, dev)
    assert r.errors == []
    assert (r.slot_accuracy, r.evidence_precision, r.evidence_recall, r.decision_agreement) == (1.0, 1.0, 1.0, 1.0)


def test_every_predicate_gets_an_assertion_and_missing_is_unresolved_not_false():
    rec = extract("Oncology consult. Stage II breast cancer.")
    assert {a.predicate_id for a in rec.assertions} == set(DEFAULT_REGISTRY.ids())
    assert state("Oncology consult. Stage II breast cancer.") == {"cancer_stage": "II"}


def test_family_history_is_not_patient_evidence():
    text = ("Family history: mother diagnosed with HER2-positive breast cancer while premenopausal. "
            "Her sister is enrolled in a clinical trial.")
    assert state(text) == {}


def test_age_alone_does_not_establish_menopause():
    assert "menopausal_status" not in state("63-year-old woman with stage IIA breast cancer.")


@pytest.mark.parametrize("text,value", [
    ("Patient is not enrolled in a clinical trial.", False),
    ("Patient is enrolled in a neoadjuvant clinical trial.", True),
    ("Patient declined clinical trial participation.", False),
])
def test_trial_negation(text, value):
    assert state(text)["in_clinical_trial"] is value


@pytest.mark.parametrize("text,value", [
    ("Oncologist documents no known contraindication to chemotherapy.", False),
    ("A clear contraindication to chemotherapy is documented.", True),
    ("Chemotherapy is clearly contraindicated given cardiomyopathy.", True),
])
def test_contraindication_negation(text, value):
    assert state(text)["chemo_contraindicated"] is value


def test_unclear_contraindication_stays_unresolved_with_evidence():
    rec = extract("Possible contraindication to chemotherapy discussed.")
    (a,) = [x for x in rec.assertions if x.predicate_id == "chemo_contraindicated"]
    assert a.status.value == "UNRESOLVED" and a.evidence


@pytest.mark.parametrize("text,pid", [
    ("Biopsy: HER2 IHC 2+, ISH pending.", "her2_negative"),
    ("Patient is perimenopausal.", "menopausal_status"),
    ("Biopsy: ER 0%.", "hr_positive"),
])
def test_equivocal_findings_unresolved(text, pid):
    assert pid not in state(text)


@pytest.mark.parametrize("text,expected", [
    ("Biopsy: ER 95%, PR 70%, HER2 IHC 1+.", {"hr_positive": True, "her2_negative": True}),
    ("Biopsy: ER 0%, PR 0%, HER2 IHC 3+.", {"hr_positive": False, "her2_negative": False}),
    ("Pathology: ER positive, PR negative, HER2 negative.", {"hr_positive": True, "her2_negative": True}),
    ("Pathology: ER/PR positive, HER2-negative.", {"hr_positive": True, "her2_negative": True}),
])
def test_receptor_conventions(text, expected):
    assert state(text) == expected


def test_neoadjuvant_chemo_not_confused_with_adjuvant():
    assert "adjuvant_chemo_recommended" not in state("Neoadjuvant chemotherapy was recommended by the tumor board.")


@pytest.mark.parametrize("text,value", [
    ("Adjuvant chemotherapy would not otherwise be recommended.", False),
    ("Adjuvant chemotherapy would otherwise be recommended.", True),
    ("Tumor board does not recommend adjuvant chemotherapy.", False),
])
def test_chemo_recommendation(text, value):
    assert state(text)["adjuvant_chemo_recommended"] is value


def test_contradictory_sections_surface_as_conflict():
    assert state("PATHOLOGY: HER2 IHC 1+. ADDENDUM: Outside review reports HER2 IHC 3+.")["her2_negative"] == "CONFLICT"


def test_section_headers_recorded():
    rec = extract("PATHOLOGY: HER2 IHC 1+. ASSESSMENT: Postmenopausal patient.")
    sections = {a.predicate_id: a.evidence[0].section for a in rec.assertions if a.evidence}
    assert sections == {"her2_negative": "PATHOLOGY", "menopausal_status": "ASSESSMENT"}


def test_end_to_end_from_raw_text():
    case = load_cases()["A"]
    assert evaluate(ASCO_2_2, build_record(case, EX)).status is S.APPLICABLE
