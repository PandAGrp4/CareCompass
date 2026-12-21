import json, os
import psycopg
from research_model import load_active_model, score_demographics

SCENARIOS = [
    {
        "name": "type2_older_adult",
        "data": {
            "medical_condition": "Type 2 diabetes",
            "age_at_intake": 58,
            "age_at_diagnosis": 46,
            "sex_at_birth": "Male",
            "race_ethnicity": ["White"],
        },
    },
    {
        "name": "type1_longer_duration",
        "data": {
            "medical_condition": "Type 1 diabetes",
            "age_at_intake": 40,
            "age_at_diagnosis": 9,
            "sex_at_birth": "Female",
            "race_ethnicity": ["White"],
        },
    },
    {
        "name": "diabetes_unspecified",
        "data": {
            "medical_condition": "Diabetes",
            "age_at_intake": 55,
            "age_at_diagnosis": 45,
            "sex_at_birth": "Male",
            "race_ethnicity": ["Black or African American"],
        },
    },
]

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    model = load_active_model(conn)
    with conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) FROM research_cluster_models
                       WHERE model_name='research_demographic_specialist_model' AND active=TRUE""")
        active_count=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM research_cluster_assignments a
                       JOIN research_cluster_models m USING(model_id)
                       WHERE m.active=TRUE AND m.model_name='research_demographic_specialist_model'""")
        assignment_count=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM research_cluster_assignments a
                       LEFT JOIN case_studies s USING(case_study_id)
                       WHERE s.case_study_id IS NULL""")
        orphan_assignments=cur.fetchone()[0]

    results=[]
    for scenario in SCENARIOS:
        scored=score_demographics(scenario["data"],model)
        results.append({
            "name":scenario["name"],
            "best_cluster_id":scored["best_cluster_id"],
            "cluster_matches":scored["cluster_matches"],
            "top_specialists":scored["specialist_matches"][:5],
        })

    print("RESEARCH_MODEL_VERIFY "+json.dumps({
        "model_version":model["model_version"],
        "selected_k":model["selected_k"],
        "eligible_profiles":model["training_source"]["eligible_study_profiles"],
        "active_model_count":active_count,
        "assignment_count":assignment_count,
        "orphan_assignments":orphan_assignments,
        "synthetic_scenarios":results,
    },default=str),flush=True)
