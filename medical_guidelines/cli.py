"""CLI: synthetic case + rule -> structured report.

    python -m medical_guidelines.cli --case A --rule ASCO-2.2
    python -m medical_guidelines.cli --case F --rule ASCO-2.3 --format text
    python -m medical_guidelines.cli --all
"""

from __future__ import annotations

import argparse
import json
import sys

from .decision import evaluate
from .pipeline import analyze
from .extraction import build_record, load_cases
from .rules import RULES, get_rule
from .verbalize import verbalize


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", help="synthetic case ID (e.g. A)")
    p.add_argument("--rule", choices=sorted(RULES), help="rule ID")
    p.add_argument("--format", choices=["json", "text", "both"], default="json")
    p.add_argument("--all", action="store_true", help="summary table of every case x rule with expectations")
    p.add_argument("--list", action="store_true", help="list available cases")
    p.add_argument("--edit-weights", type=json.loads, default=None,
                   help='JSON map of predicate -> positive int edit cost for counterfactuals, '
                        'e.g. \'{"menopausal_status": 5}\'. Omitted predicates are not editable.')
    args = p.parse_args(argv)

    cases = load_cases()

    if args.list:
        for c in cases.values():
            print(f"{c.case_id}: {c.description}")
        return 0

    if args.all:
        mismatches = 0
        print(f"{'case':<5}{'rule':<10}{'status':<16}{'expected':<16}")
        for c in cases.values():
            record = build_record(c)
            for rid in sorted(RULES):
                r = evaluate(get_rule(rid), record)
                want = c.expected.get(rid, {}).get("status", "-")
                flag = "" if want in ("-", r.status.value) else "  <-- MISMATCH"
                mismatches += bool(flag)
                print(f"{c.case_id:<5}{rid:<10}{r.status.value:<16}{want:<16}{flag}")
        return 1 if mismatches else 0

    if not args.case or not args.rule:
        p.error("--case and --rule are required (or use --all / --list)")
    if args.case not in cases:
        p.error(f"unknown case {args.case!r}; available: {', '.join(cases)}")

    report = analyze(get_rule(args.rule), build_record(cases[args.case]), edit_weights=args.edit_weights)
    if args.format in ("json", "both"):
        print(json.dumps(report.model_dump(mode="json"), indent=2))
    if args.format in ("text", "both"):
        print(verbalize(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
