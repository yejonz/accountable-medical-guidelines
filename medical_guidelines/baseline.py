"""Direct-LLM baseline: the model decides applicability straight from the guideline
excerpt and the raw notes, with no registry, solver, or evidence verification.

It gets the same guideline text (the provisional paraphrase - the same excerpt the
formal pipeline uses) and the same output label space with the same definitions,
so differences reflect architecture rather than instructions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .llm import LLMClient, LLMError
from .models import DecisionStatus, Note
from .rules import Rule

LABELS = ("APPLICABLE", "NOT_APPLICABLE", "UNDETERMINED", "CONFLICT")

BASELINE_SYSTEM = """You decide whether a clinical guideline statement applies to a synthetic patient record.
This is an educational research exercise on synthetic data, not medical advice.

Answer with exactly one label:
- APPLICABLE: the notes establish that every condition of the statement holds (for a statement with exception
  clauses, the statement applies as written and no exception is engaged).
- NOT_APPLICABLE: the notes establish that at least one condition fails (or an exception is engaged).
- UNDETERMINED: the notes neither establish nor rule out the statement because relevant facts are undocumented.
- CONFLICT: the notes contradict each other on a fact that matters for the statement.

Use only what the notes document about this patient. Quote the note text you relied on verbatim.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": list(LABELS)},
        "rationale": {"type": "string"},
        "evidence_quotes": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "rationale", "evidence_quotes"],
    "additionalProperties": False,
}


@dataclass
class BaselineDecision:
    status: DecisionStatus | None
    rationale: str = ""
    evidence_quotes: list[str] = field(default_factory=list)
    quotes_grounded: list[bool] = field(default_factory=list)
    error: str | None = None

    @property
    def quote_grounding_rate(self) -> float | None:
        return sum(self.quotes_grounded) / len(self.quotes_grounded) if self.quotes_grounded else None


def baseline_prompt(rule: Rule, notes: tuple[Note, ...]) -> str:
    return (
        f"Guideline: {rule.source.guideline} {rule.source.version}, {rule.source.location}.\n"
        f"Statement (paraphrase): {rule.source.paraphrase}\n\n"
        "Notes (JSON):\n"
        + json.dumps([{"note_id": n.note_id, "note_type": n.note_type, "text": n.text} for n in notes], indent=1)
    )


class DirectLLMBaseline:
    def __init__(self, client: LLMClient):
        self.client = client

    def decide(self, rule: Rule, notes: tuple[Note, ...]) -> BaselineDecision:
        try:
            data = self.client.complete_json(system=BASELINE_SYSTEM, user=baseline_prompt(rule, notes), schema=SCHEMA)
        except LLMError as e:
            return BaselineDecision(status=None, error=str(e))
        raw = data.get("status")
        if raw not in LABELS:
            return BaselineDecision(status=None, error=f"invalid label {raw!r}")
        quotes = [q for q in data.get("evidence_quotes", []) if isinstance(q, str)]
        texts = [n.text for n in notes]
        return BaselineDecision(
            status=DecisionStatus(raw),
            rationale=data.get("rationale", ""),
            evidence_quotes=quotes,
            quotes_grounded=[any(q in t for t in texts) for q in quotes],
        )
