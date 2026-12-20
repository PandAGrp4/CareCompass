"""Add standardized research-audit fields to the existing CareCompass tables.

This migration is additive and idempotent. Existing study, patient-data, care-finding,
and specialist-link rows are preserved. Typed missing values remain NULL; missing_data
records why a value is unavailable during verification.
"""

import database


ALTERS = [
    """
    ALTER TABLE case_studies
      ADD COLUMN IF NOT EXISTS authors text,
      ADD COLUMN IF NOT EXISTS publication_type varchar(100),
      ADD COLUMN IF NOT EXISTS underlying_dataset text,
      ADD COLUMN IF NOT EXISTS funding_source text,
      ADD COLUMN IF NOT EXISTS conflict_of_interest_statement text,
      ADD COLUMN IF NOT EXISTS source_database varchar(150),
      ADD COLUMN IF NOT EXISTS search_query text,
      ADD COLUMN IF NOT EXISTS search_date date,
      ADD COLUMN IF NOT EXISTS extracted_by varchar(150),
      ADD COLUMN IF NOT EXISTS verified_by varchar(150),
      ADD COLUMN IF NOT EXISTS verification_status varchar(30) NOT NULL DEFAULT 'unverified',
      ADD COLUMN IF NOT EXISTS study_quality varchar(30),
      ADD COLUMN IF NOT EXISTS risk_of_bias varchar(30),
      ADD COLUMN IF NOT EXISTS directness varchar(30),
      ADD COLUMN IF NOT EXISTS schema_version varchar(20) NOT NULL DEFAULT '2.0',
      ADD COLUMN IF NOT EXISTS missing_data jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now()
    """,
    """
    ALTER TABLE case_study_patient_data
      ADD COLUMN IF NOT EXISTS sex_distribution jsonb,
      ADD COLUMN IF NOT EXISTS race_ethnicity_distribution jsonb,
      ADD COLUMN IF NOT EXISTS comorbidities text[],
      ADD COLUMN IF NOT EXISTS inclusion_criteria text,
      ADD COLUMN IF NOT EXISTS exclusion_criteria text,
      ADD COLUMN IF NOT EXISTS missing_data jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS verified_by varchar(150),
      ADD COLUMN IF NOT EXISTS verification_status varchar(30) NOT NULL DEFAULT 'unverified',
      ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now()
    """,
    """
    ALTER TABLE case_study_care_findings
      ADD COLUMN IF NOT EXISTS outcome_name varchar(255),
      ADD COLUMN IF NOT EXISTS effect_measure varchar(100),
      ADD COLUMN IF NOT EXISTS effect_estimate numeric(18,6),
      ADD COLUMN IF NOT EXISTS confidence_interval_lower numeric(18,6),
      ADD COLUMN IF NOT EXISTS confidence_interval_upper numeric(18,6),
      ADD COLUMN IF NOT EXISTS p_value numeric(18,10),
      ADD COLUMN IF NOT EXISTS statistical_result text,
      ADD COLUMN IF NOT EXISTS result_summary text,
      ADD COLUMN IF NOT EXISTS evidence_direction varchar(30) NOT NULL DEFAULT 'unavailable',
      ADD COLUMN IF NOT EXISTS directness varchar(30),
      ADD COLUMN IF NOT EXISTS source_location text,
      ADD COLUMN IF NOT EXISTS missing_data jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS verified_by varchar(150),
      ADD COLUMN IF NOT EXISTS verification_status varchar(30) NOT NULL DEFAULT 'unverified',
      ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now()
    """,
    """
    ALTER TABLE case_study_specialists
      ADD COLUMN IF NOT EXISTS evidence_basis varchar(30) NOT NULL DEFAULT 'supportive',
      ADD COLUMN IF NOT EXISTS category_reason text,
      ADD COLUMN IF NOT EXISTS qualifies_for_target boolean NOT NULL DEFAULT false,
      ADD COLUMN IF NOT EXISTS review_status varchar(30) NOT NULL DEFAULT 'candidate',
      ADD COLUMN IF NOT EXISTS missing_data jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS verified_by varchar(150),
      ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now()
    """,
]

CREATES = [
    """
    CREATE TABLE IF NOT EXISTS research_collection_targets (
        target_id bigserial PRIMARY KEY,
        condition_name varchar(150) NOT NULL,
        specialist_id bigint NOT NULL REFERENCES specialists(specialist_id),
        target_unique_studies integer NOT NULL DEFAULT 50,
        minimum_independent_studies integer NOT NULL DEFAULT 3,
        minimum_distinct_datasets integer NOT NULL DEFAULT 2,
        active boolean NOT NULL DEFAULT true,
        notes text,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (condition_name, specialist_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS case_studies_verification_status_idx
        ON case_studies (verification_status)
    """,
    """
    CREATE INDEX IF NOT EXISTS case_study_specialists_specialist_review_idx
        ON case_study_specialists (specialist_id, review_status, qualifies_for_target)
    """,
    """
    CREATE INDEX IF NOT EXISTS research_collection_targets_condition_idx
        ON research_collection_targets (condition_name)
    """,
]


def migrate():
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            for statement in ALTERS:
                cursor.execute(statement)
            for statement in CREATES:
                cursor.execute(statement)


if __name__ == "__main__" and database.is_configured():
    migrate()
