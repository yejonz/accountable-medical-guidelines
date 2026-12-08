# Accountable Application of Medical Guidelines — CS224V prototype

Educational research prototype that checks whether selected ASCO breast-cancer guideline
statements **apply** to **synthetic** patient records, and shows the patient facts, rule
conditions and assumptions behind each result. It is **not** a clinical decision or treatment
system. All patient notes are fictional.

Status: **Milestones 1–5 complete**: formal solver, counterfactuals, missing-fact analysis, extraction,
explanations, a 29-case benchmark, and a live run of the LLM extractor, direct-LLM baseline and LLM explanations.

## Quick start

From the repo root, install the dependencies with `uv`:

```shell
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e ".[dev]"
```

### Run Case H with the age policy off and on

Case H's note gives the patient's age as 63 and leaves menopausal status undocumented. Both commands use the rule-based extractor on the same note and run without an API key.

```shell
.venv/bin/python -m medical_guidelines.cli --case H --rule ASCO-2.2 --extractor rules --format text
.venv/bin/python -m medical_guidelines.cli --case H --rule ASCO-2.2 --extractor rules --format text --policies MENOPAUSE_AGE_60
```

The first run returns `UNDETERMINED` and lists `menopausal_status` as the missing fact. The second returns `APPLICABLE`. Under **Evidence used**, it marks `menopausal_status = POST` as `IMPUTED` and quotes “63-year-old” to show which detail in the note triggered the policy.

### Other commands

```shell
.venv/bin/python -m medical_guidelines.cli --case A --rule ASCO-2.2              # JSON report
.venv/bin/python -m medical_guidelines.cli --case E --rule ASCO-2.3 --format text
.venv/bin/python -m medical_guidelines.cli --case A --rule ASCO-2.2 --edit-weights '{"menopausal_status": 5, "adjuvant_chemo_recommended": 1}'
.venv/bin/python -m medical_guidelines.cli --case K --rule ASCO-2.2 --extractor rules --format text   # from raw note text
.venv/bin/python -m medical_guidelines.cli --eval-extraction --extractor rules                       # score vs gold
.venv/bin/python -m medical_guidelines.cli --benchmark --extractor rules                            # writes results/
.venv/bin/python scripts/run_live_benchmark.py                                # live LLM via isolated `claude -p` sessions
.venv/bin/python scripts/run_live_benchmark.py --backend api                  # ...or via the Anthropic API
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
| `medical_guidelines/counterfactuals.py` | Task A: strict known-fact edits via Z3 `Optimize` (MaxSMT) + re-verified flips |
| `medical_guidelines/missing_facts.py` | Task B: uncertainty resolution for UNDETERMINED results |
| `medical_guidelines/pipeline.py` | `analyze()` = decision + Task A + Task B (used by the CLI) |
| `medical_guidelines/extraction.py` | `PatientExtractor` protocol + `GoldFixtureExtractor` (curated facts) |
| `medical_guidelines/extract_rules.py` | Deterministic registry-targeted extractor (negation, family history, assay conventions) |
| `medical_guidelines/extract_llm.py` | Optional LLM extractor: schema-restricted to registry IDs; code verifies quotes and computes offsets |
| `medical_guidelines/extraction_eval.py` | Extractor vs gold: slot accuracy, evidence precision/recall, downstream decision agreement |
| `medical_guidelines/llm.py` | `LLMClient` protocol, `AnthropicClient` (Claude, structured outputs), `FakeLLMClient` |
| `medical_guidelines/verbalize.py` | Template explanation, `check_faithfulness`, constrained LLM `explain()` with template fallback |
| `medical_guidelines/baseline.py` | Direct-LLM baseline: same paraphrased excerpt, notes and label definitions; no solver |
| `medical_guidelines/benchmark.py` | Component-wise metrics per split, failure attribution, markdown report |
| `medical_guidelines/policies.py` | Named, switchable reasoning policies (imputation + reporting) |
| `medical_guidelines/policy_analysis.py` | Sensitivity over all policy combinations; recovery of the baseline's implicit policies |
| `scripts/run_policy_probes.py` | `--analysis`, `--predict` (freeze), `--run` (live probes vs frozen predictions) |
| `medical_guidelines/cli.py` | CLI |
| `scripts/build_fixtures.py` | Source of truth for synthetic notes + gold assertions (computes offsets) |
| `results/benchmark_rules.{md,json}` | Latest offline benchmark (rule-based extractor) |
| `scripts/run_live_benchmark.py` | Live run: parallel prefetch into the cache, then the benchmark |
| `results/benchmark_live_llm.{md,json}`, `results/llm_cache/` | Live LLM results; every prompt and response is cached for audit and replay |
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

**Strict counterfactuals (Task A).** These only run when the baseline is determinate
(`APPLICABLE` or `NOT_APPLICABLE`). The goal is the opposite *determinate* result, so the
constraint must hold for **every** completion of the remaining unknowns (`∀u. φ(x′,u)`, expanded
over the finite domains). Just finding a model of φ is not enough: in Case G, editing HR alone
would leave the result `UNDETERMINED`, so the answer is reported as `INFEASIBLE`.
- **Hard constraints:** the rule formula, the domain axioms, and any known facts that are not editable.
- **Soft constraints:** keep each editable fact unchanged, with cost = its weight. Weights default
  to 1 for every rule predicate; `--edit-weights` overrides them, and omitted predicates are not editable.
- **Output:** every minimum-cost edit set is listed. Each one is applied to a copy of the record as
  `IMPUTED`/`COUNTERFACTUAL_EDIT` assertions and re-run through the normal decision procedure;
  `verified_flip` is true only for the opposite determinate result.
- **Testing:** the tests check the edit costs against brute-force enumeration on every determinate fixture.

**Missing-fact analysis (Task B).** This only runs when the result is `UNDETERMINED`. It reports:
- what happens if each single unresolved fact becomes known;
- the minimal sets of facts that would always settle the result;
- every completion and its outcome, marked hypothetical.

When the result is already determinate, it lists the unknowns that cannot change it. This
analysis is never counted as a counterfactual: in the CLI report, Case B's counterfactual is
`NOT_ELIGIBLE` and its missing-fact analysis is `UNCERTAINTY_RESOLUTION`.

**Extraction.** Every extractor implements `PatientExtractor` and may only emit registry predicate IDs.
- **Rule-based extractor:** never uses sentences about relatives as patient evidence; handles
  negation per pattern ("not enrolled", "no known contraindication"); leaves ambiguous findings
  UNRESOLVED with their span (HER2 IHC 2+, perimenopausal, a contraindication not stated as "clear",
  a single negative receptor).
- **LLM extractor:** must return verbatim quotes. The code locates each quote and computes its offsets.
  Items are rejected and logged when the quote is not in the note, appears more than once, or the value is
  outside the domain. A predicate with no surviving item becomes UNRESOLVED.

**Explanations.** `check_faithfulness` enforces the explanation contract:
- the stated `Status:` must equal the solver's status;
- no unqualified treatment directive, and "may" is never upgraded to "should";
- every double-quoted span must be verbatim evidence or the rule paraphrase;
- an unresolved predicate is never stated with a value.

An LLM explanation that fails any check is replaced by the template, and the violations are logged.
Every template explanation passes the checker (tested).

**LLM usage.** Install with `pip install -e ".[llm]"`. Credentials come from the environment
(`ANTHROPIC_API_KEY` or `ant auth login`), and keys are never committed. The default model is
`claude-opus-5-5` with structured JSON output. Server-side refusal fallbacks are on
(`fallbacks="default"`); pass `use_fallbacks=False` to disable them. The live test only runs with
`RUN_LIVE_LLM=1`.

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

## Benchmark (Milestone 4)

The benchmark has 29 synthetic cases, giving 58 (case × rule) decisions:
- **dev split (A–M):** used while developing the extractor.
- **held-out split (N–AC):** gold labels were written and committed (`5522bf7`) before any extractor
  was run on them. The held-out cases cover abbreviations, paraphrases, a "No ... yet" pending
  decision, family-history traps, patient preference vs. clinician judgment, HER2 2+, perimenopausal
  status, age with undocumented menopause, a non-pivotal stage conflict, a pivotal cross-note
  menopause conflict, and a matched pair (relative vs. clear contraindication).

Offline results (`results/benchmark_rules.md`):

| Metric | dev | held-out |
|---|---|---|
| Decision accuracy, gold facts (formalization + solver) | 100% (26/26) | 100% (32/32) |
| Decision accuracy, end-to-end with rule extractor | 100% (26/26) | 91% (29/32) |
| Extraction slot accuracy / evidence precision / recall | 100 / 100 / 100% | 94 / 100 / 91% |
| Conflict handling · missing-fact resolution · verified flip rate · template faithfulness | 100% each | 100% each |

On held-out data, every extraction error is an **omission**: unusual phrasings such as
"HER2 1+ by IHC", "adj chemo not indicated", "chemotherapy is recommended in the adjuvant setting"
and "not participating in any clinical trial" were missed. There were no wrong or fabricated values,
so every end-to-end error degrades to `UNDETERMINED` rather than a wrong determinate result. The
extractor was deliberately **not** tuned on these cases.

The gold-facts accuracy checks **consistency, not clinical correctness**. It shows that the formalization
reproduces the hand-written labels, and the same people wrote both, so both need clinical review.

### Live LLM run (`results/benchmark_live_llm.md`)

**Setup**
- Model: `claude-opus-5-5`, effort `medium`; 145 calls, 0 failures.
- Each call was a fresh, isolated headless Claude Code session (`claude -p`): no tools, no settings
  sources, no MCP servers, an empty working directory, and a replacement system prompt. A probe confirmed
  that these sessions see no project files, gold labels, CLAUDE.md or memory.
- Claude Code adds a small harness preamble, so this approximates but is not identical to a raw
  Messages API call.
- Reported cost at list price was $3.90.
- `scripts/run_live_benchmark.py --backend api` runs the same benchmark through the API.

**Results**

| Metric | dev | held-out | all |
|---|---|---|---|
| End-to-end accuracy, **LLM extractor + Z3 solver** | 100% (26/26) | 100% (32/32) | 100% (58/58) |
| LLM extraction slot accuracy / evidence precision | 99% / 100% | 100% / 100% | 100% / 100% |
| Accuracy, **direct LLM** (same excerpt, notes and label definitions) | 85% (22/26) | 81% (26/32) | 83% (48/58) |
| Direct-LLM quote grounding | 100% | 100% | 100% |
| LLM explanations passing the faithfulness check | 25/26 | 29/32 | 54/58 |

**Why the direct LLM missed 10 decisions** (from its own rationales)

| Pattern | Rows | Notes |
|---|---|---|
| Inferred menopause from age | H, AC (both rules) | "at 63 she meets the standard age-based definition (age 60 or older)". The spec forbids age inference, but age ≥60 is a common clinical definition of postmenopausal. **Mentor question:** should the registry add a named, labelled `IMPUTED` age policy? |
| Mapped perimenopausal status | AB (both rules) | Treated it as not postmenopausal (2.2) and as premenopausal (2.3), a common convention. **Mentor question.** |
| Assumed an unstated fact was false | M (2.3) | "The note does not mention a clinical trial, so I treated this as standard care outside a trial." This is the unknown-vs-false error the formal pipeline is built to avoid. |
| Non-pivotal conflict | T (both rules), I (2.3) | The baseline noticed the conflict, said it did not change the outcome, and answered with what our `conflict_robust_status` reports. It is scored wrong only because our policy keeps the headline status as `CONFLICT`. Counting these as correct gives 88% (51/58). |

Takeaways:
- **The architecture's advantage here comes from explicit epistemic policy, not raw extraction
  ability.** The LLM extractor was nearly perfect. The direct LLM's errors are silent assumptions:
  plausible defaults applied without saying so.
- **Several of those assumptions may be clinically reasonable.** The formal system makes each one a
  visible, reviewable policy choice instead of an implicit guess.

**Faithfulness-checker revisions (disclosed).** The checker was revised twice after seeing live
outputs, and all results were re-scored from the cache with no new model calls.
1. After a one-case smoke test (before the full run), quotes may be any verbatim string from the
   structured report, not only patient evidence.
2. After the full run:
   - quote matching normalizes case, surrounding punctuation and ID underscores;
   - quoted modality words ("should", "must") are allowed;
   - markdown emphasis is stripped so that "does **not** mean ... positively recommends" is read as negated.

With the original checker, 23 of 58 explanations were rejected; every rejection was a false positive
of the kinds above. The 4 that remain rejected are real misquotes: the model put a *paraphrase* of the
2.2 chemotherapy condition in quotation marks. Fabricated patient-evidence quotes, wrong statuses and
upgraded modality are still rejected (tested).

## Policy analysis (Milestone 5)

Clinician labels were not available in time, so we tested the *policy choices* themselves. Every
assumption the default pipeline refuses to make is now a **named, switchable policy**
(`medical_guidelines/policies.py`):

- **Imputation policies** add `IMPUTED` facts labelled with the policy ID and the note text they
  relied on. They fire only when the predicate has no value. They never override an observation.
  An ambiguous mention, such as "relative contraindication" or "pending cardiology clearance",
  blocks the "absent means none" defaults.
- **The reporting policy** `CONFLICT_ROBUST_HEADLINE` headlines the robust result of a non-pivotal
  conflict, but keeps the conflicting evidence in the report for review.

CLI example: `python -m medical_guidelines.cli --case H --rule ASCO-2.2 --policies MENOPAUSE_AGE_60 --format text`.

**1. Sensitivity (`results/policy_analysis.md`).** All 58 decisions were re-run under every policy
combination (2⁶ = 64).
- **48/58 decisions are identical under every combination.** The other 10 depend on a policy:

| Policy | Changes on its own |
|---|---|
| `MENOPAUSE_AGE_60` | H and AC under both rules: UNDETERMINED → determinate |
| `PERIMENOPAUSAL_AS_PRE` | AB 2.2 |
| `TRIAL_ABSENT_MEANS_NOT_ENROLLED` | M 2.3 |
| `CONFLICT_ROBUST_HEADLINE` | T under both rules, I 2.3 |
| `CONTRAINDICATION_ABSENT_MEANS_NONE` | nothing alone. Together with perimenopausal→PRE and the trial default it flips AB 2.3, and all three are needed. |
| `MENOPAUSE_BILATERAL_OOPHORECTOMY` | nothing in the benchmark (added after the probes) |

**2. Recovering the direct LLM's implicit policies.** With default policies, the formal system
agrees with the direct-LLM baseline on 48/58 decisions. With five named policies it agrees on
**58/58**: age ≥60 → POST, perimenopausal → PRE, trial not mentioned → not enrolled,
contraindication not mentioned → none, and robust conflict headline. Those five assumptions fully
account for every disagreement. *Caveat:* we wrote the policies after reading the baseline's
rationales, so this step is post hoc.

**3. Held-out test of the recovered policies (`results/policy_probes.md`).** Ten new probe cases
(`fixtures/policy_probes*.jsonl`) were written to test those policies at their edges: age 58 and
age 44 with no menopause documented, documented PRE at age 62, amenorrhea on tamoxifen,
oophorectomy, unmentioned trial status, a pending-clearance contraindication, perimenopausal
status, and pivotal vs non-pivotal conflicts. The predictions were committed (`4685ccf`) before
the baseline saw the probes.
- **The recovered policies predicted the baseline on 17/20 probe decisions.** The no-assumption
  default predicts only 13/20.
- **Confirmed behaviour:** the age inference has a threshold of about 60; no premenopausal status
  is inferred from youth; documentation beats age; amenorrhea on tamoxifen is not treated as
  menopause; an ambiguous contraindication blocks the default; pivotal conflicts are still flagged.
- **A new implicit policy (P5):** the baseline treats prior bilateral oophorectomy as
  postmenopausal. That is a standard clinical criterion, and it is now available as
  `MENOPAUSE_BILATERAL_OOPHORECTOMY`.
- **An inconsistency (P8):** for a perimenopausal patient, the baseline treated her as *not
  postmenopausal* for 2.2 but would not treat her as *premenopausal* for 2.3. In benchmark case AB
  it did map perimenopausal to premenopausal for 2.3. Its implicit policy is applied
  inconsistently, which a named policy cannot do. This is a single sample, so it may partly be
  sampling noise.

**Sources checked (Nov 2026).** These are the conventions the policies and gold labels rely on,
checked against published text.

| Convention | Status | Citation |
|---|---|---|
| Menopause: age ≥60, prior bilateral oophorectomy, or amenorrhea ≥12 mo at age <60 *without* chemo, tamoxifen, toremifene or ovarian suppression plus postmenopausal FSH/estradiol; on tamoxifen at age <60, FSH/estradiol are required | Verified through secondary sources (NCCN itself needs a login) | NCCN Breast "Definition of Menopause", quoted in SEOM 2018 guideline Table 5, *Clin Transl Oncol* 2019;21:31–45, doi:10.1007/s12094-018-02010-w |
| Perimenopausal → premenopausal | **No authoritative source found** | ABC5 (*Ann Oncol* 2020;31:1623–49) groups pre- and perimenopausal women only for advanced disease with ovarian suppression |
| HER2 IHC 0/1+ negative, 2+ equivocal (ISH required), 3+ positive | Verified | Wolff et al., *JCO* 2018;36:2105–22, doi:10.1200/JCO.2018.77.8738; affirmed 2023, *JCO* 41:3867–72, doi:10.1200/JCO.22.02864. The 2023 update says it is "premature to create new result categories (eg, HER2-Low)". |
| ER/PgR ≥1% positive (1–10% "ER Low Positive" applies to ER only) | Verified | Allison et al., *JCO* 2020;38:1346–66, doi:10.1200/JCO.19.02309 |
| ASCO 2.2 / 2.3 wording | **Not verified** | The DOI 10.1200/JCO-26-02034 resolves to Caswell-Jin JL et al., "Medical Therapy for HR+/HER2− Stage I–III Breast Cancer: ASCO Living Guideline, Version 2026.1.0", *JCO* 2026, but the full text is behind access controls. In the earlier Korde et al. 2021 guideline (*JCO* 39:1485–505, Recs 4.2/4.3), the premenopausal recommendation reads "should not be routinely offered outside of a clinical trial", with **no** chemotherapy-contraindication exception. Our 2.3 exception therefore depends on the 2026 text, which needs to be read through library access. |

Notes on fit:
- **NCCN supports two of the policies.** It covers `MENOPAUSE_AGE_60` and
  `MENOPAUSE_BILATERAL_OOPHORECTOMY`, so both are standard criteria rather than guesses.
- **NCCN agrees with the probe P4 label.** Its tamoxifen caveat is why P4 (amenorrhea on
  tamoxifen at age 52) is labelled UNDETERMINED, and the direct LLM agreed.
- **`PERIMENOPAUSAL_AS_PRE` has no citable support.**

**Takeaway.** The direct LLM is not simply less accurate. It applies a mostly consistent set of
unstated policies: plausible defaults, some of them standard clinical criteria, applied silently
and sometimes inconsistently. The formal system turns each one into a named switch whose effect on
every decision can be measured. Which policies to adopt is a clinical decision we have not made.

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
- **Counterfactual edit weights.** Uniform by default. Should clinician-judgment predicates
  cost less to edit than biological ones?
- **Conflict policy.** Should a non-pivotal conflict still block the headline status? In the live run,
  the direct LLM chose to report the robust answer instead.
- **Age and perimenopause.** Should menopausal status be imputable from age (e.g. ≥60) under a named
  policy, and how should "perimenopausal" map? These account for 6 of the direct LLM's 10 misses.
- `adjuvant_chemo_recommended` is treated as an external clinician judgment, never derived.

## Not yet built / caveats

- **Live API run:** the live numbers above come from Claude Code sessions. A raw Messages API run
  (`--backend api`) would remove the harness-preamble caveat.
- **Run-to-run variance:** each prompt was sampled once. Repeat runs would show how much the numbers vary.
- **Mentor/clinical review** of the rule semantics, the assay conventions and all 29 expected labels.
- **Extractor coverage:** the omissions found on the held-out split should be fixed only after
  writing a fresh held-out set, so that the next score stays honest.
