# Accountable Application of Medical Guidelines — CS224V prototype

Educational research prototype that checks whether selected ASCO breast-cancer guideline
statements **apply** to **synthetic** patient records, and shows the patient facts, rule
conditions and assumptions behind each result. It is **not** a clinical decision or treatment
system. All patient notes are fictional.

Status: **Milestone 1** (offline formal solver). No LLM calls.

## Quick start

```shell
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m medical_guidelines.cli --case A --rule ASCO-2.2              # JSON report
.venv/bin/python -m medical_guidelines.cli --case E --rule ASCO-2.3 --format text
.venv/bin/python -m medical_guidelines.cli --all                                 # every case x rule vs expected
.venv/bin/python -m pytest -q
.venv/bin/python scripts/build_fixtures.py                                       # regenerate fixtures/*.jsonl
```

## Layout

| Path | Role |
|---|---|
| `medical_guidelines/models.py` | Pydantic schemas: Predicate, Assertion, Evidence, DecisionReport, ... |
| `medical_guidelines/registry.py` | Shared predicate registry (used by both rules and patient facts) |
| `medical_guidelines/formula.py` | Small typed formula AST (`Eq`, `In`, `And`, `Or`, `Not`, `Ref`) |
| `medical_guidelines/rules.py` | Hand-curated ASCO 2.2 / 2.3: named conditions, subclaims, modality, interpretations |
| `medical_guidelines/grounding.py` | Assertion layer: evidence-offset checks, conflict detection, UNRESOLVED/IMPUTED handling |
| `medical_guidelines/smt.py` | Z3 compiler (Bool vars; enums as bounded Ints) |
| `medical_guidelines/decision.py` | Three-way decision procedure, consistency checks with unsat cores, report assembly |
| `medical_guidelines/extraction.py` | `PatientExtractor` protocol + `GoldFixtureExtractor` (curated facts) |
| `medical_guidelines/verbalize.py` | Template explanation that only renders report fields |
| `medical_guidelines/cli.py` | CLI |
| `scripts/build_fixtures.py` | Source of truth for synthetic notes + gold assertions (computes offsets) |
| `fixtures/synthetic_cases.jsonl`, `fixtures/gold_assertions.jsonl` | Generated fixtures |

## Semantics

**Decision procedure.** For grounded facts `S` and a claim `φ`, check `SAT(S ∧ φ)` and
`SAT(S ∧ ¬φ)` with Z3: (T,F) `APPLICABLE`, (F,T) `NOT_APPLICABLE`, (T,T) `UNDETERMINED`,
(F,F) `INCONSISTENT`. Missing facts add no constraint. Enum domains contain only clinical values
(no `UNKNOWN`), so an unconstrained enum ranges over real values only.

**Conflicts.** Observed assertions that disagree on a predicate are detected at the assertion layer.
Any claim that mentions that predicate is labelled `CONFLICT`. Both evidence spans are kept, and no
side is used as a fact. The report also includes:
- a raw Z3 consistency check over *all* value-bearing assertions, with an unsat core;
- `conflict_resolutions`: hypothetical outcomes for each way the conflict could be resolved,
  marked `hypothetical: true` and never used as evidence;
- `conflict_robust_status`: filled in when every resolution agrees (e.g. Case I / 2.3). The headline
  status still stays `CONFLICT` (conservative policy, flagged for mentor review).

**Rule structure.** Each rule reports several named subclaims, so no single "treatment
recommended" flag is produced:
- ASCO 2.2 (`MAY_OFFER`): `population_scope`, `statement_applies` (primary).
- ASCO 2.3 (`SHOULD_NOT_ROUTINELY_OFFER`): `population_scope`, `routine_non_offer_condition`,
  `statement_applies` (primary, = scope ∧ routine condition), and `exception_engaged`
  (= scope ∧ (trial ∨ contraindicated)). When the exception is engaged, the interpretation says
  explicitly that this is **not** a positive recommendation.

**Statuses.** Input assertions can be `OBSERVED` (needs evidence spans and `DIRECT`/`INTERPRETED`
kind; `INTERPRETED` needs a derivation), `IMPUTED` (only used if its named policy is enabled; none
are by default; never overrides an observation), or `UNRESOLVED` (metadata only, never a solver
fact). `CONFLICT` is derived, not an input status.

## Synthetic cases

| Case | Purpose | ASCO-2.2 | ASCO-2.3 |
|---|---|---|---|
| A | all 2.2 conditions documented | APPLICABLE | NOT_APPLICABLE |
| B | A minus chemo assessment | UNDETERMINED | NOT_APPLICABLE |
| C | chemo would otherwise be recommended | NOT_APPLICABLE | NOT_APPLICABLE |
| D | 2.3 in scope, no trial, no contraindication | NOT_APPLICABLE | APPLICABLE |
| E | D + clear chemo contraindication | NOT_APPLICABLE | NOT_APPLICABLE (exception engaged) |
| F | A + later note "premenopausal" | CONFLICT (pivotal) | CONFLICT |
| G | HR-negative + chemo missing | NOT_APPLICABLE | NOT_APPLICABLE |
| H | menopause undocumented (age not used) | UNDETERMINED | UNDETERMINED |
| I | HER2 IHC 1+ vs 3+ in separate sections | CONFLICT (pivotal) | CONFLICT (robust: NOT_APPLICABLE) |
| J | 2.3 stage IV, exception unknown | NOT_APPLICABLE | NOT_APPLICABLE |
| K | negation + family-history traps (extractor gold) | APPLICABLE | NOT_APPLICABLE |
| L | 2.3 in scope, enrolled in trial | NOT_APPLICABLE | NOT_APPLICABLE (exception engaged) |
| M | 2.3 in scope, trial status missing | NOT_APPLICABLE | UNDETERMINED |

## Spec vs. handoff discrepancies (resolved toward the handoff / safety)

1. The spec lists `unknown` inside the `stage` and `menopause` domains. The handoff says not to
   encode lack of evidence as a clinical value. → Domains contain no `UNKNOWN`; missing facts stay
   unconstrained, and the model rejects `UNKNOWN` domain values.
2. The spec names the trial predicate `clinical_trial_context`; the handoff uses `in_clinical_trial`.
   → Uses `in_clinical_trial` (current enrollment). Whether "outside a trial" means enrollment or
   trial availability is an open question.
3. For spec Case C, "point to 2.1 as related context". The handoff says not to decide 2.1. → 2.1 is
   mentioned only as unevaluated related context.

## Requires mentor / clinical review

- **Exact ASCO wording.** All rule texts are paraphrases (`verbatim_verified: false`) and have not
  been checked against the official 2026.1.0 table.
- **2.3 exception semantics.** Currently modeled as a carve-out from the routine non-offer statement
  only.
- **Assay conventions in gold labels:** ER/PR ≥1% → HR+ (including ER+/PR− in Case L), and HER2 IHC
  0/1+ → negative, 3+ → positive. All of these are marked `INTERPRETED`.
- **Contraindication evidence.** Is "no known contraindication" enough to set
  `chemo_contraindicated = False` (Cases D, L, M)?
- **Conflict policy.** Should a non-pivotal conflict still block the headline status?
- `adjuvant_chemo_recommended` is treated as an external clinician judgment, never derived.

## Not yet built

- **Milestone 2:** MaxSMT minimum-edit counterfactuals with re-check / `verified_flip`, and
  separate missing-fact resolution analysis. The report has a `counterfactuals: []` placeholder.
- **Milestone 3:** registry-driven text extractor (rules and/or LLM) implementing
  `PatientExtractor`, evaluated against `gold_assertions.jsonl`; constrained LLM verbalizer.
- **Milestone 4:** 20–30 case benchmark, direct-LLM baseline, metrics.
