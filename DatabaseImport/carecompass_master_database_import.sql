-- CareCompass single-CSV Railway import
-- 1) Keep the Railway SSH tunnel open in Terminal 1.
-- 2) Connect with psql in Terminal 2.
-- 3) This script is configured for Sterling's local import folder.
-- 4) Run this script with \i from psql.

-- -----------------------------------------------------------------------------
-- PRE-FLIGHT SCHEMA COMPATIBILITY
-- These statements make the evidence tables compatible with this import and are
-- safe to rerun. PostgreSQL UNIQUE indexes allow multiple NULL values.
-- -----------------------------------------------------------------------------

ALTER TABLE case_study_patient_data
ADD COLUMN IF NOT EXISTS source_record_key TEXT;

ALTER TABLE case_study_care_findings
ADD COLUMN IF NOT EXISTS source_record_key TEXT;

DROP INDEX IF EXISTS ux_patient_data_source_record_key;
CREATE UNIQUE INDEX ux_patient_data_source_record_key
ON case_study_patient_data(source_record_key);

DROP INDEX IF EXISTS ux_care_findings_source_record_key;
CREATE UNIQUE INDEX ux_care_findings_source_record_key
ON case_study_care_findings(source_record_key);

CREATE TABLE IF NOT EXISTS staging_carecompass_master (
    import_row_id TEXT,
    target_table TEXT,
    record_category TEXT,
    import_status TEXT,
    mapped_columns TEXT,
    source_record_key TEXT,
    study_code TEXT,
    study_name TEXT,
    publication_year TEXT,
    study_start_year TEXT,
    study_end_year TEXT,
    country TEXT,
    healthcare_setting TEXT,
    study_design TEXT,
    condition_name TEXT,
    condition_subtype TEXT,
    specialist_focus TEXT,
    total_sample_size TEXT,
    study_focus TEXT,
    study_description TEXT,
    study_conclusion TEXT,
    study_limitations TEXT,
    source_url TEXT,
    doi TEXT,
    pmid TEXT,
    study_notes TEXT,
    patient_group TEXT,
    factor_type TEXT,
    factor_name TEXT,
    sex TEXT,
    gender TEXT,
    race TEXT,
    ethnicity TEXT,
    age_min TEXT,
    age_max TEXT,
    mean_age TEXT,
    median_age TEXT,
    diabetes_type TEXT,
    years_since_diagnosis TEXT,
    duration_min TEXT,
    duration_max TEXT,
    comorbidity TEXT,
    disease_stage TEXT,
    patients_in_group TEXT,
    percentage_of_study TEXT,
    count_basis TEXT,
    outcome_name TEXT,
    outcome_value TEXT,
    outcome_unit TEXT,
    statistical_result TEXT,
    result_summary TEXT,
    factor_role TEXT,
    specialist_name TEXT,
    specialist_description TEXT,
    metric_code TEXT,
    metric_name TEXT,
    standard_unit TEXT,
    plain_english_description TEXT,
    care_type TEXT,
    reason_for_care TEXT,
    reason_for_referral TEXT,
    treatment_or_intervention TEXT,
    test_or_monitoring TEXT,
    care_frequency TEXT,
    number_receiving_care TEXT,
    percent_receiving_care TEXT,
    clinical_outcome TEXT,
    care_implication TEXT,
    evidence_role TEXT,
    notes TEXT,
    source_workbook TEXT,
    source_sheet TEXT,
    source_row_number TEXT,
    raw_measure TEXT,
    raw_value_text TEXT,
    raw_unit TEXT,
    raw_details TEXT
);

TRUNCATE staging_carecompass_master;

\copy staging_carecompass_master FROM 'C:/Users/Sterling/Documents/CareCompass/DatabaseImport/carecompass_master_database_import.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

-- Verify what loaded.
SELECT target_table, import_status, COUNT(*)
FROM staging_carecompass_master
GROUP BY target_table, import_status
ORDER BY target_table, import_status;

-- Lookup tables.
INSERT INTO specialists (specialist_name, description)
SELECT DISTINCT NULLIF(specialist_name,''), NULLIF(specialist_description,'')
FROM staging_carecompass_master
WHERE target_table='specialists' AND NULLIF(specialist_name,'') IS NOT NULL
ON CONFLICT (specialist_name) DO NOTHING;

INSERT INTO clinical_metrics (metric_code, metric_name, standard_unit, plain_english_description)
SELECT DISTINCT NULLIF(metric_code,''), NULLIF(metric_name,''), NULLIF(standard_unit,''), NULLIF(plain_english_description,'')
FROM staging_carecompass_master
WHERE target_table='clinical_metrics' AND NULLIF(metric_code,'') IS NOT NULL
ON CONFLICT (metric_code) DO NOTHING;

-- Master studies.
INSERT INTO case_studies (
    study_code, study_name, publication_year, study_start_year, study_end_year,
    country, healthcare_setting, study_design, condition_name, condition_subtype,
    specialist_focus, total_sample_size, study_focus, study_description,
    study_conclusion, study_limitations, source_url, doi, pmid, notes
)
SELECT DISTINCT
    NULLIF(study_code,''), NULLIF(study_name,''), NULLIF(publication_year,'')::INTEGER,
    NULLIF(study_start_year,'')::INTEGER, NULLIF(study_end_year,'')::INTEGER,
    NULLIF(country,''), NULLIF(healthcare_setting,''), NULLIF(study_design,''),
    NULLIF(condition_name,''), NULLIF(condition_subtype,''), NULLIF(specialist_focus,''),
    NULLIF(total_sample_size,'')::INTEGER, NULLIF(study_focus,''), NULLIF(study_description,''),
    NULLIF(study_conclusion,''), NULLIF(study_limitations,''), NULLIF(source_url,''),
    NULLIF(doi,''), NULLIF(pmid,''), NULLIF(study_notes,'')
FROM staging_carecompass_master
WHERE target_table='case_studies' AND NULLIF(study_code,'') IS NOT NULL
ON CONFLICT (study_code) DO NOTHING;

-- Patient / demographic / clinical evidence.
INSERT INTO case_study_patient_data (
    source_record_key, case_study_id, patient_group, factor_type, factor_name,
    sex, gender, race, ethnicity, age_min, age_max, mean_age, median_age,
    diabetes_type, years_since_diagnosis, duration_min, duration_max,
    comorbidity, disease_stage, patients_in_group, percentage_of_study,
    count_basis, outcome_name, outcome_value, outcome_unit,
    statistical_result, result_summary, factor_role, notes
)
SELECT
    NULLIF(s.source_record_key,''), cs.case_study_id,
    NULLIF(s.patient_group,''), NULLIF(s.factor_type,''), NULLIF(s.factor_name,''),
    NULLIF(s.sex,''), NULLIF(s.gender,''), NULLIF(s.race,''), NULLIF(s.ethnicity,''),
    NULLIF(s.age_min,'')::NUMERIC, NULLIF(s.age_max,'')::NUMERIC,
    NULLIF(s.mean_age,'')::NUMERIC, NULLIF(s.median_age,'')::NUMERIC,
    NULLIF(s.diabetes_type,''), NULLIF(s.years_since_diagnosis,'')::NUMERIC,
    NULLIF(s.duration_min,'')::NUMERIC, NULLIF(s.duration_max,'')::NUMERIC,
    NULLIF(s.comorbidity,''), NULLIF(s.disease_stage,''),
    NULLIF(s.patients_in_group,'')::INTEGER, NULLIF(s.percentage_of_study,'')::NUMERIC,
    NULLIF(s.count_basis,''), NULLIF(s.outcome_name,''), NULLIF(s.outcome_value,'')::NUMERIC,
    NULLIF(s.outcome_unit,''), NULLIF(s.statistical_result,''), NULLIF(s.result_summary,''),
    NULLIF(s.factor_role,''),
    NULLIF(CONCAT_WS(' | ',
        NULLIF(s.notes,''),
        CASE WHEN NULLIF(s.raw_value_text,'') IS NOT NULL AND NULLIF(s.outcome_value,'') IS NULL
             THEN 'Raw value: ' || s.raw_value_text ELSE NULL END,
        CASE WHEN NULLIF(s.raw_details,'') IS NOT NULL THEN 'Raw details: ' || s.raw_details ELSE NULL END
    ),'')
FROM staging_carecompass_master s
JOIN case_studies cs ON cs.study_code=s.study_code
WHERE s.target_table='case_study_patient_data'
ON CONFLICT (source_record_key) DO NOTHING;

-- Care / referral / utilization evidence.
INSERT INTO case_study_care_findings (
    source_record_key, case_study_id, specialist_id, metric_id, patient_group,
    care_type, reason_for_care, reason_for_referral, treatment_or_intervention,
    test_or_monitoring, care_frequency, number_receiving_care,
    percent_receiving_care, clinical_outcome, outcome_value, outcome_unit,
    patient_group_conclusion, care_implication, evidence_role, notes
)
SELECT
    NULLIF(s.source_record_key,''), cs.case_study_id, sp.specialist_id, cm.metric_id,
    NULLIF(s.patient_group,''), NULLIF(s.care_type,''), NULLIF(s.reason_for_care,''),
    NULLIF(s.reason_for_referral,''), NULLIF(s.treatment_or_intervention,''),
    NULLIF(s.test_or_monitoring,''), NULLIF(s.care_frequency,''),
    NULLIF(s.number_receiving_care,'')::INTEGER, NULLIF(s.percent_receiving_care,'')::NUMERIC,
    NULLIF(s.clinical_outcome,''), NULLIF(s.outcome_value,'')::NUMERIC, NULLIF(s.outcome_unit,''),
    NULLIF(s.result_summary,''), NULLIF(s.care_implication,''), NULLIF(s.evidence_role,''),
    NULLIF(CONCAT_WS(' | ',
        NULLIF(s.notes,''),
        CASE WHEN NULLIF(s.raw_value_text,'') IS NOT NULL AND NULLIF(s.outcome_value,'') IS NULL
             THEN 'Raw value: ' || s.raw_value_text ELSE NULL END,
        CASE WHEN NULLIF(s.raw_details,'') IS NOT NULL THEN 'Raw details: ' || s.raw_details ELSE NULL END
    ),'')
FROM staging_carecompass_master s
JOIN case_studies cs ON cs.study_code=s.study_code
LEFT JOIN specialists sp ON sp.specialist_name=s.specialist_name
LEFT JOIN clinical_metrics cm ON cm.metric_code=s.metric_code
WHERE s.target_table='case_study_care_findings'
ON CONFLICT (source_record_key) DO NOTHING;

-- Reference-only synthesis/gap rows are intentionally retained only in staging.
-- They are not inserted into a real table because the current schema has no
-- evidence-synthesis / recommendation-rule table.

SELECT 'case_studies' AS table_name, COUNT(*) FROM case_studies
UNION ALL SELECT 'case_study_patient_data', COUNT(*) FROM case_study_patient_data
UNION ALL SELECT 'case_study_care_findings', COUNT(*) FROM case_study_care_findings
UNION ALL SELECT 'specialists', COUNT(*) FROM specialists
UNION ALL SELECT 'clinical_metrics', COUNT(*) FROM clinical_metrics;
