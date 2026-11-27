"""Milestone 5: policy sensitivity analysis + held-out test of the recovered implicit policies.

    python scripts/run_policy_probes.py --analysis   # offline: results/policy_analysis.{md,json}
    python scripts/run_policy_probes.py --predict    # offline: freeze predictions for the probe cases
    python scripts/run_policy_probes.py --run        # live: direct-LLM baseline on the probes, scored vs predictions

The policy set used for prediction is the one recovered from the benchmark run
(the minimal set giving best agreement in results/policy_analysis.json).
Predictions are written and committed before the baseline sees the probes.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from medical_guidelines.baseline import DirectLLMBaseline  # noqa: E402
from medical_guidelines.extraction import GoldFixtureExtractor, build_record, load_cases  # noqa: E402
from medical_guidelines.policies import evaluate_with_policies  # noqa: E402
from medical_guidelines.policy_analysis import run_policy_analysis, to_markdown  # noqa: E402
from medical_guidelines.rules import RULES  # noqa: E402

RES = ROOT / "results"
PRED = RES / "policy_probe_predictions.json"


def probes():
    cases = load_cases(filename="policy_probes.jsonl")
    gx = GoldFixtureExtractor(gold_file="policy_probes_gold.jsonl")
    return cases, {cid: build_record(c, gx) for cid, c in cases.items()}


def analysis() -> None:
    res = run_policy_analysis()
    (RES / "policy_analysis.json").write_text(json.dumps(res, indent=2, default=sorted) + "\n")
    md = to_markdown(res)
    (RES / "policy_analysis.md").write_text(md)
    print(md)


def predict() -> None:
    res = json.loads((RES / "policy_analysis.json").read_text())
    recovered = res["baseline_agreement"]["minimal_best_policy_sets"][0]
    cases, recs = probes()
    rows = []
    for cid, c in cases.items():
        for rid in RULES:
            rows.append({"case": cid, "rule": rid, "description": c.description,
                         "default_policy": evaluate_with_policies(RULES[rid], recs[cid]).status.value,
                         "predicted_baseline": evaluate_with_policies(RULES[rid], recs[cid], recovered).status.value})
    PRED.write_text(json.dumps({"recovered_policies": recovered, "rows": rows}, indent=2) + "\n")
    print(f"froze {len(rows)} predictions under {recovered} -> {PRED}")


def run(workers: int) -> None:
    from medical_guidelines.llm import CachedLLMClient, ClaudeCodeClient

    pred = json.loads(PRED.read_text())
    cases, _ = probes()
    client = CachedLLMClient(ClaudeCodeClient(), RES / "llm_cache")
    bl = DirectLLMBaseline(client)
    rows = pred["rows"]

    def decide(row):
        d = bl.decide(RULES[row["rule"]], cases[row["case"]].notes)
        return {**row, "baseline": d.status.value if d.status else None, "baseline_error": d.error,
                "baseline_rationale": d.rationale}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        out = list(pool.map(decide, rows))
    scored = [r for r in out if r["baseline"]]
    hit = sum(r["baseline"] == r["predicted_baseline"] for r in scored)
    default_hit = sum(r["baseline"] == r["default_policy"] for r in scored)
    (RES / "policy_probes.json").write_text(json.dumps({"recovered_policies": pred["recovered_policies"],
                                                         "prediction_accuracy": [hit, len(scored)],
                                                         "default_policy_agreement": [default_hit, len(scored)],
                                                         "rows": out}, indent=2) + "\n")
    L = ["# Policy probes: do the recovered implicit policies predict the direct LLM?", "",
         f"Recovered policy set (from the 58-decision benchmark): `{', '.join(pred['recovered_policies'])}`.",
         "Predictions were committed before the baseline saw these 10 new cases.", "",
         f"**Recovered policies predict the baseline on {hit}/{len(scored)} probe decisions** "
         f"(default no-imputation policy agrees on {default_hit}/{len(scored)}).", "",
         "| Case | Rule | What it probes | Default policy | Predicted | Baseline | Match |",
         "|---|---|---|---|---|---|---|"]
    for r in out:
        ok = "✓" if r["baseline"] == r["predicted_baseline"] else "✗"
        L.append(f"| {r['case']} | {r['rule'].replace('ASCO-', '')} | {r['description']} | {r['default_policy']} | "
                 f"{r['predicted_baseline']} | {r['baseline'] or 'error'} | {ok} |")
    misses = [r for r in out if r["baseline"] != r["predicted_baseline"]]
    if misses:
        L += ["", "## Mispredictions (baseline rationale, abridged)", ""]
        for r in misses:
            L.append(f"- **{r['case']} {r['rule']}** predicted {r['predicted_baseline']}, got {r['baseline']}: "
                     f"\"{(r['baseline_rationale'] or r['baseline_error'] or '')[:400]}\"")
    md = "\n".join(L) + "\n"
    (RES / "policy_probes.md").write_text(md)
    print(md)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", action="store_true")
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.analysis:
        analysis()
    if a.predict:
        predict()
    if a.run:
        run(a.workers)
