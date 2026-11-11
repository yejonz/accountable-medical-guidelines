"""Compare an extractor's assertions with independently curated gold assertions.

Per (case, predicate) the *grounded state* is compared: the set of observed
values (empty = unresolved; >1 value = conflict). Evidence grounding is scored
by character-span overlap with a gold span for the same predicate and value.
Downstream impact is scored by re-running the decision procedure.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .decision import evaluate
from .extraction import PatientExtractor, SyntheticCase, load_gold_assertions
from .grounding import ground
from .models import AssertionStatus, PatientRecord
from .registry import DEFAULT_REGISTRY, PredicateRegistry
from .rules import RULES


@dataclass
class ExtractionError_:
    case_id: str
    predicate_id: str
    kind: str  # MISSED | HALLUCINATED | WRONG_VALUE | CONFLICT_MISMATCH
    gold: tuple
    predicted: tuple


@dataclass
class ExtractionEvalResult:
    extractor: str
    n_cases: int = 0
    n_predicate_slots: int = 0
    n_slots_correct: int = 0
    n_pred_observed: int = 0
    n_pred_observed_grounded: int = 0
    n_gold_observed: int = 0
    n_gold_observed_recovered: int = 0
    n_decisions: int = 0
    n_decisions_agree: int = 0
    rejected_outputs: int = 0
    errors: list[ExtractionError_] = field(default_factory=list)
    decision_disagreements: list[tuple[str, str, str, str]] = field(default_factory=list)

    @property
    def slot_accuracy(self) -> float:
        return self.n_slots_correct / self.n_predicate_slots if self.n_predicate_slots else 0.0

    @property
    def evidence_precision(self) -> float:
        return self.n_pred_observed_grounded / self.n_pred_observed if self.n_pred_observed else 1.0

    @property
    def evidence_recall(self) -> float:
        return self.n_gold_observed_recovered / self.n_gold_observed if self.n_gold_observed else 1.0

    @property
    def decision_agreement(self) -> float:
        return self.n_decisions_agree / self.n_decisions if self.n_decisions else 0.0

    def summary(self) -> dict:
        return {
            "extractor": self.extractor,
            "cases": self.n_cases,
            "slot_accuracy": round(self.slot_accuracy, 4),
            "evidence_precision": round(self.evidence_precision, 4),
            "evidence_recall": round(self.evidence_recall, 4),
            "decision_agreement_with_gold": round(self.decision_agreement, 4),
            "rejected_llm_outputs": self.rejected_outputs,
            "errors": [e.__dict__ for e in self.errors],
            "decision_disagreements": [
                {"case": c, "rule": r, "gold": g, "extracted": p} for c, r, g, p in self.decision_disagreements
            ],
        }


def _state(record: PatientRecord, registry: PredicateRegistry) -> dict[str, tuple]:
    g = ground(record, registry)
    out = {}
    for pid in registry.ids():
        if pid in g.facts:
            out[pid] = (g.facts[pid].value,)
        elif pid in g.conflicts:
            out[pid] = tuple(sorted(g.conflicts[pid].values, key=str))
        else:
            out[pid] = ()
    return out


def _overlaps(a, b) -> bool:
    return a.note_id == b.note_id and a.offset_start < b.offset_end and b.offset_start < a.offset_end


def evaluate_extractor(
    extractor: PatientExtractor,
    cases: dict[str, SyntheticCase],
    registry: PredicateRegistry = DEFAULT_REGISTRY,
    name: str | None = None,
) -> ExtractionEvalResult:
    gold_all = load_gold_assertions()
    res = ExtractionEvalResult(extractor=name or getattr(extractor, "name", type(extractor).__name__))
    for cid, case in cases.items():
        res.n_cases += 1
        gold = PatientRecord(patient_id=f"gold-{cid}", notes=case.notes, assertions=gold_all[cid])
        pred = PatientRecord(patient_id=f"pred-{cid}", notes=case.notes,
                             assertions=extractor.extract(cid, case.notes, registry))
        res.rejected_outputs += len(getattr(extractor, "last_rejections", ()) or ())
        gs, ps = _state(gold, registry), _state(pred, registry)
        for pid in registry.ids():
            res.n_predicate_slots += 1
            if gs[pid] == ps[pid]:
                res.n_slots_correct += 1
                continue
            if gs[pid] and not ps[pid]:
                kind = "MISSED"
            elif ps[pid] and not gs[pid]:
                kind = "HALLUCINATED"
            elif len(gs[pid]) > 1 or len(ps[pid]) > 1:
                kind = "CONFLICT_MISMATCH"
            else:
                kind = "WRONG_VALUE"
            res.errors.append(ExtractionError_(cid, pid, kind, gs[pid], ps[pid]))

        gold_obs = [a for a in gold.assertions if a.status is AssertionStatus.OBSERVED]
        pred_obs = [a for a in pred.assertions if a.status is AssertionStatus.OBSERVED]

        def matched(a, pool):
            return any(b.predicate_id == a.predicate_id and b.value == a.value
                       and any(_overlaps(e1, e2) for e1 in a.evidence for e2 in b.evidence) for b in pool)

        res.n_pred_observed += len(pred_obs)
        res.n_pred_observed_grounded += sum(matched(a, gold_obs) for a in pred_obs)
        res.n_gold_observed += len(gold_obs)
        res.n_gold_observed_recovered += sum(matched(a, pred_obs) for a in gold_obs)

        for rid, rule in RULES.items():
            g_st, p_st = evaluate(rule, gold, registry).status, evaluate(rule, pred, registry).status
            res.n_decisions += 1
            if g_st is p_st:
                res.n_decisions_agree += 1
            else:
                res.decision_disagreements.append((cid, rid, g_st.value, p_st.value))
    return res
