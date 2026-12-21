import json, os
import psycopg
from psycopg.rows import dict_row

NUMERIC = ["age_min","age_max","mean_age","median_age","years_since_diagnosis","duration_min","duration_max","patients_in_group","percentage_of_study"]
CATEGORICAL = ["sex","gender","race","ethnicity","diabetes_type","disease_stage","comorbidity","factor_type","factor_name","patient_group"]
JSON_FIELDS = ["sex_distribution","race_ethnicity_distribution","comorbidities"]

with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM case_study_patient_data")
        total=cur.fetchone()["n"]
        report={"total_patient_rows":total,"numeric":{},"categorical":{},"json_fields":{}}
        for col in NUMERIC:
            cur.execute(f"""SELECT COUNT(*) FILTER (WHERE {col} IS NOT NULL) AS filled,
                                  MIN({col}) AS min, MAX({col}) AS max,
                                  AVG({col}) AS avg
                           FROM case_study_patient_data""")
            r=cur.fetchone()
            report["numeric"][col]=dict(r)
        for col in CATEGORICAL:
            cur.execute(f"""SELECT COUNT(*) FILTER (WHERE NULLIF(BTRIM({col}::text),'') IS NOT NULL) AS filled,
                                  COUNT(DISTINCT NULLIF(BTRIM({col}::text),'')) AS distinct
                           FROM case_study_patient_data""")
            r=cur.fetchone()
            cur.execute(f"""SELECT {col}::text AS value, COUNT(*) AS n
                           FROM case_study_patient_data
                           WHERE NULLIF(BTRIM({col}::text),'') IS NOT NULL
                           GROUP BY {col}::text ORDER BY COUNT(*) DESC, value LIMIT 20""")
            report["categorical"][col]={**dict(r),"top_values":[dict(x) for x in cur.fetchall()]}
        for col in JSON_FIELDS:
            cur.execute(f"""SELECT COUNT(*) FILTER (WHERE {col} IS NOT NULL) AS filled
                           FROM case_study_patient_data""")
            report["json_fields"][col]=dict(cur.fetchone())

        cur.execute("""SELECT COUNT(DISTINCT p.case_study_id) AS studies_with_patient_data,
                              COUNT(DISTINCT s.case_study_id) FILTER (WHERE s.pmid IS NOT NULL) AS pmid_studies_with_patient_data
                       FROM case_study_patient_data p JOIN case_studies s USING(case_study_id)""")
        report["coverage"]=dict(cur.fetchone())

        cur.execute("""SELECT sp.specialist_id, sp.specialist_name,
                              COUNT(DISTINCT css.case_study_id) AS studies,
                              COUNT(DISTINCT p.patient_data_id) AS patient_rows
                       FROM case_study_specialists css
                       JOIN specialists sp USING(specialist_id)
                       LEFT JOIN case_study_patient_data p USING(case_study_id)
                       GROUP BY sp.specialist_id,sp.specialist_name
                       ORDER BY studies DESC,sp.specialist_name""")
        report["specialists"]=[dict(x) for x in cur.fetchall()]

        cur.execute("""SELECT
                         COUNT(*) FILTER (WHERE COALESCE(mean_age,median_age,(age_min+age_max)/2.0,age_min,age_max) IS NOT NULL) AS age_usable,
                         COUNT(*) FILTER (WHERE COALESCE(years_since_diagnosis,(duration_min+duration_max)/2.0,duration_min,duration_max) IS NOT NULL) AS duration_usable,
                         COUNT(*) FILTER (WHERE NULLIF(BTRIM(diabetes_type),'') IS NOT NULL) AS diabetes_type_usable,
                         COUNT(*) FILTER (WHERE NULLIF(BTRIM(sex),'') IS NOT NULL OR sex_distribution IS NOT NULL) AS sex_usable,
                         COUNT(*) FILTER (WHERE NULLIF(BTRIM(race),'') IS NOT NULL OR NULLIF(BTRIM(ethnicity),'') IS NOT NULL OR race_ethnicity_distribution IS NOT NULL) AS race_ethnicity_usable,
                         COUNT(*) FILTER (WHERE NULLIF(BTRIM(disease_stage),'') IS NOT NULL) AS disease_stage_usable,
                         COUNT(*) FILTER (WHERE NULLIF(BTRIM(comorbidity),'') IS NOT NULL OR comorbidities IS NOT NULL) AS comorbidity_usable
                       FROM case_study_patient_data""")
        report["model_overlap"]=dict(cur.fetchone())

        cur.execute("""SELECT COUNT(*) AS usable_rows FROM case_study_patient_data
                       WHERE COALESCE(mean_age,median_age,(age_min+age_max)/2.0,age_min,age_max) IS NOT NULL
                          OR COALESCE(years_since_diagnosis,(duration_min+duration_max)/2.0,duration_min,duration_max) IS NOT NULL
                          OR NULLIF(BTRIM(diabetes_type),'') IS NOT NULL
                          OR NULLIF(BTRIM(sex),'') IS NOT NULL OR sex_distribution IS NOT NULL
                          OR NULLIF(BTRIM(race),'') IS NOT NULL OR NULLIF(BTRIM(ethnicity),'') IS NOT NULL OR race_ethnicity_distribution IS NOT NULL
                          OR NULLIF(BTRIM(disease_stage),'') IS NOT NULL
                          OR NULLIF(BTRIM(comorbidity),'') IS NOT NULL OR comorbidities IS NOT NULL""")
        report["usable_rows"]=cur.fetchone()["usable_rows"]

        # The finalized normalized corpus has one AUDIT patient-data row per normalized paper.
        cur.execute("""SELECT
            COUNT(*) AS rows,
            COUNT(*) FILTER (WHERE COALESCE(mean_age,median_age,(age_min+age_max)/2.0,age_min,age_max) IS NOT NULL) AS age_usable,
            COUNT(*) FILTER (WHERE COALESCE(years_since_diagnosis,(duration_min+duration_max)/2.0,duration_min,duration_max) IS NOT NULL) AS duration_usable,
            COUNT(*) FILTER (WHERE NULLIF(BTRIM(diabetes_type),'') IS NOT NULL) AS diabetes_type_usable,
            COUNT(*) FILTER (WHERE NULLIF(BTRIM(sex),'') IS NOT NULL OR NULLIF(BTRIM(gender),'') IS NOT NULL OR sex_distribution IS NOT NULL) AS sex_usable,
            COUNT(*) FILTER (WHERE NULLIF(BTRIM(race),'') IS NOT NULL OR NULLIF(BTRIM(ethnicity),'') IS NOT NULL OR race_ethnicity_distribution IS NOT NULL) AS race_ethnicity_usable,
            COUNT(*) FILTER (WHERE NULLIF(BTRIM(disease_stage),'') IS NOT NULL) AS disease_stage_usable,
            COUNT(*) FILTER (WHERE NULLIF(BTRIM(comorbidity),'') IS NOT NULL OR comorbidities IS NOT NULL) AS comorbidity_usable
            FROM case_study_patient_data
            WHERE source_record_key LIKE 'AUDIT:%:PAT:%'""")
        report["normalized_corpus_overlap"]=dict(cur.fetchone())

        cur.execute("""SELECT p.case_study_id,s.pmid,s.study_name,s.condition_subtype,
                              p.patient_group,p.factor_type,p.factor_name,
                              p.age_min,p.age_max,p.mean_age,p.median_age,
                              p.sex,p.gender,p.sex_distribution,
                              p.race,p.ethnicity,p.race_ethnicity_distribution,
                              p.diabetes_type,p.years_since_diagnosis,p.duration_min,p.duration_max,
                              p.disease_stage,p.comorbidity,p.comorbidities
                       FROM case_study_patient_data p
                       JOIN case_studies s USING(case_study_id)
                       WHERE p.source_record_key LIKE 'AUDIT:%:PAT:%'
                       ORDER BY p.case_study_id LIMIT 30""")
        report["normalized_samples"]=[dict(x) for x in cur.fetchall()]

        cur.execute("""SELECT sp.specialist_name,COUNT(DISTINCT css.case_study_id) AS studies
                       FROM case_study_specialists css
                       JOIN specialists sp USING(specialist_id)
                       JOIN case_study_source_payloads pl USING(case_study_id)
                       WHERE pl.normalized_record IS NOT NULL
                       GROUP BY sp.specialist_name ORDER BY studies DESC,sp.specialist_name""")
        report["normalized_specialists"]=[dict(x) for x in cur.fetchall()]

        print("RESEARCH_CLUSTER_AUDIT "+json.dumps(report,default=str),flush=True)
