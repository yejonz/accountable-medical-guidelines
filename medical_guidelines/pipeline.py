"""Full analysis: decision + strict counterfactual (Task A) + missing facts (Task B)."""

from __future__ import annotations

from typing import Mapping

from .counterfactuals import strict_counterfactual
from .decision import evaluate
from .missing_facts import analyze_missing_facts
from .models import DecisionReport, PatientRecord
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import Rule


def analyze(
    rule: Rule,
    record: PatientRecord,
    edit_weights: Mapping[str, int] | None = None,
    registry: PredicateRegistry = DEFAULT_REGISTRY,
) -> DecisionReport:
    report = evaluate(rule, record, registry)
    cf = strict_counterfactual(rule, record, weights=edit_weights, registry=registry)
    mf = analyze_missing_facts(rule, record, registry=registry)
    return report.model_copy(update={"counterfactuals": (cf,), "missing_facts": mf})
