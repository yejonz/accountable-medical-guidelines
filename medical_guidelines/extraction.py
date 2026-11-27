"""Patient-fact extraction interface (PParse-like) and fixture loading.

Milestone 1 uses ``GoldFixtureExtractor``, which returns manually curated
assertions. A later LLM extractor must implement the same ``PatientExtractor``
protocol: it receives the predicate registry (so it cannot invent its own
vocabulary) and must return schema-valid ``Assertion`` objects whose evidence
offsets point at the exact note text. ``grounding.validate_evidence`` enforces
that for every extractor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .grounding import validate_evidence
from .models import Assertion, Note, PatientRecord
from .registry import DEFAULT_REGISTRY, PredicateRegistry

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


@dataclass(frozen=True)
class SyntheticCase:
    case_id: str
    description: str
    tags: tuple[str, ...]
    split: str  # "dev" (extractors were developed against these) | "heldout"
    notes: tuple[Note, ...]
    expected: dict  # rule_id -> expected outcome spec


class PatientExtractor(Protocol):
    def extract(self, case_id: str, notes: tuple[Note, ...], registry: PredicateRegistry) -> tuple[Assertion, ...]:
        ...


def _read_jsonl(path: Path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def load_cases(fixtures_dir: Path = FIXTURES_DIR, filename: str = "synthetic_cases.jsonl") -> dict[str, SyntheticCase]:
    out = {}
    for row in _read_jsonl(fixtures_dir / filename):
        out[row["case_id"]] = SyntheticCase(
            case_id=row["case_id"],
            description=row["description"],
            tags=tuple(row.get("tags", ())),
            split=row.get("split", "dev"),
            notes=tuple(Note.model_validate(n) for n in row["notes"]),
            expected=row["expected"],
        )
    return out


def load_gold_assertions(fixtures_dir: Path = FIXTURES_DIR,
                         filename: str = "gold_assertions.jsonl") -> dict[str, tuple[Assertion, ...]]:
    return {
        row["case_id"]: tuple(Assertion.model_validate(a) for a in row["assertions"])
        for row in _read_jsonl(fixtures_dir / filename)
    }


class GoldFixtureExtractor:
    """Returns the manually curated gold assertions for a fixture case."""

    def __init__(self, fixtures_dir: Path = FIXTURES_DIR, gold_file: str = "gold_assertions.jsonl"):
        self._gold = load_gold_assertions(fixtures_dir, gold_file)

    def extract(self, case_id: str, notes: tuple[Note, ...], registry: PredicateRegistry) -> tuple[Assertion, ...]:
        assertions = self._gold[case_id]
        for a in assertions:
            registry[a.predicate_id]
        return assertions


def build_record(
    case: SyntheticCase,
    extractor: PatientExtractor | None = None,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
) -> PatientRecord:
    extractor = extractor or GoldFixtureExtractor()
    record = PatientRecord(
        patient_id=f"synthetic-{case.case_id}",
        notes=case.notes,
        assertions=extractor.extract(case.case_id, case.notes, registry),
    )
    validate_evidence(record)
    return record
