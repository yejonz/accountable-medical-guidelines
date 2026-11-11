"""Build structured patient records directly (no extraction) for solver tests."""

from __future__ import annotations

from medical_guidelines.models import Assertion, Evidence, Note, PatientRecord


def make_record(*facts, unresolved=(), imputed=(), patient_id="unit") -> PatientRecord:
    """facts: (predicate_id, value) or (predicate_id, value, note_id) tuples.

    A synthetic note line is generated per fact so every OBSERVED assertion has a
    real evidence span with exact offsets.
    """
    notes: dict[str, str] = {}
    assertions = []
    for i, f in enumerate(facts):
        pid, value, nid = (f + ("n1",))[:3]
        line = f"{pid} documented as {value}."
        start = len(notes.get(nid, ""))
        notes[nid] = notes.get(nid, "") + line + " "
        assertions.append(
            Assertion(
                assertion_id=f"a{i}",
                predicate_id=pid,
                status="OBSERVED",
                value=value,
                observation_kind="DIRECT",
                evidence=(Evidence(note_id=nid, quote=line, offset_start=start, offset_end=start + len(line)),),
            )
        )
    for j, pid in enumerate(unresolved):
        assertions.append(Assertion(assertion_id=f"u{j}", predicate_id=pid, status="UNRESOLVED"))
    for k, (pid, value, policy) in enumerate(imputed):
        assertions.append(
            Assertion(assertion_id=f"i{k}", predicate_id=pid, status="IMPUTED", value=value, policy_id=policy)
        )
    if not notes:
        notes["n1"] = "(empty)"
    return PatientRecord(
        patient_id=patient_id,
        notes=tuple(Note(note_id=k, note_type="unit", text=v) for k, v in notes.items()),
        assertions=tuple(assertions),
    )


FULL_2_2 = (
    ("menopausal_status", "POST"),
    ("cancer_stage", "II"),
    ("hr_positive", True),
    ("her2_negative", True),
    ("adjuvant_chemo_recommended", False),
)

SCOPE_2_3 = (
    ("menopausal_status", "PRE"),
    ("cancer_stage", "II"),
    ("hr_positive", True),
    ("her2_negative", True),
)


def without(facts, pid):
    return tuple(f for f in facts if f[0] != pid)


def replace(facts, pid, value):
    return tuple((p, value if p == pid else v) for p, v in facts)
