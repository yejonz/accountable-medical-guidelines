import pytest
from pydantic import ValidationError

from medical_guidelines import formula as F
from medical_guidelines.grounding import EvidenceError, ground
from medical_guidelines.models import Assertion, Evidence, Note, PatientRecord, Predicate
from medical_guidelines.registry import DEFAULT_REGISTRY
from medical_guidelines.rules import RULES

EV = Evidence(note_id="n1", quote="postmenopausal", offset_start=0, offset_end=14)


def test_unknown_is_not_a_clinical_enum_value():
    with pytest.raises(ValidationError):
        Predicate(id="x", type="ENUM", domain=("PRE", "POST", "UNKNOWN"), definition="d")


def test_registry_has_no_unknown_values():
    for p in DEFAULT_REGISTRY:
        assert "UNKNOWN" not in [v.upper() for v in (p.domain or ())]


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(status="OBSERVED", value=True, observation_kind="DIRECT"),  # no evidence
        dict(status="OBSERVED", value=None, observation_kind="DIRECT", evidence=(EV,)),  # no value
        dict(status="OBSERVED", value=True, evidence=(EV,)),  # no observation kind
        dict(status="OBSERVED", value=True, observation_kind="INTERPRETED", evidence=(EV,)),  # no derivation
        dict(status="UNRESOLVED", value=False),  # unresolved must not carry a value
        dict(status="IMPUTED", value=True),  # no policy
        dict(status="CONFLICT", value=True),  # derived status only
    ],
)
def test_assertion_validation(kwargs):
    with pytest.raises(ValidationError):
        Assertion(assertion_id="a", predicate_id="hr_positive", **kwargs)


def test_evidence_offsets_must_match_quote_length():
    with pytest.raises(ValidationError):
        Evidence(note_id="n1", quote="abc", offset_start=0, offset_end=5)


def _record(assertion, text="postmenopausal woman"):
    return PatientRecord(patient_id="p", notes=(Note(note_id="n1", note_type="t", text=text),),
                         assertions=(assertion,))


def test_quote_must_match_note_text():
    a = Assertion(assertion_id="a", predicate_id="menopausal_status", status="OBSERVED", value="POST",
                  observation_kind="DIRECT", evidence=(EV,))
    ground(_record(a))
    with pytest.raises(EvidenceError):
        ground(_record(a, text="premenopausal woman..."))


def test_values_validated_against_registry():
    a = Assertion(assertion_id="a", predicate_id="menopausal_status", status="OBSERVED", value="PERI",
                  observation_kind="DIRECT", evidence=(EV,))
    with pytest.raises(ValueError):
        ground(_record(a))
    b = Assertion(assertion_id="b", predicate_id="not_a_predicate", status="UNRESOLVED")
    with pytest.raises(KeyError):
        ground(_record(b))


def test_rules_validate_and_reference_only_registry_predicates():
    for rule in RULES.values():
        rule.validate()
        assert set(rule.predicates()) <= set(DEFAULT_REGISTRY.ids())


def test_formula_validation_rejects_bad_values():
    with pytest.raises(ValueError):
        F.validate(F.Eq("cancer_stage", "V"), DEFAULT_REGISTRY)
    with pytest.raises(ValueError):
        F.validate(F.Eq("hr_positive", "yes"), DEFAULT_REGISTRY)
    with pytest.raises(KeyError):
        F.validate(F.Ref("missing"), DEFAULT_REGISTRY, {})
