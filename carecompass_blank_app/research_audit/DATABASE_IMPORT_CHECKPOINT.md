# Database Research Import Checkpoint — 2026-12-20

## Result
The finalized CareCompass research corpus was successfully imported into the production PostgreSQL database.

The import was performed transactionally. Failed schema-compatibility attempts rolled back before commit. The successful import merged the finalized corpus with the existing research rather than deleting unique legacy studies.

## Why the old 104 studies were preserved
A dry-run deduplication check compared the finalized 254-paper corpus against all 104 pre-existing `case_studies` records using:
1. PMID
2. normalized DOI
3. normalized title

Exact matches found: **0**.

Deleting the old 104 rows would therefore have discarded unique existing research. They were preserved and the 254 finalized papers were added.

## Final production counts
- `case_studies`: **358**
- `case_study_patient_data`: **759**
- `case_study_care_findings`: **442**
- `case_study_specialists`: **341**
- `case_study_source_payloads`: **254**

New audit-owned normalized child records:
- Patient-data rows: **176**
- Care-finding rows: **194**

Finalized corpus provenance:
- Distinct PMIDs in source payloads: **254**
- Original screened corpus payloads: **154**
- New strict-relevance corpus payloads: **100**
- Payloads containing normalized full-text records: **176**
- Metadata/raw-only payloads: **78**

## Verification-status distribution
- `fulltext_verified`: **168**
- `fulltext_reverified`: **8**
- `fulltext_unstructured`: **11**
- `metadata_only`: **67**
- Legacy `unverified` studies retained from the old database: **104**

The 168 + 8 verified normalized records equal the previously validated **176-paper normalized full-text pool**.

## Referential-integrity checks
- Orphan patient-data rows: **0**
- Orphan care-finding rows: **0**
- Orphan study-specialist links: **0**

All 254 imported papers received stable study codes in the new import range and their research source payloads are retained in `case_study_source_payloads`.

## User/application data safety
These tables were not replaced or cleared:
- `user_database_information`: **27** rows before and after
- `patient_intake_information`: **27** rows before and after
- `patient_health_survey`: **8** rows before and after
- `recommendation_runs`: **0**
- `recommendation_evidence`: **0**

Doctors, clinical metrics, medical-condition definitions, specialists, and other non-research application data were left intact.

## Provenance preservation
The new `case_study_source_payloads` table preserves the research material that does not map cleanly to flat relational columns, including:
- PubMed metadata
- screening manifests and rerun state
- raw full-text extraction payloads
- full normalized records
- normalized evidence excerpts
- screening-quality metadata
- completeness values
- full-text source type and character counts
- secondary reverification status

This allows the relational tables to remain model/query friendly without discarding the richer evidence collected during the research audit.

## Modeling boundary
Research cohorts remain aggregate evidence and should not be converted into synthetic individual patients for clustering. The research corpus should guide demographic/clinical feature selection, evidence weighting, and cluster interpretation. The clustering model itself should be fit using individual-level user demographic and health-survey/intake records.
