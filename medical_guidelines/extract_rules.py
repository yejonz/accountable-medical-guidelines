"""Deterministic, registry-targeted patient-fact extractor (PParse-like baseline).

Only the registry's predicate IDs are produced. Every value-bearing assertion
cites an exact span of the note. Safety behaviour:

* sentences about relatives (family history) are never used as patient evidence;
* explicit negations ("not enrolled", "no known contraindication") are handled
  per pattern rather than by keyword presence;
* ambiguous findings (HER2 IHC 2+, perimenopausal, a contraindication not stated
  as *clear*, a single negative receptor) become UNRESOLVED with their span;
* a predicate with no matching documentation becomes UNRESOLVED (never False).

Assay conventions (ER/PR >= 1% => positive; HER2 IHC 0/1+ => negative, 3+ =>
positive, 2+ => equivocal) mirror the gold labels and are pending clinical review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Assertion, AssertionStatus, Evidence, Note, ObservationKind
from .registry import PredicateRegistry

PENDING = "(convention pending clinical review)"


@dataclass(frozen=True)
class Sentence:
    note_id: str
    start: int
    end: int
    text: str
    section: str | None


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
_HEADER = re.compile(r"^([A-Z][A-Z ]{2,}):\s*")
_FAMILY = re.compile(
    r"^\s*family history\b|\b(mother|sister|aunt|grandmother|daughter|cousin|father|brother|niece)\b", re.I
)


def sentences(note: Note) -> list[Sentence]:
    out, pos, section = [], 0, None
    for piece in _SENT_SPLIT.split(note.text):
        start = note.text.index(piece, pos)
        pos = start + len(piece)
        m = _HEADER.match(piece)
        if m:
            section = m.group(1).strip()
        out.append(Sentence(note.note_id, start, pos, piece, section))
    return out


@dataclass(frozen=True)
class Finding:
    predicate_id: str
    value: object  # None => UNRESOLVED-with-evidence
    kind: ObservationKind | None
    derivation: str | None
    start: int  # absolute offsets in the note
    end: int


def _span(s: Sentence, m: re.Match, group: int = 0) -> tuple[int, int]:
    return s.start + m.start(group), s.start + m.end(group)


def _whole(s: Sentence) -> tuple[int, int]:
    return s.start, s.end


# --- per-predicate matchers ---------------------------------------------------

_STAGE = re.compile(r"\bstage\s+(IV|III|II|I)([ABC]\d?)?\b", re.I)


def _stage(s: Sentence):
    for m in _STAGE.finditer(s.text):
        group, sub = m.group(1).upper(), m.group(2)
        deriv = f"substage {group}{sub.upper()} normalized to stage group {group}" if sub else None
        yield Finding("cancer_stage", group, ObservationKind.DIRECT, deriv, *_span(s, m))


_MENO = re.compile(r"\b(pre|post|peri)-?menopausal\b", re.I)


def _meno(s: Sentence):
    for m in _MENO.finditer(s.text):
        kind = m.group(1).lower()
        if kind == "peri":
            yield Finding("menopausal_status", None, None,
                          "perimenopausal is not in the registry domain {PRE, POST}; needs review", *_span(s, m))
        else:
            yield Finding("menopausal_status", kind.upper() if kind == "pre" else "POST", ObservationKind.DIRECT,
                          None, *_span(s, m))


_RECEPTOR = re.compile(r"\b(ER/PR|ER|PR)\s*(?:(\d{1,3})\s*%|(positive|negative|\+|-)(?![\w]))", re.I)


def _hr(s: Sentence):
    ms = list(_RECEPTOR.finditer(s.text))
    if not ms:
        return
    results = {}  # receptor -> bool positive
    worded = True
    for m in ms:
        name = m.group(1).upper()
        if m.group(2) is not None:
            positive = int(m.group(2)) >= 1
            worded = False
        else:
            positive = m.group(3).lower() in ("positive", "+")
        for r in (("ER", "PR") if name == "ER/PR" else (name,)):
            results[r] = positive
    start, end = s.start + ms[0].start(), s.start + ms[-1].end()
    summary = ", ".join(f"{k} {'+' if v else '-'}" for k, v in results.items())
    if any(results.values()):
        uniform = worded and all(results.values())
        yield Finding("hr_positive", True, ObservationKind.DIRECT if uniform else ObservationKind.INTERPRETED,
                      None if uniform else f"{summary}: any receptor >= 1%/positive interpreted as HR-positive {PENDING}",
                      start, end)
    elif {"ER", "PR"} <= set(results):
        yield Finding("hr_positive", False, ObservationKind.DIRECT if worded else ObservationKind.INTERPRETED,
                      None if worded else f"{summary}: ER and PR < 1% interpreted as HR-negative {PENDING}", start, end)
    else:
        yield Finding("hr_positive", None, None, f"only {summary} documented; HR status needs both receptors",
                      start, end)


_HER2_IHC = re.compile(r"\bHER2\s+IHC\s*(0|1\+|2\+|3\+)", re.I)
_HER2_WORD = re.compile(r"\bHER2[\s-]+(negative|positive)\b", re.I)


def _her2(s: Sentence):
    for m in _HER2_IHC.finditer(s.text):
        score = m.group(1)
        if score == "2+":
            yield Finding("her2_negative", None, None, "HER2 IHC 2+ is equivocal; ISH result needed", *_span(s, m))
        else:
            neg = score in ("0", "1+")
            yield Finding("her2_negative", neg, ObservationKind.INTERPRETED,
                          f"HER2 IHC {score} interpreted as HER2-{'negative' if neg else 'positive'} {PENDING}",
                          *_span(s, m))
    for m in _HER2_WORD.finditer(s.text):
        yield Finding("her2_negative", m.group(1).lower() == "negative", ObservationKind.DIRECT, None, *_span(s, m))


_CHEMO_REC = re.compile(
    r"\badjuvant chemotherapy\s+(?:would|is|was|will)\s+(not\s+)?(?:otherwise\s+)?(?:be\s+)?recommended", re.I
)
_CHEMO_REC2 = re.compile(r"\b(does not |do not |did not )?recommends?\s+adjuvant chemotherapy\b", re.I)


def _chemo_rec(s: Sentence):
    for m in _CHEMO_REC.finditer(s.text):
        yield Finding("adjuvant_chemo_recommended", m.group(1) is None, ObservationKind.DIRECT, None, *_span(s, m))
    for m in _CHEMO_REC2.finditer(s.text):
        yield Finding("adjuvant_chemo_recommended", m.group(1) is None, ObservationKind.DIRECT, None, *_span(s, m))


_TRIAL = re.compile(r"\b(?:(not|never)\s+(?:currently\s+)?)?enrolled\s+(?:in|on)\b[^.]*?\b(?:clinical\s+)?trial\b", re.I)
_TRIAL_DECLINED = re.compile(r"\bdeclined\b[^.]*\btrial\b", re.I)


def _trial(s: Sentence):
    for m in _TRIAL.finditer(s.text):
        yield Finding("in_clinical_trial", m.group(1) is None, ObservationKind.DIRECT, None, *_whole(s))
    if _TRIAL_DECLINED.search(s.text):
        yield Finding("in_clinical_trial", False, ObservationKind.INTERPRETED,
                      "declined trial participation interpreted as not in a clinical trial", *_whole(s))


_CONTRA_NO = re.compile(r"\bno\s+(?:known\s+)?contraindications?\s+to\s+chemotherapy\b", re.I)
_CONTRA_CLEAR = re.compile(
    r"\bclear(?:ly)?\s+contraindicat\w*\b[^.]*\bchemotherapy\b|\bchemotherapy\s+is\s+clearly\s+contraindicated\b", re.I
)
_CONTRA_ANY = re.compile(r"\bcontraindicat\w*\b[^.]*\bchemotherapy\b|\bchemotherapy\b[^.]*\bcontraindicated\b", re.I)


def _contra(s: Sentence):
    m = _CONTRA_NO.search(s.text)
    if m:
        yield Finding("chemo_contraindicated", False, ObservationKind.INTERPRETED,
                      "documented absence of a (known) contraindication taken as chemo_contraindicated=False "
                      "(pending mentor review)", *_whole(s))
        return
    if _CONTRA_CLEAR.search(s.text):
        yield Finding("chemo_contraindicated", True, ObservationKind.DIRECT, None, *_whole(s))
    elif _CONTRA_ANY.search(s.text):
        yield Finding("chemo_contraindicated", None, None,
                      "contraindication mentioned but not documented as clear; needs review", *_whole(s))


MATCHERS = (_stage, _meno, _hr, _her2, _chemo_rec, _trial, _contra)


class RuleBasedExtractor:
    name = "rules"

    def extract(self, case_id: str, notes: tuple[Note, ...], registry: PredicateRegistry) -> tuple[Assertion, ...]:
        findings: list[tuple[Finding, Sentence]] = []
        for note in notes:
            for s in sentences(note):
                if _FAMILY.search(s.text):
                    continue  # relatives' history is never patient evidence
                for matcher in MATCHERS:
                    findings.extend((f, s) for f in matcher(s))

        out: list[Assertion] = []
        counts: dict[str, int] = {}
        seen = set()
        for f, s in findings:
            key = (f.predicate_id, f.value, s.note_id, f.start, f.end)
            if key in seen:
                continue
            seen.add(key)
            n = counts[f.predicate_id] = counts.get(f.predicate_id, 0) + 1
            text = next(x for x in notes if x.note_id == s.note_id).text
            ev = Evidence(note_id=s.note_id, section=s.section, quote=text[f.start:f.end],
                          offset_start=f.start, offset_end=f.end)
            if f.value is None:
                out.append(Assertion(assertion_id=f"rx-{f.predicate_id}-{n}", predicate_id=f.predicate_id,
                                     status=AssertionStatus.UNRESOLVED, evidence=(ev,), derivation=f.derivation))
            else:
                registry[f.predicate_id].validate_value(f.value)
                out.append(Assertion(assertion_id=f"rx-{f.predicate_id}-{n}", predicate_id=f.predicate_id,
                                     status=AssertionStatus.OBSERVED, value=f.value, observation_kind=f.kind,
                                     evidence=(ev,), derivation=f.derivation))
        for pid in registry.ids():
            if pid not in counts:
                out.append(Assertion(assertion_id=f"rx-{pid}-none", predicate_id=pid,
                                     status=AssertionStatus.UNRESOLVED,
                                     derivation="no matching documentation found by rule-based extractor"))
        return tuple(out)
