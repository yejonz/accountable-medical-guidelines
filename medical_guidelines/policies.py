"""Named, switchable reasoning policies.

The default pipeline imputes nothing: undocumented facts stay unknown and a
contradiction on a relevant predicate is reported as CONFLICT. Each policy
here relaxes one of those defaults in a *visible* way:

* Imputation policies add ``IMPUTED`` assertions (labelled with the policy ID,
  with evidence spans where the policy relies on note text). They fire only
  when the predicate has no value-bearing assertion, so they never override or
  contradict an observation. Grounding uses them only when the policy is enabled.
* The report policy changes how a non-pivotal CONFLICT is headlined; the
  conflict, both evidence spans and the unsat core stay in the report.

None of these is endorsed by default. Their clinical appropriateness is an open
question for mentor/clinician review; ``source`` records the convention each one
mirrors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from .decision import _pick_interpretation, evaluate
from .extract_rules import _FAMILY, sentences
from .models import (
    Assertion,
    AssertionStatus,
    DecisionReport,
    DecisionStatus,
    Evidence,
    PatientRecord,
)
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import Rule


@dataclass(frozen=True)
class Policy:
    id: str
    kind: str  # "IMPUTATION" | "REPORTING"
    summary: str
    source: str
    predicate_id: str | None = None
    impute: Callable[[PatientRecord], list[Assertion]] | None = None


def _has_value(record: PatientRecord, pid: str) -> bool:
    return any(a.predicate_id == pid and a.value is not None for a in record.assertions)


def _has_evidence(record: PatientRecord, pid: str) -> bool:
    return any(a.predicate_id == pid and a.evidence for a in record.assertions)


def _patient_sentences(record: PatientRecord):
    for note in record.notes:
        for s in sentences(note):
            if not _FAMILY.search(s.text):
                yield note, s


def _find(record: PatientRecord, pattern: re.Pattern):
    hits = []
    for note, s in _patient_sentences(record):
        for m in pattern.finditer(s.text):
            hits.append((note, s, m))
    return hits


def _ev(note, s, m, group=0) -> Evidence:
    start, end = s.start + m.start(group), s.start + m.end(group)
    return Evidence(note_id=note.note_id, section=s.section, quote=note.text[start:end],
                    offset_start=start, offset_end=end)


def _imputed(policy_id: str, pid: str, value, derivation: str, evidence=()) -> Assertion:
    return Assertion(assertion_id=f"policy::{policy_id}::{pid}", predicate_id=pid,
                     status=AssertionStatus.IMPUTED, value=value, policy_id=policy_id,
                     evidence=tuple(evidence), derivation=derivation)


_AGE = re.compile(r"\b(\d{2,3})(?:-year-old|\s+y/o\b|\s*(?:yo|F)\b)", re.I)


def _impute_age(record: PatientRecord) -> list[Assertion]:
    if _has_value(record, "menopausal_status") or _has_evidence(record, "menopausal_status"):
        return []
    hits = _find(record, _AGE)
    ages = {int(m.group(1)) for _, _, m in hits}
    if len(ages) != 1 or next(iter(ages)) < 60:
        return []  # no age, conflicting ages, or under 60: nothing imputed
    note, s, m = hits[0]
    return [_imputed("MENOPAUSE_AGE_60", "menopausal_status", "POST",
                     f"menopausal status undocumented; age {m.group(1)} >= 60 treated as postmenopausal",
                     [_ev(note, s, m)])]


_OOPH = re.compile(r"\bbilateral\s+(?:salpingo-)?oophorectomy\b", re.I)


def _impute_oophorectomy(record: PatientRecord) -> list[Assertion]:
    if _has_value(record, "menopausal_status"):
        return []
    hits = _find(record, _OOPH)
    if not hits:
        return []
    note, s, m = hits[0]
    return [_imputed("MENOPAUSE_BILATERAL_OOPHORECTOMY", "menopausal_status", "POST",
                     "prior bilateral oophorectomy treated as postmenopausal", [_ev(note, s, m)])]


_PERI = re.compile(r"\bperi-?menopausal\b", re.I)


def _impute_peri(record: PatientRecord) -> list[Assertion]:
    if _has_value(record, "menopausal_status"):
        return []
    hits = _find(record, _PERI)
    if not hits:
        return []
    note, s, m = hits[0]
    return [_imputed("PERIMENOPAUSAL_AS_PRE", "menopausal_status", "PRE",
                     "perimenopausal (still menstruating) treated as premenopausal", [_ev(note, s, m)])]


def _absent_default(policy_id: str, pid: str, value, why: str):
    def fn(record: PatientRecord) -> list[Assertion]:
        # Fires only when the notes say nothing at all about the predicate (no value and no evidence span,
        # so an ambiguous mention such as a "relative contraindication" still blocks it).
        if _has_value(record, pid) or _has_evidence(record, pid):
            return []
        return [_imputed(policy_id, pid, value, why)]
    return fn


POLICIES: dict[str, Policy] = {p.id: p for p in (
    Policy("MENOPAUSE_AGE_60", "IMPUTATION",
           "If menopausal status is undocumented and the note gives an age of 60 or older, treat as postmenopausal.",
           "Mirrors the 'age >= 60' criterion of the NCCN Breast Cancer Guidelines, 'Definition of Menopause' (verified via secondary sources quoting it: SEOM 2018 guideline Table 5, Clin Transl Oncol 2019;21:31-45, doi:10.1007/s12094-018-02010-w).",
           "menopausal_status", _impute_age),
    Policy("MENOPAUSE_BILATERAL_OOPHORECTOMY", "IMPUTATION",
           "If menopausal status is not stated but a prior bilateral oophorectomy is documented, treat as postmenopausal.",
           "Mirrors the 'prior bilateral oophorectomy' criterion of the NCCN Breast Cancer Guidelines, 'Definition of Menopause' (verified via secondary sources quoting it: SEOM 2018 guideline Table 5, Clin Transl Oncol 2019;21:31-45, doi:10.1007/s12094-018-02010-w). "
           "Discovered from the direct LLM's behaviour on policy probe P5, after predictions were frozen.",
           "menopausal_status", _impute_oophorectomy),
    Policy("PERIMENOPAUSAL_AS_PRE", "IMPUTATION",
           "Treat a documented 'perimenopausal' status as premenopausal.",
           "No authoritative source found; an informal convention only (ABC5 groups pre- and perimenopausal women only in the advanced, ovarian-suppression setting).",
           "menopausal_status", _impute_peri),
    Policy("TRIAL_ABSENT_MEANS_NOT_ENROLLED", "IMPUTATION",
           "If the notes never mention a clinical trial, treat the patient as not enrolled.",
           "Pragmatic documentation assumption; mirrors the direct-LLM baseline's behaviour.",
           "in_clinical_trial",
           _absent_default("TRIAL_ABSENT_MEANS_NOT_ENROLLED", "in_clinical_trial", False,
                           "no mention of a clinical trial; treated as not enrolled")),
    Policy("CONTRAINDICATION_ABSENT_MEANS_NONE", "IMPUTATION",
           "If the notes never mention a chemotherapy contraindication, treat as no clear contraindication.",
           "Pragmatic documentation assumption; mirrors the direct-LLM baseline's behaviour.",
           "chemo_contraindicated",
           _absent_default("CONTRAINDICATION_ABSENT_MEANS_NONE", "chemo_contraindicated", False,
                           "no mention of a chemotherapy contraindication; treated as none")),
    Policy("CONFLICT_ROBUST_HEADLINE", "REPORTING",
           "If every resolution of a conflict gives the same result, headline that result (conflict kept as a warning).",
           "Reporting convenience; the default keeps CONFLICT to force human review.",
           None, None),
)}

IMPUTATION_ORDER = [p.id for p in POLICIES.values() if p.kind == "IMPUTATION"]


def apply_imputation(record: PatientRecord, policy_ids: Iterable[str]) -> PatientRecord:
    extra: list[Assertion] = []
    for pid in IMPUTATION_ORDER:
        if pid in policy_ids:
            extra += POLICIES[pid].impute(record)
    if not extra:
        return record
    return record.model_copy(update={"assertions": record.assertions + tuple(extra)})


def evaluate_with_policies(
    rule: Rule,
    record: PatientRecord,
    policy_ids: Iterable[str] = (),
    registry: PredicateRegistry = DEFAULT_REGISTRY,
) -> DecisionReport:
    policy_ids = frozenset(policy_ids)
    unknown = policy_ids - set(POLICIES)
    if unknown:
        raise KeyError(f"unknown policies: {sorted(unknown)}")
    rec = apply_imputation(record, policy_ids)
    report = evaluate(rule, rec, registry, enabled_policies=policy_ids & set(IMPUTATION_ORDER))
    notes = [f"Policy enabled: {p} - {POLICIES[p].summary}" for p in sorted(policy_ids)]
    if "CONFLICT_ROBUST_HEADLINE" in policy_ids and report.status is DecisionStatus.CONFLICT \
            and report.conflict_robust_status is not None:
        robust = report.conflict_robust_status
        claim_status = {c.claim_id: c.status for c in report.claims}
        claim_status[rule.primary_claim] = robust
        conflicted = ", ".join(c.predicate_id for c in report.conflicts)
        notes.append(f"Headline {robust.value} under CONFLICT_ROBUST_HEADLINE: every resolution of the conflict on "
                     f"{conflicted} gives {robust.value}. The contradictory evidence is kept below and still needs review.")
        report = report.model_copy(update={"status": robust,
                                           "interpretation": _pick_interpretation(rule, claim_status)})
    return report.model_copy(update={"assumptions": report.assumptions + tuple(notes)})
