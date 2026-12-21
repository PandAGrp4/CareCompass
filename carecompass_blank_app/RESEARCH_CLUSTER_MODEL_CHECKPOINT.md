# Research-Paper Clustering Model Checkpoint — 2026-12-20

## Purpose
This model is trained only on CareCompass research-paper data. No CareCompass user records are used to fit or select clusters.

Future validated user demographic/intake data can be transformed into the same feature space and compared against the saved research-paper profiles. The output is a research-evidence match for specialists, not a diagnosis or calibrated referral probability.

## Active model
- Model name: `research_demographic_specialist_model`
- Model version: `research-gower-kmedoids-v1-b0cd76b9230f`
- Family: Missing-aware Gower distance + weighted k-medoids
- Active database model id: 1
- Eligible paper profiles: 132
- Saved paper-cluster assignments: 132
- Orphan assignments: 0
- Selected clusters: 3
- Weighted silhouette: 0.649571

## Why the model uses one profile per paper
`case_study_patient_data` contains factor/subgroup rows, not independent patients. Treating all 759 rows as independent training samples would overweight papers that report more factors.

The trainer therefore collapses each study to one aggregate research profile. A paper must contain the diabetes condition plus at least one additional usable demographic/clinical feature to enter clustering.

## Training feature coverage
Among the 132 eligible paper profiles:
- Diabetes/condition group: 132
- Age: 91
- Sex distribution: 58
- Race/ethnicity distribution: 43
- Diabetes duration: 10

Features intentionally excluded from v1:
- BMI — current research extraction does not contain standardized BMI for enough papers.
- Disease stage — too sparse.
- Comorbidities — too sparse/inconsistent.
- Location — not treated as a clinical-need feature.

## Feature weights
Missing-aware Gower distance uses:
- Condition/diabetes group: 0.40
- Age: 0.30
- Sex distribution: 0.15
- Race/ethnicity distribution: 0.10
- Diabetes duration: 0.05

Missing fields are not statistically imputed. Distance is calculated only on overlapping fields and receives a missing-overlap penalty.

Race/ethnicity has a special inference rule: it may improve contextual evidence matching, but a race/ethnicity mismatch is not allowed to reduce a specialist match.

## K selection
Candidate weighted silhouette results:
- k=2: 0.611995; sizes 61 / 71
- k=3: 0.649571; sizes 57 / 19 / 56
- k=4: 0.646363; sizes 57 / 19 / 1 / 55 — rejected because of a one-paper cluster
- k=5 through k=8: lower silhouettes and/or invalid tiny clusters

k=3 was selected because it had the strongest valid silhouette and no undersized cluster.

## Cluster summaries

### Cluster 1 — Type 2 dominant
- Size: 57 papers
- Conditions: 52 Type 2, 5 mixed
- Median age where reported: 56 years
- Age coverage: 41 papers
- Median male fraction where reported: 0.519
- Sex coverage: 23
- Race/ethnicity coverage: 16
- Median duration where reported: 12.5 years
- Representative medoid PMID: 30270717

Leading specialist evidence in this cluster includes Registered Dietitian, Nephrologist, Primary Care Physician, Ophthalmologist, and Physical Trainer.

### Cluster 2 — Type 1 dominant
- Size: 19 papers
- Conditions: 15 Type 1, 4 mixed
- Median age where reported: 41 years
- Age coverage: 17
- Median male fraction where reported: 0.4485
- Sex coverage: 8
- Race/ethnicity coverage: 4
- Median duration where reported: 33.6 years
- Representative medoid PMID: 33789909

Leading specialist evidence includes Audiologist, Registered Dietitian, Endocrinologist, Dentist, and Ophthalmologist.

### Cluster 3 — Diabetes unspecified/broad cohort
- Size: 56 papers
- Conditions: 55 diabetes-unspecified, 1 diabetic-kidney-disease profile
- Median age where reported: 54.5 years
- Age coverage: 33
- Median male fraction where reported: 0.54
- Sex coverage: 27
- Race/ethnicity coverage: 23
- Median duration where reported: 8.6 years
- Representative medoid PMID: 43147368

Leading specialist evidence includes Podiatrist, Endocrinologist, Physical Trainer, Ophthalmologist, and Neurologist.

## Future inference design
A future intake is transformed into:
- condition group
- age
- sex-at-birth representation
- race/ethnicity context
- diabetes duration, when derivable from age and age at diagnosis

The model then:
1. Measures similarity to cluster medoids.
2. Measures similarity to individual research-paper profiles.
3. Calculates a research-match score for each specialist from the strongest matching papers.
4. Calculates cluster-support score from how strongly the user's matched clusters support that specialist.
5. Measures evidence breadth by the number of supporting studies.
6. Produces a final ranking score:
   - 55% paper-profile research match
   - 35% cluster-level specialist support
   - 10% evidence breadth

These are evidence-ranking scores, not probabilities that a patient needs a doctor.

## Synthetic verification
No real users were used.

Synthetic Type 2 profile:
- Best cluster: 1
- Example top ranked evidence: Registered Dietitian, Nephrologist, Physical Trainer, Podiatrist, Ophthalmologist

Synthetic Type 1 profile:
- Best cluster: 2
- Example top ranked evidence: Audiologist, Endocrinologist, Registered Dietitian, Podiatrist, Ophthalmologist

Synthetic unspecified-diabetes profile:
- Best cluster: 3
- Example top ranked evidence: Endocrinologist, Audiologist, Podiatrist, Registered Dietitian, Ophthalmologist

The synthetic checks are software/inference checks only and are not clinical validation.

## Database artifacts
The trainer creates:
- `research_cluster_models`
- `research_cluster_assignments`

The active model JSON contains the cluster definitions and compact eligible paper profiles needed for later similarity scoring.

## Source-code branch
Development branch: `research-clustering-model`

Key files:
- `research_model_common.py`
- `train_research_model.py`
- `research_model.py`
- `verify_research_model.py`
- `research_cluster_audit.py`

The current production application is not wired to call this model yet. This preserves the requested boundary: build and validate the paper model first, then connect user intake only when explicitly requested.
