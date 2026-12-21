"""Synthetic verification for the active research model.

No CareCompass user rows are read. Includes a regression test proving that
age/date of diagnosis cannot change model output.
"""
import copy
import json
import os

import psycopg

from research_model import load_active_model, score_demographics

SCENARIOS = [
    {
        "name": "type2_metabolic_cardiovascular_context",
        "data": {
            "medical_condition": "Type 2 diabetes",
            "age_at_intake": 58,
            "bmi": 31.5,
            "sex_at_birth": "Male",
            "race_ethnicity": ["White"],
            "comorbidities": "Hypertension and dyslipidemia",
            "disease_stage": "Intermediate",
        },
    },
    {
        "name": "type1_younger_adult",
        "data": {
            "medical_condition": "Type 1 diabetes",
            "age_at_intake": 40,
            "bmi": 24.0,
            "sex_at_birth": "Female",
            "race_ethnicity": ["White"],
            "comorbidities": "None",
            "disease_stage": "Early",
        },
    },
    {
        "name": "type2_microvascular_context",
        "data": {
            "medical_condition": "Type 2 diabetes",
            "age_at_intake": 62,
            "bmi": 28.5,
            "sex_at_birth": "Female",
            "race_ethnicity": ["Black or African American"],
            "comorbidities": "Hypertension, chronic kidney disease, retinopathy",
            "disease_stage": "Advanced",
        },
    },
]

def compact(scored):
    return {
        "best_cluster_id": scored["best_cluster_id"],
        "cluster_matches": scored["cluster_matches"],
        "top_specialists": scored["specialist_matches"][:5],
    }

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    model = load_active_model(conn)

    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*)
            FROM research_cluster_models
            WHERE model_name='research_demographic_specialist_model'
              AND active=TRUE
        """)
        active_count = cur.fetchone()[0]

        cur.execute("""
            SELECT COUNT(*)
            FROM research_cluster_assignments a
            JOIN research_cluster_models m USING(model_id)
            WHERE m.active=TRUE
              AND m.model_name='research_demographic_specialist_model'
        """)
        assignment_count = cur.fetchone()[0]

        cur.execute("""
            SELECT COUNT(*)
            FROM research_cluster_assignments a
            LEFT JOIN case_studies s USING(case_study_id)
            WHERE s.case_study_id IS NULL
        """)
        orphan_assignments = cur.fetchone()[0]

        cur.execute("""
            SELECT COUNT(*)
            FROM case_study_demographic_profiles d
            LEFT JOIN case_studies s USING(case_study_id)
            WHERE s.case_study_id IS NULL
        """)
        orphan_demographic_profiles = cur.fetchone()[0]

    results = []
    for scenario in SCENARIOS:
        scored = score_demographics(scenario["data"], model)
        results.append({"name": scenario["name"], **compact(scored)})

    # Regression test: diagnosis timing fields must be ignored.
    base = copy.deepcopy(SCENARIOS[0]["data"])
    early_diagnosis = {**base, "age_at_diagnosis": 20, "date_of_diagnosis": "1988-01-01"}
    late_diagnosis = {**base, "age_at_diagnosis": 57, "date_of_diagnosis": "2025-01-01"}
    no_diagnosis = copy.deepcopy(base)

    a = score_demographics(early_diagnosis, model)
    b = score_demographics(late_diagnosis, model)
    c = score_demographics(no_diagnosis, model)
    diagnosis_timing_ignored = (
        a["input_profile"] == b["input_profile"] == c["input_profile"]
        and a["cluster_matches"] == b["cluster_matches"] == c["cluster_matches"]
        and a["specialist_matches"] == b["specialist_matches"] == c["specialist_matches"]
    )
    if not diagnosis_timing_ignored:
        raise RuntimeError("Diagnosis timing changed research-model output.")

    print("RESEARCH_MODEL_VERIFY " + json.dumps({
        "model_version": model["model_version"],
        "schema_version": model.get("schema_version"),
        "selected_k": model["selected_k"],
        "eligible_profiles": model["training_source"]["eligible_study_profiles"],
        "feature_coverage": model["features"]["coverage"],
        "active_model_count": active_count,
        "assignment_count": assignment_count,
        "orphan_assignments": orphan_assignments,
        "orphan_demographic_profiles": orphan_demographic_profiles,
        "diagnosis_timing_ignored": diagnosis_timing_ignored,
        "synthetic_scenarios": results,
    }, default=str), flush=True)
