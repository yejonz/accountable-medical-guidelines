"""Live LLM benchmark: LLM extractor + direct-LLM baseline + constrained LLM explanations.

Backend: fresh isolated headless Claude Code sessions (``claude -p``; no API key
needed) or the Anthropic API (``--backend api``). Every response is cached under
results/llm_cache/ so the run is reproducible, resumable and auditable.

    python scripts/run_live_benchmark.py --cases A          # smoke test
    python scripts/run_live_benchmark.py --workers 4        # full run
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from medical_guidelines.baseline import BASELINE_SYSTEM, SCHEMA as BASELINE_SCHEMA, DirectLLMBaseline, baseline_prompt  # noqa: E402
from medical_guidelines.benchmark import run_benchmark, to_markdown  # noqa: E402
from medical_guidelines.extract_llm import SYSTEM_PROMPT, LLMExtractor, extraction_prompt, response_schema  # noqa: E402
from medical_guidelines.extraction import build_record, load_cases  # noqa: E402
from medical_guidelines.llm import AnthropicClient, CachedLLMClient, ClaudeCodeClient  # noqa: E402
from medical_guidelines.pipeline import analyze  # noqa: E402
from medical_guidelines.registry import DEFAULT_REGISTRY  # noqa: E402
from medical_guidelines.rules import RULES  # noqa: E402
from medical_guidelines.verbalize import LLM_VERBALIZER_SYSTEM, _llm_payload  # noqa: E402


def requests_for(cases) -> list[tuple]:
    reqs = []
    for cid, case in cases.items():
        reqs.append(("json", SYSTEM_PROMPT, extraction_prompt(case.notes, DEFAULT_REGISTRY),
                     response_schema(DEFAULT_REGISTRY), f"extract:{cid}"))
        gold = build_record(case)
        for rid, rule in RULES.items():
            if rid not in case.expected:
                continue
            reqs.append(("json", BASELINE_SYSTEM, baseline_prompt(rule, case.notes), BASELINE_SCHEMA,
                         f"baseline:{cid}:{rid}"))
            reqs.append(("text", LLM_VERBALIZER_SYSTEM, _llm_payload(analyze(rule, gold)), None,
                         f"explain:{cid}:{rid}"))
    return reqs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["claude-code", "api"], default="claude-code")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--cases", nargs="*", help="subset of case IDs (default: all)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    cases = load_cases()
    if args.cases:
        cases = {k: cases[k] for k in args.cases}
    inner = ClaudeCodeClient(model=args.model) if args.backend == "claude-code" else AnthropicClient(model=args.model)
    client = CachedLLMClient(inner, ROOT / "results" / "llm_cache")

    reqs = requests_for(cases)
    print(f"{len(reqs)} requests ({args.backend}, {args.model}); prefetching with {args.workers} workers", flush=True)
    t0, failures = time.time(), []

    def call(r):
        kind, system, user, schema, label = r
        if kind == "json":
            client.complete_json(system=system, user=user, schema=schema)
        else:
            client.complete_text(system=system, user=user)
        return label

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(call, r): r[-1] for r in reqs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001 - report and continue
                failures.append((futs[f], str(e)))
            if i % 10 == 0 or i == len(reqs):
                print(f"  {i}/{len(reqs)} done ({time.time() - t0:.0f}s, {len(failures)} failed)", flush=True)
    for label, err in failures:
        print(f"FAILED {label}: {err}", flush=True)

    # Benchmark from cache (failed requests are retried once here, then recorded as errors).
    res = run_benchmark(cases, extractor=LLMExtractor(client), baseline=DirectLLMBaseline(client),
                        explain_client=client)
    res["config"].update({"llm_backend": args.backend, "model": args.model,
                          "prefetch_failures": [f"{label}: {err}" for label, err in failures],
                          "reported_cost_usd_this_run": round(getattr(inner, "total_cost_usd", 0.0), 4)})
    stem = "benchmark_live_llm" if not args.cases else "benchmark_live_llm_subset"
    out = ROOT / "results"
    (out / f"{stem}.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
    backend_note = (
        f"LLM backend: **{args.backend}** (`{args.model}`). "
        + ("Each call is a fresh, isolated headless Claude Code session (`claude -p`: no tools, no settings, "
           "no MCP, empty working directory, replacement system prompt). Claude Code adds a small harness preamble, "
           "so this approximates but is not identical to a raw Messages API call. "
           if args.backend == "claude-code" else "")
        + "All responses are cached in `results/llm_cache/`.\n\n"
    )
    md = to_markdown(res).replace("# Benchmark results\n\n", "# Benchmark results (live LLM)\n\n" + backend_note, 1)
    (out / f"{stem}.md").write_text(md)
    print(md)
    print(f"cache hits={client.hits} misses={client.misses}; reported cost this run ${res['config']['reported_cost_usd_this_run']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
