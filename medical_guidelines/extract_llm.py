"""LLM-based patient-fact extractor (PParse-like), registry-constrained.

The model may only use registry predicate IDs (enforced by the JSON schema)
and must return verbatim quotes. The *code*, not the model, computes character
offsets: a quote that does not occur exactly in the cited note is rejected as a
possible hallucination, as is any value outside the predicate's domain.
Rejected items are recorded in ``last_rejections``; any predicate left without
a value becomes UNRESOLVED (never a default).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from .llm import LLMClient
from .models import Assertion, AssertionStatus, Evidence, Note, ObservationKind, PredicateType
from .registry import PredicateRegistry

SYSTEM_PROMPT = """You extract patient facts from synthetic oncology notes for a research prototype.

Rules:
- Use ONLY the predicate IDs listed. Do not invent other variables.
- Report a value only if the note documents it for THIS patient. Family history, relatives, and negated findings
  ("no evidence of", "not enrolled") must be read carefully; never attribute a relative's history to the patient.
- Never infer a value from demographics (e.g. age does not establish menopausal status).
- If a predicate is not documented, return status "UNRESOLVED" with an empty value and empty quote.
  Absence of a statement is not evidence of false.
- "quote" must be copied character-for-character from the note (a short span, not a paraphrase).
- Use observation_kind "DIRECT" when the note states the value; "INTERPRETED" when a clinical convention is needed
  (e.g. HER2 IHC 1+ -> HER2-negative), and explain the convention in "derivation".
- If the notes contain contradictory documentation for a predicate, return one item per side; do not choose.
"""


def response_schema(registry: PredicateRegistry) -> dict:
    return {
        "type": "object",
        "properties": {
            "assertions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "predicate_id": {"type": "string", "enum": list(registry.ids())},
                        "status": {"type": "string", "enum": ["OBSERVED", "UNRESOLVED"]},
                        "value": {"type": "string"},
                        "note_id": {"type": "string"},
                        "quote": {"type": "string"},
                        "observation_kind": {"type": "string", "enum": ["DIRECT", "INTERPRETED", "NONE"]},
                        "derivation": {"type": "string"},
                    },
                    "required": ["predicate_id", "status", "value", "note_id", "quote", "observation_kind",
                                 "derivation"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["assertions"],
        "additionalProperties": False,
    }


def registry_prompt(registry: PredicateRegistry) -> str:
    lines = []
    for p in registry:
        dom = "true | false" if p.type is PredicateType.BOOL else " | ".join(p.domain)
        lines.append(f"- {p.id} ({dom}): {p.definition} {p.caveats} {p.extraction_guidance}".strip())
    return "\n".join(lines)


def extraction_prompt(notes: tuple[Note, ...], registry: PredicateRegistry) -> str:
    return (
        "Predicates:\n" + registry_prompt(registry) + "\n\nNotes (JSON):\n"
        + json.dumps([{"note_id": n.note_id, "note_type": n.note_type, "text": n.text} for n in notes], indent=1)
        + "\n\nReturn one item per predicate (or per conflicting side)."
    )


@dataclass(frozen=True)
class Rejection:
    predicate_id: str
    reason: str
    item: dict


def _parse_value(registry: PredicateRegistry, pid: str, raw: str):
    pred = registry[pid]
    if pred.type is PredicateType.BOOL:
        low = raw.strip().lower()
        if low in ("true", "false"):
            return low == "true"
        raise ValueError(f"not a boolean: {raw!r}")
    val = raw.strip().upper()
    pred.validate_value(val)
    return val


class LLMExtractor:
    name = "llm"

    def __init__(self, client: LLMClient):
        self.client = client
        self.last_rejections: list[Rejection] = []

    def extract(self, case_id: str, notes: tuple[Note, ...], registry: PredicateRegistry) -> tuple[Assertion, ...]:
        data = self.client.complete_json(system=SYSTEM_PROMPT, user=extraction_prompt(notes, registry),
                                         schema=response_schema(registry))
        texts = {n.note_id: n.text for n in notes}
        self.last_rejections = []
        out: list[Assertion] = []
        for i, item in enumerate(data.get("assertions", [])):
            pid = item.get("predicate_id")
            if pid not in registry:
                self.last_rejections.append(Rejection(str(pid), "unknown predicate", item))
                continue
            if item.get("status") != "OBSERVED":
                continue
            try:
                value = _parse_value(registry, pid, item.get("value", ""))
            except ValueError as e:
                self.last_rejections.append(Rejection(pid, f"invalid value: {e}", item))
                continue
            note_id, quote = item.get("note_id"), item.get("quote", "")
            if note_id not in texts or not quote or quote not in texts[note_id]:
                self.last_rejections.append(
                    Rejection(pid, "quote not found verbatim in cited note (possible hallucination)", item))
                continue
            if texts[note_id].count(quote) > 1:
                self.last_rejections.append(
                    Rejection(pid, "quote occurs more than once in the note; span is ambiguous", item))
                continue
            start = texts[note_id].index(quote)
            kind = item.get("observation_kind")
            kind = ObservationKind.INTERPRETED if kind == "INTERPRETED" else ObservationKind.DIRECT
            derivation = item.get("derivation") or None
            if kind is ObservationKind.INTERPRETED and not derivation:
                derivation = "interpretation not explained by model"
            out.append(Assertion(
                assertion_id=f"llm-{pid}-{i}", predicate_id=pid, status=AssertionStatus.OBSERVED, value=value,
                observation_kind=kind, derivation=derivation,
                evidence=(Evidence(note_id=note_id, quote=quote, offset_start=start, offset_end=start + len(quote)),),
            ))
        have = {a.predicate_id for a in out}
        for pid in registry.ids():
            if pid not in have:
                out.append(Assertion(assertion_id=f"llm-{pid}-none", predicate_id=pid,
                                     status=AssertionStatus.UNRESOLVED, derivation="not documented per LLM extractor"))
        return tuple(out)
