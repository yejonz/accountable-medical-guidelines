# Benchmark results (live LLM)

LLM backend: **claude-code** (`claude-opus-5-5`). Each call is a fresh, isolated headless Claude Code session (`claude -p`: no tools, no settings, no MCP, empty working directory, replacement system prompt). Claude Code adds a small harness preamble, so this approximates but is not identical to a raw Messages API call. All responses are cached in `results/llm_cache/`.

Cases: 29 synthetic records. Extractor: `llm`. Direct-LLM baseline: yes. LLM explanations: yes.

Expected labels are hand-written and **pending clinical review**; a correct solver is only as correct as the formalization and the labels.

| Metric | dev | heldout | all |
|---|---|---|---|
| Decision accuracy, gold facts | 100% (26/26) | 100% (32/32) | 100% (58/58) |
| Decision accuracy, end-to-end | 100% (26/26) | 100% (32/32) | 100% (58/58) |
| Extraction slot accuracy | 99% | 100% | 100% |
| Evidence precision / recall | 100% / 98% | 100% / 100% | 100% / 99% |
| Decision accuracy, direct LLM | 85% (22/26) | 81% (26/32) | 83% (48/58) |
| Direct LLM quote grounding | 100% | 100% | 100% |
| Conflict handling | 100% (4/4) | 100% (4/4) | 100% (8/8) |
| Missing-fact resolution | 100% (4/4) | 100% (9/9) | 100% (13/13) |
| Counterfactuals found / infeasible | 6 / 12 | 5 / 14 | 11 / 26 |
| Verified pivotal-flip rate | 100% | 100% | 100% |
| Template explanation faithfulness | 100% (26/26) | 100% (32/32) | 100% (58/58) |
| LLM explanations accepted / rejected | 25 / 1 | 29 / 3 | 54 / 4 |

## Errors by component

| Case | Split | Rule | Expected | Pipeline | Attribution | Detail | Direct LLM |
|---|---|---|---|---|---|---|---|
| H | dev | ASCO-2.2 | UNDETERMINED | UNDETERMINED | – |  | APPLICABLE |
| H | dev | ASCO-2.3 | UNDETERMINED | UNDETERMINED | – |  | NOT_APPLICABLE |
| I | dev | ASCO-2.3 | CONFLICT | CONFLICT | – |  | NOT_APPLICABLE |
| M | dev | ASCO-2.3 | UNDETERMINED | UNDETERMINED | – |  | APPLICABLE |
| T | heldout | ASCO-2.2 | CONFLICT | CONFLICT | – |  | APPLICABLE |
| T | heldout | ASCO-2.3 | CONFLICT | CONFLICT | – |  | NOT_APPLICABLE |
| AB | heldout | ASCO-2.2 | UNDETERMINED | UNDETERMINED | – |  | NOT_APPLICABLE |
| AB | heldout | ASCO-2.3 | UNDETERMINED | UNDETERMINED | – |  | APPLICABLE |
| AC | heldout | ASCO-2.2 | UNDETERMINED | UNDETERMINED | – |  | APPLICABLE |
| AC | heldout | ASCO-2.3 | UNDETERMINED | UNDETERMINED | – |  | NOT_APPLICABLE |

## Extraction errors (all predicates, not only rule-relevant)

- L/chemo_contraindicated: MISSED gold=(False,) pred=()
