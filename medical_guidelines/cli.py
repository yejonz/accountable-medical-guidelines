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
from .verbalize import explain


def make_extractor(name: str):
    if name == "gold":
        from .extraction import GoldFixtureExtractor
        return GoldFixtureExtractor()
    if name == "rules":
        from .extract_rules import RuleBasedExtractor
        return RuleBasedExtractor()
    if name == "llm":
        from .extract_llm import LLMExtractor
        from .llm import AnthropicClient
        return LLMExtractor(AnthropicClient())
    raise ValueError(name)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--case", help="synthetic case ID (e.g. A)")
    p.add_argument("--rule", choices=sorted(RULES), help="rule ID")
    p.add_argument("--format", choices=["json", "text", "both"], default="json")
    p.add_argument("--all", action="store_true", help="summary table of every case x rule with expectations")
    p.add_argument("--list", action="store_true", help="list available cases")
    p.add_argument("--extractor", choices=["gold", "rules", "llm"], default="gold",
                   help="source of patient assertions (llm requires the [llm] extra and API credentials)")
    p.add_argument("--eval-extraction", action="store_true",
                   help="score --extractor against gold assertions on every fixture case")
    p.add_argument("--llm-explain", action="store_true",
                   help="constrained LLM explanation (falls back to template if unfaithful)")
    p.add_argument("--benchmark", action="store_true",
                   help="run the Milestone 4 benchmark; writes results/benchmark_<extractor>[_baseline].{json,md}")
    p.add_argument("--baseline", action="store_true", help="with --benchmark: also run the direct-LLM baseline")
    p.add_argument("--policies", default="",
                   help="comma-separated named policies (see medical_guidelines/policies.py), e.g. MENOPAUSE_AGE_60")
    p.add_argument("--edit-weights", type=json.loads, default=None,
                   help='JSON map of predicate -> positive int edit cost for counterfactuals, '
                        'e.g. \'{"menopausal_status": 5}\'. Omitted predicates are not editable.')
    args = p.parse_args(argv)

    cases = load_cases()

    if args.list:
        for c in cases.values():
            print(f"{c.case_id}: {c.description}")
        return 0

    extractor = make_extractor(args.extractor)

    if args.benchmark:
        from pathlib import Path

        from .benchmark import run_benchmark, to_markdown
        client = None
        if args.baseline or args.llm_explain:
            from .llm import AnthropicClient
            client = AnthropicClient()
        baseline = None
        if args.baseline:
            from .baseline import DirectLLMBaseline
            baseline = DirectLLMBaseline(client)
        res = run_benchmark(cases, extractor=None if args.extractor == "gold" else extractor, baseline=baseline,
                            explain_client=client if args.llm_explain else None)
        out = Path(__file__).resolve().parents[1] / "results"
        out.mkdir(exist_ok=True)
        stem = f"benchmark_{args.extractor}" + ("_baseline" if args.baseline else "") + \
               ("_llmexplain" if args.llm_explain else "")
        (out / f"{stem}.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
        md = to_markdown(res)
        (out / f"{stem}.md").write_text(md)
        print(md)
        return 0

    if args.eval_extraction:
        from .extraction_eval import evaluate_extractor
        res = evaluate_extractor(extractor, cases)
        print(json.dumps(res.summary(), indent=2, default=str))
        return 0

    if args.all:
        mismatches = 0
        print(f"{'case':<5}{'rule':<10}{'status':<16}{'expected':<16}")
        for c in cases.values():
            record = build_record(c, extractor)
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

    record = build_record(cases[args.case], extractor)
    if args.policies:
        from .policies import evaluate_with_policies
        report = evaluate_with_policies(get_rule(args.rule), record, [x for x in args.policies.split(",") if x])
    else:
        report = analyze(get_rule(args.rule), record, edit_weights=args.edit_weights)
    if args.format in ("json", "both"):
        print(json.dumps(report.model_dump(mode="json"), indent=2))
    if args.format in ("text", "both"):
        client = None
        if args.llm_explain:
            from .llm import AnthropicClient
            client = AnthropicClient()
        exp = explain(report, client)
        if exp.violations:
            print(f"[LLM explanation rejected: {list(exp.violations)}; showing template]", file=sys.stderr)
        print(exp.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
