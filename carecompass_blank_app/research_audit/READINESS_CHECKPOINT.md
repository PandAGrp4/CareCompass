# Research readiness checkpoint — 2026-12-20

## Full-text recovery
- Screened papers: 154
- Initial full-text recovery: 68
- Secondary full-text additions: 19
- Total full-text recovered: 87 (56.5%)
- Unresolved after secondary public-source search: 67 (43.5%)
- Threshold policy: use 1/3 of applicable/non-system fields unless more than half of papers fail; fall back to 1/4 only if that happens.

## Normalized full-text completeness
Current fully normalized papers: 68

Paper-level aggregate completeness (study + patient/cohort + finding rows, excluding system/audit fields):
- Pass at >= 1/3: 68/68 (100%)
- Fail at >= 1/3: 0/68
- Mean completeness: 61.9%
- Median completeness: 64.9%
- Lowest observed completeness: 43.2%

Table-row completeness:
- case_studies: 68/68 pass 1/3; mean 73.4%
- case_study_care_findings: 48/48 pass 1/3; mean 73.8%
- case_study_patient_data: 32/68 pass 1/3; mean 40.4%
  - At 1/4, 68/68 patient-data rows pass.
  - Patient-data sparsity is expected because the table mixes mutually non-applicable demographic/cohort/result fields.

## Decision
- Do NOT lower the paper-level threshold to 1/4: more than half of papers do not fail the 1/3 rule.
- Research evidence is sufficient to begin model design / feature-selection work.
- Do not treat study-level aggregate rows as individual patient observations for KMeans training.
- Existing specialist KMeans models require complete individual patient feature vectors from the project codebook; research papers are appropriate for evidence validation, feature justification, specialist mapping, and model interpretation rather than direct row-for-row training examples.
- Parse the 19 newly recovered secondary full texts into the normalized schema before declaring the research dataset final/locked.
