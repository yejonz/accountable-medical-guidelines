# Benchmark results

Cases: 29 synthetic records. Extractor: `rules`. Direct-LLM baseline: not run. LLM explanations: not run.

Expected labels are hand-written and **pending clinical review**; a correct solver is only as correct as the formalization and the labels.

| Metric | dev | heldout | all |
|---|---|---|---|
| Decision accuracy, gold facts | 100% (26/26) | 100% (32/32) | 100% (58/58) |
| Decision accuracy, end-to-end | 100% (26/26) | 91% (29/32) | 95% (55/58) |
| Extraction slot accuracy | 100% | 94% | 97% |
| Evidence precision / recall | 100% / 100% | 100% / 91% | 100% / 95% |
| Conflict handling | 100% (4/4) | 100% (4/4) | 100% (8/8) |
| Missing-fact resolution | 100% (4/4) | 100% (9/9) | 100% (13/13) |
| Counterfactuals found / infeasible | 6 / 12 | 5 / 14 | 11 / 26 |
| Verified pivotal-flip rate | 100% | 100% | 100% |
| Template explanation faithfulness | 100% (26/26) | 100% (32/32) | 100% (58/58) |

## Errors by component

| Case | Split | Rule | Expected | Pipeline | Attribution | Detail | Direct LLM |
|---|---|---|---|---|---|---|---|
| N | heldout | ASCO-2.2 | APPLICABLE | UNDETERMINED | EXTRACTION | her2_negative: gold=(True,) extracted=(); adjuvant_chemo_recommended: gold=(False,) extracted=() | – |
| O | heldout | ASCO-2.2 | NOT_APPLICABLE | UNDETERMINED | EXTRACTION | adjuvant_chemo_recommended: gold=(True,) extracted=() | – |
| P | heldout | ASCO-2.3 | APPLICABLE | UNDETERMINED | EXTRACTION | in_clinical_trial: gold=(False,) extracted=() | – |

## Extraction errors (all predicates, not only rule-relevant)

- N/her2_negative: MISSED gold=(True,) pred=()
- N/adjuvant_chemo_recommended: MISSED gold=(False,) pred=()
- O/adjuvant_chemo_recommended: MISSED gold=(True,) pred=()
- P/in_clinical_trial: MISSED gold=(False,) pred=()
- S/hr_positive: MISSED gold=(True,) pred=()
- Y/her2_negative: MISSED gold=(True,) pred=()
- Z/her2_negative: MISSED gold=(True,) pred=()
