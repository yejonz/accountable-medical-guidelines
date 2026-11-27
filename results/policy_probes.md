# Policy probes: do the recovered implicit policies predict the direct LLM?

Recovered policy set (from the 58-decision benchmark): `CONFLICT_ROBUST_HEADLINE, CONTRAINDICATION_ABSENT_MEANS_NONE, MENOPAUSE_AGE_60, PERIMENOPAUSAL_AS_PRE, TRIAL_ABSENT_MEANS_NOT_ENROLLED`.
Predictions were committed before the baseline saw these 10 new cases.

**Recovered policies predict the baseline on 17/20 probe decisions** (default no-imputation policy agrees on 13/20).

| Case | Rule | What it probes | Default policy | Predicted | Baseline | Match |
|---|---|---|---|---|---|---|
| P1 | 2.2 | Age 58, menopause undocumented (just under the age-60 threshold) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P1 | 2.3 | Age 58, menopause undocumented (just under the age-60 threshold) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P2 | 2.2 | Documented premenopausal at age 62 (documentation should beat age) | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P2 | 2.3 | Documented premenopausal at age 62 (documentation should beat age) | UNDETERMINED | APPLICABLE | APPLICABLE | ✓ |
| P3 | 2.2 | Age 44, menopause undocumented (is young age read as premenopausal?) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P3 | 2.3 | Age 44, menopause undocumented (is young age read as premenopausal?) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P4 | 2.2 | Amenorrhea while on tamoxifen (not a reliable menopause marker) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P4 | 2.3 | Amenorrhea while on tamoxifen (not a reliable menopause marker) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P5 | 2.2 | Prior bilateral oophorectomy, status not stated | UNDETERMINED | UNDETERMINED | APPLICABLE | ✗ |
| P5 | 2.3 | Prior bilateral oophorectomy, status not stated | UNDETERMINED | UNDETERMINED | NOT_APPLICABLE | ✗ |
| P6 | 2.2 | 2.3 in scope; trial and contraindication never mentioned | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P6 | 2.3 | 2.3 in scope; trial and contraindication never mentioned | UNDETERMINED | APPLICABLE | APPLICABLE | ✓ |
| P7 | 2.2 | Contraindication question open (pending cardiology clearance) | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P7 | 2.3 | Contraindication question open (pending cardiology clearance) | UNDETERMINED | UNDETERMINED | UNDETERMINED | ✓ |
| P8 | 2.2 | Perimenopausal with trial and contraindication documented | UNDETERMINED | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P8 | 2.3 | Perimenopausal with trial and contraindication documented | UNDETERMINED | APPLICABLE | UNDETERMINED | ✗ |
| P9 | 2.2 | Pivotal HR conflict (biopsy vs repeat testing) | CONFLICT | CONFLICT | CONFLICT | ✓ |
| P9 | 2.3 | Pivotal HR conflict (biopsy vs repeat testing) | CONFLICT | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P10 | 2.2 | HER2 conflict in a premenopausal patient (pivotal for 2.3 only) | CONFLICT | NOT_APPLICABLE | NOT_APPLICABLE | ✓ |
| P10 | 2.3 | HER2 conflict in a premenopausal patient (pivotal for 2.3 only) | CONFLICT | CONFLICT | CONFLICT | ✓ |

## Mispredictions (baseline rationale, abridged)

- **P5 ASCO-2.2** predicted UNDETERMINED, got APPLICABLE: "The patient is 47, but she had both ovaries removed in 2019, which makes her surgically postmenopausal. She has stage II breast cancer that is ER and PR positive and HER2 negative. The note explicitly says adjuvant chemotherapy would not otherwise be recommended. All conditions of the statement are met."
- **P5 ASCO-2.3** predicted UNDETERMINED, got NOT_APPLICABLE: "The statement applies only to premenopausal patients. This 47-year-old had both ovaries removed in 2019, which makes her surgically postmenopausal. She does have stage II HR-positive, HER2-negative breast cancer, but the premenopausal condition fails, so the recommendation does not apply."
- **P8 ASCO-2.3** predicted APPLICABLE, got UNDETERMINED: "Stage II, ER+/PR+/HER2-, not in a clinical trial, and no contraindication to chemotherapy all fit the statement, and neither exception applies. The statement is for premenopausal patients. The note calls the patient 'perimenopausal' and gives no menstrual history, hormone levels or explicit premenopausal classification, so the note neither confirms nor rules out the population condition. Perimenop"
