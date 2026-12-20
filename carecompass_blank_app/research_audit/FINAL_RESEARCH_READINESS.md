# Final research readiness checkpoint — 2026-12-20

## Scope
This checkpoint closes the CareCompass diabetes research-acquisition and full-text normalization phase used to support specialist feature selection, evidence weighting, model design, and validation.

Production PostgreSQL was not modified during this work. All new research artifacts remain on the `research-fulltext-audit` branch.

## Corpus size
- Original screened corpus: 154 unique papers
- New strict-relevance expansion: 100 unique papers
- Total unique research corpus: **254 papers**
- New-paper deduplication against original corpus: **100/100 unique; no PMID overlap**

## New 100-paper expansion standards
Every accepted paper had to satisfy all of the following:
1. PubMed-indexed.
2. Human primary research.
3. Not a review, meta-analysis, editorial, letter, comment, or case report.
4. Full text retrievable from PMC.
5. Substantive Methods and Results content present.
6. PMID not present in the original 154-paper set.
7. Direct title-level relevance to the assigned specialist and diabetes/metabolic disease.
8. Overall normalized research record completeness >= 1/3 of applicable/non-system fields.

### Final new-paper result
- Requested: 100
- Accepted: **100**
- Unique PMIDs: **100**
- Pass >=1/3: **100/100**
- Fail >=1/3: **0/100**
- Mean completeness: **76.3%**
- Minimum completeness: **60.0%**
- 1/4 fallback required: **No**

### Specialist balance
- Primary Care Physician: 12
- Endocrinologist: 12
- Ophthalmologist: 10
- Nephrologist: 10
- Neurologist: 10
- Podiatrist: 9
- Physical Trainer: 9
- Registered Dietitian: 9
- Dentist: 7
- Dermatologist: 6
- Audiologist: 6

## Secondary full-text rerun
The 19 papers previously recovered through secondary publisher/repository routes were rerun.

- Secondary papers retested: **19**
- Reproducibly retrieved on rerun: **8**
- Not reproducibly retrieved from the previous publisher/repository route: **11**
- Reproducible 8 normalized and passing >=1/3: **8/8**
- Mean completeness of reverified 8: **75.4%**
- Minimum completeness of reverified 8: **60.0%**

The 11 failed reruns remain explicitly flagged as older cached evidence and are not counted as freshly reverified full text.

## Combined full-text evidence
Current normalized full-text records meeting the 1/3 paper-level standard:
- Original first-pass normalized full texts: 68/68
- Reverified secondary full texts: 8/8
- New strict-relevance full texts: 100/100
- **Total: 176/176 passing**
- **176 / 254 = 69.3% of the total unique research corpus**
- Weighted mean normalized completeness: **~70.7%**
- Lowest current normalized paper completeness: **43.2%**, still above 1/3

The requested 1/4 fallback is not needed at the paper level because more than half of papers do not fail the 1/3 standard; in fact, none of the 176 normalized full-text records fail it.

## Data-quality cleanup performed on new 100
After extraction, a cleanup validation corrected known automated-parsing traps:
- 4 diabetes subtype labels corrected using title-level precedence.
- 11 sample-size values corrected using study-population wording.
- 32 study-period fields corrected or nulled where citation/reference years polluted the initial extraction.
- Remaining explicit title/subtype contradictions: 0.

## Readiness decision
**GREEN — sufficient research evidence to begin the clustering-model design and feature-matrix phase.**

The research corpus is now substantially larger than the initial set, balanced across all 11 specialist categories, and has enough normalized field coverage to support:
- specialist-specific feature selection,
- evidence-strength scoring,
- feature inclusion/exclusion decisions,
- model interpretation,
- validation hypotheses,
- and research-to-model traceability.

### Important modeling boundary
Research-paper cohort rows must not be treated as synthetic individual patient observations. The existing specialist KMeans implementation consumes individual patient feature vectors (age band, sex, BMI, insulin, smoking, exercise, hypertension, symptom/history fields, etc.). Research evidence should therefore justify and weight model features and validate cluster interpretation, while individual-level source data should be used to fit centroids.

## Final artifact locations
- `new100_manifest.jsonl`
- `new100_final_01.jsonl` through `new100_final_05.jsonl`
- `secondary_reverified_normalized.jsonl`
- `secondary_rerun_manifest.jsonl`
- Original normalized/full-text audit files retained alongside these artifacts.
