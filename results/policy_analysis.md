# Policy sensitivity analysis

58 decisions (gold facts) re-decided under all 64 combinations of 6 named policies. No model calls; the direct-LLM answers come from the cached live run.

**48/58 decisions are identical under every policy combination.** The other 10 depend on at least one policy choice: AB/ASCO-2.2, AB/ASCO-2.3, AC/ASCO-2.2, AC/ASCO-2.3, H/ASCO-2.2, H/ASCO-2.3, I/ASCO-2.3, M/ASCO-2.3, T/ASCO-2.2, T/ASCO-2.3.

## Policies

| Policy | Kind | What it does | Source / status |
|---|---|---|---|
| `MENOPAUSE_AGE_60` | IMPUTATION | If menopausal status is undocumented and the note gives an age of 60 or older, treat as postmenopausal. | Mirrors the 'age >= 60' criterion of the NCCN Breast Cancer Guidelines, 'Definition of Menopause' (verified via secondary sources quoting it: SEOM 2018 guideline Table 5, Clin Transl Oncol 2019;21:31-45, doi:10.1007/s12094-018-02010-w). |
| `MENOPAUSE_BILATERAL_OOPHORECTOMY` | IMPUTATION | If menopausal status is not stated but a prior bilateral oophorectomy is documented, treat as postmenopausal. | Mirrors the 'prior bilateral oophorectomy' criterion of the NCCN Breast Cancer Guidelines, 'Definition of Menopause' (verified via secondary sources quoting it: SEOM 2018 guideline Table 5, Clin Transl Oncol 2019;21:31-45, doi:10.1007/s12094-018-02010-w). Discovered from the direct LLM's behaviour on policy probe P5, after predictions were frozen. |
| `PERIMENOPAUSAL_AS_PRE` | IMPUTATION | Treat a documented 'perimenopausal' status as premenopausal. | No authoritative source found; an informal convention only (ABC5 groups pre- and perimenopausal women only in the advanced, ovarian-suppression setting). |
| `TRIAL_ABSENT_MEANS_NOT_ENROLLED` | IMPUTATION | If the notes never mention a clinical trial, treat the patient as not enrolled. | Pragmatic documentation assumption; mirrors the direct-LLM baseline's behaviour. |
| `CONTRAINDICATION_ABSENT_MEANS_NONE` | IMPUTATION | If the notes never mention a chemotherapy contraindication, treat as no clear contraindication. | Pragmatic documentation assumption; mirrors the direct-LLM baseline's behaviour. |
| `CONFLICT_ROBUST_HEADLINE` | REPORTING | If every resolution of a conflict gives the same result, headline that result (conflict kept as a warning). | Reporting convenience; the default keeps CONFLICT to force human review. |

## What each policy changes on its own

| Policy | Decisions changed |
|---|---|
| `MENOPAUSE_AGE_60` | H 2.2: UNDETERMINED → APPLICABLE; H 2.3: UNDETERMINED → NOT_APPLICABLE; AC 2.2: UNDETERMINED → APPLICABLE; AC 2.3: UNDETERMINED → NOT_APPLICABLE |
| `MENOPAUSE_BILATERAL_OOPHORECTOMY` | none |
| `PERIMENOPAUSAL_AS_PRE` | AB 2.2: UNDETERMINED → NOT_APPLICABLE |
| `TRIAL_ABSENT_MEANS_NOT_ENROLLED` | M 2.3: UNDETERMINED → APPLICABLE |
| `CONTRAINDICATION_ABSENT_MEANS_NONE` | none |
| `CONFLICT_ROBUST_HEADLINE` | I 2.3: CONFLICT → NOT_APPLICABLE; T 2.2: CONFLICT → APPLICABLE; T 2.3: CONFLICT → NOT_APPLICABLE |

## Changes that need policies in combination

- AB ASCO-2.3: UNDETERMINED changes only under {CONTRAINDICATION_ABSENT_MEANS_NONE, PERIMENOPAUSAL_AS_PRE, TRIAL_ABSENT_MEANS_NOT_ENROLLED}

## Recovering the direct LLM's implicit policies

Agreement with the direct-LLM baseline: **48/58** with default policies, **58/58** at best.

Smallest policy sets that reach the best agreement:

- {CONFLICT_ROBUST_HEADLINE, CONTRAINDICATION_ABSENT_MEANS_NONE, MENOPAUSE_AGE_60, PERIMENOPAUSAL_AS_PRE, TRIAL_ABSENT_MEANS_NOT_ENROLLED}

Gain from each policy alone: `MENOPAUSE_AGE_60` +4, `MENOPAUSE_BILATERAL_OOPHORECTOMY` +0, `PERIMENOPAUSAL_AS_PRE` +1, `TRIAL_ABSENT_MEANS_NOT_ENROLLED` +1, `CONTRAINDICATION_ABSENT_MEANS_NONE` +0, `CONFLICT_ROBUST_HEADLINE` +3

Disagreements that no policy combination explains (0):

- none
