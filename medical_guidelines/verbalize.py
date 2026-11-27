"""Template verbalizer: renders only what the structured report warrants.

It never computes a decision; it reads ``DecisionReport`` fields. A future
constrained-LLM verbalizer should be checked against the same report (e.g. the
status and modality it states must match the structured fields).
"""

from __future__ import annotations

from .models import DecisionReport

DISCLAIMER = (
    "Educational research prototype on synthetic records. Not medical advice and not a treatment "
    "recommendation. Rule formalization is provisional pending clinical validation."
)


def _fmt_value(v) -> str:
    return str(v).lower() if isinstance(v, bool) else str(v)


def verbalize(report: DecisionReport) -> str:
    lines = [
        f"Status: {report.status.value}",
        f"Rule: {report.rule_id} [{report.statement_modality.value}]",
        f"Guideline statement (paraphrase, not a quotation): {report.statement_paraphrase}",
        "",
        report.interpretation,
        "",
        "Subclaims:",
    ]
    for c in report.claims:
        lines.append(f"  - {c.claim_id}: {c.status.value}")
    lines.append("Conditions:")
    for c in report.checked_conditions:
        lines.append(f"  - {c.condition_id} ({c.formula}): {c.status.value}")

    if report.evidence_trace:
        lines.append("Evidence used:")
        for f in report.evidence_trace:
            kinds = "/".join(k.value for k in f.observation_kinds)
            tag = f"{f.status.value}, {kinds}" if kinds else f.status.value
            lines.append(f"  - {f.predicate_id} = {_fmt_value(f.value)} [{tag}]")
            if f.status.value == "IMPUTED":
                policies = sorted({a.split("::")[1] for a in f.assertion_ids if a.startswith("policy::")})
                lines.append(f"      assumed under policy {', '.join(policies) or '(unnamed)'}: {'; '.join(f.derivations)}")
            for e in f.evidence:
                sec = f", {e.section}" if e.section else ""
                lines.append(f'      "{e.quote}" ({e.note_id}{sec} @{e.offset_start}-{e.offset_end})')
    if report.unresolved_predicates:
        lines.append("Unresolved (left unconstrained, not assumed false):")
        for u in report.unresolved_predicates:
            lines.append(f"  - {u.predicate_id} ({u.reason})")
    if report.conflicts:
        lines.append("CONFLICTS (both sides preserved, none preferred):")
        for c in report.conflicts:
            lines.append(f"  - {c.predicate_id}:")
            for side in c.sides:
                for e in side.evidence:
                    lines.append(f'      {_fmt_value(side.value)}: "{e.quote}" ({e.note_id} @{e.offset_start}-{e.offset_end})')
    if report.conflict_resolutions:
        lines.append("Hypothetical outcomes if the conflict were resolved (NOT evidence):")
        for r in report.conflict_resolutions:
            assign = ", ".join(f"{k}={_fmt_value(v)}" for k, v in r.assignment.items())
            lines.append(f"  - if {assign}: {r.status.value}")
        if report.conflict_robust_status is not None:
            lines.append(f"  (Every resolution gives {report.conflict_robust_status.value}; the conflict is not "
                         "pivotal for this rule, but it still requires review.)")
        else:
            lines.append("  (The conflict is pivotal: different resolutions give different outcomes.)")
    for cf in report.counterfactuals:
        lines.append(f"Strict counterfactual on {cf.claim_id} ({cf.outcome.value}; logical sensitivity check, "
                     "not a suggestion to change the patient):")
        for es in cf.minimal_edit_sets:
            edits = "; ".join(f"{e.predicate_id}: {_fmt_value(e.old_value)} -> {_fmt_value(e.new_value)} "
                              f"(cost {e.cost})" for e in es.edits)
            lines.append(f"  - {edits} => re-checked {es.rechecked_result.value}, "
                         f"verified_flip={str(es.verified_flip).lower()}")
        if not cf.minimal_edit_sets:
            lines.append(f"  {cf.explanation}")
    mf = report.missing_facts
    if mf is not None and mf.outcome.value == "ANALYZED":
        lines.append("Missing-fact resolution (uncertainty resolution, not a counterfactual):")
        for s in mf.single_fact_resolutions:
            lines.append(f"  - if {s.predicate_id} were learned to be {_fmt_value(s.value)}: "
                         f"{s.resulting_status.value}")
        if mf.sufficient_question_sets:
            sets = ", ".join("{" + ", ".join(q) + "}" for q in mf.sufficient_question_sets)
            lines.append(f"  Minimal sets of facts that would always settle it: {sets}")
    elif mf is not None and mf.irrelevant_unresolved_predicates:
        lines.append("Unresolved predicates that cannot change this result: "
                     + ", ".join(mf.irrelevant_unresolved_predicates))
    if report.related_context:
        lines.append("Related context (not evaluated):")
        lines.extend(f"  - {r}" for r in report.related_context)
    lines += ["", f"Source: {report.source['location']}, {report.source_version}, doi:{report.source['doi']}",
              f"Review status: {report.review_status}", DISCLAIMER]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Faithfulness checking and constrained LLM verbalization
# ---------------------------------------------------------------------------

import json  # noqa: E402
import re  # noqa: E402
from dataclasses import dataclass  # noqa: E402

_STATUS_LINE = re.compile(r"Status:\s*([A-Z_]+)")
_QUOTED = re.compile(r"\"([^\"]{4,})\"")
_FORBIDDEN = [
    re.compile(p, re.I)
    for p in (
        r"\bmust\s+be\s+offered\b",
        r"\bshould\s+(?!not\s+routinely\b)(?:\w+\s+)?be\s+offered\b",  # 'should be offered' (not 'should not routinely')
        r"\b(?:is|are)\s+recommended\s+to\s+(?:receive|start|undergo)\b",
        r"\b(?:the patient|she|he|they)\s+should\s+(?:receive|start|undergo|get)\b",
        r"\bwe recommend\b",
        r"\btreatment_recommended\b",
        r"\bpositively recommends?\s+neoadjuvant\b(?<!not mean the guideline positively recommends neoadjuvant)",
    )
]


_MODALITY_WORDS = {"should", "must", "may", "shall", "should not", "must not", "may not"}


def _norm(s: str) -> str:
    s = re.sub(r"\s+", " ", s.replace("_", " ")).strip().lower()
    return s.strip(" .,;:!?'\"()")


def _report_strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in [str(k), *_report_strings(v)]]
    if isinstance(obj, (list, tuple)):
        return [x for v in obj for x in _report_strings(v)]
    return [str(obj)]


def check_faithfulness(text: str, report: DecisionReport) -> list[str]:
    """Return violations of the explanation contract (empty list = passes).

    Checks: the stated status equals the solver's; no unqualified positive treatment
    directive; every double-quoted span is verbatim text from the structured report
    (evidence, rule paraphrase, report fields); unresolved predicates are not stated
    with a value.
    """
    v: list[str] = []
    statuses = _STATUS_LINE.findall(text)
    if not statuses:
        v.append("missing 'Status: <LABEL>' line")
    elif any(s != report.status.value for s in statuses):
        v.append(f"stated status {statuses} != solver status {report.status.value}")

    plain = re.sub(r"[*_`]+", "", text)  # markdown emphasis must not hide a negation
    low = plain.lower()
    for pat in _FORBIDDEN:
        for m in pat.finditer(plain):
            window = low[max(0, m.start() - 20): m.start()]
            if "not " in window[-12:] or "does not mean" in low[max(0, m.start() - 40): m.start()]:
                continue
            v.append(f"unqualified directive: {m.group(0)!r}")
    if report.statement_modality.value == "MAY_OFFER" and re.search(r"\bshould\s+be\s+offered\b", low):
        v.append("permissive 'may' upgraded to 'should'")

    # Quotes must be verbatim strings from the structured report (patient evidence, rule paraphrase,
    # claim descriptions, note IDs, context lines...). Revised after a one-case live smoke test showed
    # faithful explanations quoting report fields other than evidence spans.
    # Matching is normalized for case, surrounding punctuation, whitespace and ID underscores
    # (revised after the first full live run; see results README).
    allowed = [_norm(a) for a in _report_strings(report.model_dump(mode="json"))]
    for q in _QUOTED.findall(text):
        qn = _norm(q)
        if not qn or qn in _MODALITY_WORDS:
            continue
        if not any(qn in a for a in allowed):
            v.append(f"quoted text not found in evidence or rule source: {q!r}")

    for u in report.unresolved_predicates:
        if re.search(rf"(?<!\()\b{re.escape(u.predicate_id)}\s*(?:=|is|was)\s*(?!unresolved|unknown|not|undocumented)\w",
                     text, re.I):
            v.append(f"unresolved predicate {u.predicate_id} stated with a value")
    return v


LLM_VERBALIZER_SYSTEM = """You explain the output of a formal guideline-applicability checker for a synthetic record.
Hard rules:
- The first line must be exactly "Status: <STATUS>" using the status given. Never change or second-guess it.
- Explain only what the structured result contains. Do not add medical reasoning, facts, or recommendations.
- Preserve the modality: MAY_OFFER is permissive ("may be offered"), not "should"/"must".
  SHOULD_NOT_ROUTINELY_OFFER is a qualified recommendation against routine use; an engaged exception is NOT a
  positive recommendation.
- When you quote patient evidence, wrap it in double quotes and copy it verbatim from the evidence list.
- Unresolved predicates are unknown: never state a value for them.
- End with: "Educational prototype on synthetic data; not medical advice."
"""


def _llm_payload(report: DecisionReport) -> str:
    keep = ("rule_id", "status", "statement_modality", "statement_paraphrase", "interpretation", "claims",
            "unresolved_predicates", "conflicts", "conflict_resolutions", "evidence_trace", "related_context")
    return json.dumps({k: v for k, v in report.model_dump(mode="json").items() if k in keep}, indent=1)


@dataclass(frozen=True)
class Explanation:
    text: str
    source: str  # "template" | "llm" | "template_fallback"
    violations: tuple[str, ...] = ()


def explain(report: DecisionReport, client=None) -> Explanation:
    """Template explanation by default; with an LLM client, an LLM explanation that is
    accepted only if it passes ``check_faithfulness`` (otherwise the template is used)."""
    if client is None:
        return Explanation(verbalize(report), "template")
    text = client.complete_text(system=LLM_VERBALIZER_SYSTEM, user=_llm_payload(report))
    violations = tuple(check_faithfulness(text, report))
    if violations:
        return Explanation(verbalize(report), "template_fallback", violations)
    return Explanation(text, "llm")
