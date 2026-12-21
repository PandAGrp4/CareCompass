# Demographic Research Expansion and V2 Clustering Checkpoint — 2026-12-20

## Diagnosis timing policy
Date of diagnosis, age at diagnosis, and any diagnosis-derived duration are intentionally excluded from clustering and future inference. They do not establish biological disease onset.

## Targeted research expansion
The demographic expansion focused on paper-level evidence for:
- age
- BMI / body composition
- sex
- race / ethnicity
- comorbidities
- disease severity / stage

All accepted papers were required to remain human primary research with substantive full text and to meet the existing research quality/completeness rules.

The targeted expansion added and normalized additional research beyond the previous corpus. The production database now contains:
- 469 case studies
- 870 patient/cohort rows
- 684 care-finding rows
- 365 source payloads
- 219 clean demographic paper profiles

User/application tables were unchanged during the research imports.

## Clean demographic-profile coverage
Across the 219 cleaned demographic profiles:
- Age: 84
- BMI: 38
- Sex: 56
- Race/ethnicity: 32
- Comorbidities: 57
- Severity/stage: 64

BMI and race/ethnicity remain the thinnest fields and should be treated as lower-confidence contextual features rather than mandatory inputs.

## Active V2 model
- Model id: 4
- Version: research-gower-kmedoids-v2-4b53cd4da420
- Eligible paper profiles: 223
- Selected k: 3
- Weighted silhouette: 0.57715
- Cluster sizes: 82 / 25 / 116

Feature coverage among the 223 eligible model profiles:
- Condition group: 223
- Age: 152
- BMI: 34
- Sex distribution: 103
- Race/ethnicity distribution: 59
- Comorbidity set: 38
- Severity level: 41

## V2 feature weights
- Condition/diabetes group: 0.24
- Age: 0.18
- BMI: 0.18
- Sex distribution: 0.10
- Race/ethnicity: 0.08
- Comorbidity set: 0.14
- Severity level: 0.08

The model is missing-aware: unavailable paper fields are not statistically imputed.

Race/ethnicity is contextual only and may improve a research match, but may not reduce a specialist recommendation score.

## Cluster summary
Cluster 1:
- 82 studies
- Broad/unspecified diabetes dominant
- Median age 55.78 where reported
- Median BMI 27.8 where reported
- 17 severity-profile studies

Cluster 2:
- 25 studies
- Type 1 dominant
- Median age 48.09 where reported
- Median BMI 25.39 where reported

Cluster 3:
- 116 studies
- Type 2 dominant
- Median age 57.17 where reported
- Median BMI 25.24 where reported
- Strongest overall coverage of BMI, age, comorbidities, and severity

## Conclusion
There is enough research to support a V2 demographic/clinical research-similarity model using age, BMI, sex, race/ethnicity context, comorbidities, severity/stage, and diabetes type while explicitly excluding diagnosis timing.

The strongest-supported factors are currently diabetes type and age, followed by sex. Comorbidity and severity have become usable after targeted expansion. BMI and race/ethnicity are usable but remain comparatively sparse and therefore should not dominate the result.

The model produces research-similarity/evidence-ranking scores, not calibrated probabilities that a person medically requires a specialist.
