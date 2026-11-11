"""Milestone 4 benchmark: component-wise evaluation over all synthetic cases.

Metrics (reported per split: dev / heldout / all):
* decision accuracy with gold facts (formalization + solver, given correct facts)
* end-to-end decision accuracy with an extractor
* direct-LLM baseline decision accuracy (optional) and its quote-grounding rate
* extraction slot accuracy / evidence precision & recall
* conflict handling (CONFLICT surfaced on the right predicates, both sides kept)
* missing-fact resolution (sufficient question sets are among the expected unknowns)
* verified pivotal-flip rate for strict counterfactuals
* explanation faithfulness (template; LLM if a client is given)
plus failure attribution by component for every end-to-end error.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .baseline import DirectLLMBaseline
from .counterfactuals import strict_counterfactual
from .extraction import GoldFixtureExtractor, PatientExtractor, SyntheticCase, build_record
from .extraction_eval import _state, evaluate_extractor
from .grounding import ground
from .missing_facts import analyze_missing_facts
from .models import CounterfactualOutcome, DecisionStatus, MissingFactOutcome
from .pipeline import analyze
from .registry import DEFAULT_REGISTRY
from .rules import RULES
from .verbalize import check_faithfulness, explain, verbalize

S = DecisionStatus


@dataclass
class Row:
    case_id: str
    split: str
    rule_id: str
    expected: str
    gold_status: str
    extracted_status: str | None = None
    baseline_status: str | None = None
    baseline_error: str | None = None
    baseline_quote_grounding: float | None = None
    attribution: str | None = None
    extraction_diffs: list[str] = field(default_factory=list)
    counterfactual: str | None = None
    counterfactual_verified: bool | None = None
    missing_fact_ok: bool | None = None
    conflict_ok: bool | None = None
    template_faithful: bool = True
    llm_explanation_source: str | None = None


def _acc(rows, attr) -> dict:
    vals = [(getattr(r, attr), r.expected) for r in rows if getattr(r, attr) is not None]
    return {"n": len(vals), "correct": sum(a == b for a, b in vals),
            "accuracy": round(sum(a == b for a, b in vals) / len(vals), 4) if vals else None}


def _rate(rows, attr) -> dict:
    vals = [getattr(r, attr) for r in rows if getattr(r, attr) is not None]
    return {"n": len(vals), "ok": sum(bool(v) for v in vals),
            "rate": round(sum(bool(v) for v in vals) / len(vals), 4) if vals else None}


def _confusion(rows, attr) -> dict:
    c: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        v = getattr(r, attr)
        if v is not None:
            c[r.expected][v] += 1
    return {k: dict(v) for k, v in c.items()}


def run_benchmark(
    cases: dict[str, SyntheticCase],
    extractor: PatientExtractor | None = None,
    baseline: DirectLLMBaseline | None = None,
    explain_client=None,
) -> dict:
    gold_ex = GoldFixtureExtractor()
    rows: list[Row] = []
    for cid, case in cases.items():
        gold_rec = build_record(case, gold_ex)
        ext_rec = build_record(case, extractor) if extractor else None
        g_state = _state(gold_rec, DEFAULT_REGISTRY)
        e_state = _state(ext_rec, DEFAULT_REGISTRY) if ext_rec else None
        for rid, rule in RULES.items():
            exp = case.expected.get(rid)
            if exp is None:
                continue
            rep = analyze(rule, gold_rec)
            row = Row(cid, case.split, rid, exp["status"], rep.status.value)

            # counterfactuals on determinate gold results
            if rep.status in (S.APPLICABLE, S.NOT_APPLICABLE):
                cf = rep.counterfactuals[0]
                row.counterfactual = cf.outcome.value
                if cf.outcome is CounterfactualOutcome.FOUND:
                    row.counterfactual_verified = cf.verified_flip
            # missing-fact analysis on undetermined gold results
            if rep.status is S.UNDETERMINED:
                mf = rep.missing_facts
                exp_unres = set(exp["unresolved_predicates"])
                row.missing_fact_ok = (mf.outcome is MissingFactOutcome.ANALYZED and bool(mf.sufficient_question_sets)
                                       and all(set(q) <= exp_unres for q in mf.sufficient_question_sets))
            # conflict handling
            if exp["conflicted_predicates"]:
                g = ground(gold_rec)
                sides_kept = all(len(g.conflicts[p].sides) >= 2 for p in exp["conflicted_predicates"]
                                 if p in g.conflicts)
                row.conflict_ok = (rep.status is S.CONFLICT and sorted(c.predicate_id for c in rep.conflicts)
                                   == exp["conflicted_predicates"] and sides_kept)

            row.template_faithful = not check_faithfulness(verbalize(rep), rep)
            if explain_client is not None:
                row.llm_explanation_source = explain(rep, explain_client).source

            if ext_rec is not None:
                ext_status = analyze(rule, ext_rec).status
                row.extracted_status = ext_status.value
                rel = rule.predicates()
                row.extraction_diffs = [f"{p}: gold={g_state[p]} extracted={e_state[p]}"
                                        for p in rel if g_state[p] != e_state[p]]
                if ext_status.value != row.expected:
                    row.attribution = ("FORMALIZATION_OR_LABEL" if row.gold_status != row.expected
                                       else "EXTRACTION" if row.extraction_diffs else "OTHER")
            elif row.gold_status != row.expected:
                row.attribution = "FORMALIZATION_OR_LABEL"

            if baseline is not None:
                bd = baseline.decide(rule, case.notes)
                row.baseline_status = bd.status.value if bd.status else None
                row.baseline_error = bd.error
                row.baseline_quote_grounding = bd.quote_grounding_rate
            rows.append(row)

    def summarize(sub: list[Row], split_cases: dict) -> dict:
        out = {
            "rows": len(sub),
            "decision_accuracy_gold_facts": _acc(sub, "gold_status"),
            "conflict_handling": _rate(sub, "conflict_ok"),
            "missing_fact_resolution": _rate(sub, "missing_fact_ok"),
            "counterfactuals": {
                "determinate_rows": sum(r.counterfactual is not None for r in sub),
                "found": sum(r.counterfactual == "FOUND" for r in sub),
                "infeasible": sum(r.counterfactual == "INFEASIBLE" for r in sub),
                "verified_flip_rate": _rate(sub, "counterfactual_verified")["rate"],
            },
            "template_faithfulness": _rate(sub, "template_faithful"),
        }
        if extractor is not None:
            out["decision_accuracy_end_to_end"] = _acc(sub, "extracted_status")
            ee = evaluate_extractor(extractor, split_cases)
            out["extraction"] = {"slot_accuracy": round(ee.slot_accuracy, 4),
                                 "evidence_precision": round(ee.evidence_precision, 4),
                                 "evidence_recall": round(ee.evidence_recall, 4),
                                 "errors": [f"{e.case_id}/{e.predicate_id}: {e.kind} gold={e.gold} pred={e.predicted}"
                                            for e in ee.errors]}
            out["failure_attribution"] = dict(Counter(r.attribution for r in sub if r.attribution))
            out["confusion_end_to_end"] = _confusion(sub, "extracted_status")
        if baseline is not None:
            out["decision_accuracy_baseline"] = _acc(sub, "baseline_status")
            out["baseline_errors"] = sum(r.baseline_error is not None for r in sub)
            g = [r.baseline_quote_grounding for r in sub if r.baseline_quote_grounding is not None]
            out["baseline_quote_grounding"] = round(sum(g) / len(g), 4) if g else None
            out["confusion_baseline"] = _confusion(sub, "baseline_status")
        if explain_client is not None:
            out["llm_explanations_accepted"] = sum(r.llm_explanation_source == "llm" for r in sub)
            out["llm_explanations_rejected"] = sum(r.llm_explanation_source == "template_fallback" for r in sub)
        return out

    result = {"config": {"extractor": getattr(extractor, "name", None) if extractor else None,
                         "baseline": baseline is not None, "llm_explanations": explain_client is not None,
                         "n_cases": len(cases)},
              "splits": {}, "rows": [r.__dict__ for r in rows]}
    for split in ("dev", "heldout", "all"):
        sub = [r for r in rows if split == "all" or r.split == split]
        sc = {cid: c for cid, c in cases.items() if split == "all" or c.split == split}
        if sub:
            result["splits"][split] = summarize(sub, sc)
    return result


def _fmt(m: dict | None) -> str:
    if not m or m.get("n", 0) == 0:
        return "–"
    key = "accuracy" if "accuracy" in m else "rate"
    return f"{m[key]:.0%} ({m.get('correct', m.get('ok'))}/{m['n']})"


def to_markdown(result: dict) -> str:
    cfg = result["config"]
    lines = ["# Benchmark results", "",
             f"Cases: {cfg['n_cases']} synthetic records. Extractor: `{cfg['extractor']}`. "
             f"Direct-LLM baseline: {'yes' if cfg['baseline'] else 'not run'}. "
             f"LLM explanations: {'yes' if cfg['llm_explanations'] else 'not run'}.", "",
             "Expected labels are hand-written and **pending clinical review**; a correct solver is only as "
             "correct as the formalization and the labels.", "",
             "| Metric | " + " | ".join(result["splits"]) + " |",
             "|---|" + "---|" * len(result["splits"])]

    def row(label, fn):
        lines.append(f"| {label} | " + " | ".join(fn(s) for s in result["splits"].values()) + " |")

    row("Decision accuracy, gold facts", lambda s: _fmt(s["decision_accuracy_gold_facts"]))
    if cfg["extractor"]:
        row("Decision accuracy, end-to-end", lambda s: _fmt(s["decision_accuracy_end_to_end"]))
        row("Extraction slot accuracy", lambda s: f"{s['extraction']['slot_accuracy']:.0%}")
        row("Evidence precision / recall",
            lambda s: f"{s['extraction']['evidence_precision']:.0%} / {s['extraction']['evidence_recall']:.0%}")
    if cfg["baseline"]:
        row("Decision accuracy, direct LLM", lambda s: _fmt(s["decision_accuracy_baseline"]))
        row("Direct LLM quote grounding",
            lambda s: "–" if s["baseline_quote_grounding"] is None else f"{s['baseline_quote_grounding']:.0%}")
    row("Conflict handling", lambda s: _fmt(s["conflict_handling"]))
    row("Missing-fact resolution", lambda s: _fmt(s["missing_fact_resolution"]))
    row("Counterfactuals found / infeasible",
        lambda s: f"{s['counterfactuals']['found']} / {s['counterfactuals']['infeasible']}")
    row("Verified pivotal-flip rate",
        lambda s: "–" if s["counterfactuals"]["verified_flip_rate"] is None
        else f"{s['counterfactuals']['verified_flip_rate']:.0%}")
    row("Template explanation faithfulness", lambda s: _fmt(s["template_faithfulness"]))
    if cfg["llm_explanations"]:
        row("LLM explanations accepted / rejected",
            lambda s: f"{s['llm_explanations_accepted']} / {s['llm_explanations_rejected']}")

    errs = [r for r in result["rows"] if r["attribution"] or
            (r["baseline_status"] is not None and r["baseline_status"] != r["expected"])]
    if errs:
        lines += ["", "## Errors by component", "",
                  "| Case | Split | Rule | Expected | Pipeline | Attribution | Detail | Direct LLM |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in errs:
            pipe = r["extracted_status"] or r["gold_status"]
            detail = "; ".join(r["extraction_diffs"]) or ""
            lines.append(f"| {r['case_id']} | {r['split']} | {r['rule_id']} | {r['expected']} | {pipe} | "
                         f"{r['attribution'] or '–'} | {detail} | {r['baseline_status'] or '–'} |")
    if cfg["extractor"]:
        ex_errs = result["splits"].get("all", {}).get("extraction", {}).get("errors", [])
        if ex_errs:
            lines += ["", "## Extraction errors (all predicates, not only rule-relevant)", ""]
            lines += [f"- {e}" for e in ex_errs]
    return "\n".join(lines) + "\n"
