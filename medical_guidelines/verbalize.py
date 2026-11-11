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
        f"{report.rule_id} [{report.statement_modality.value}] - status: {report.status.value}",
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
            lines.append(f"  - {f.predicate_id} = {_fmt_value(f.value)} [{f.status.value}, {kinds}]")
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
    if report.related_context:
        lines.append("Related context (not evaluated):")
        lines.extend(f"  - {r}" for r in report.related_context)
    lines += ["", f"Source: {report.source['location']}, {report.source_version}, doi:{report.source['doi']}",
              f"Review status: {report.review_status}", DISCLAIMER]
    return "\n".join(lines)
