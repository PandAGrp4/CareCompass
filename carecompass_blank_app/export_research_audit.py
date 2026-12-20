"""Read-only JSONL export of research records for verification.

Each line is one study with its current database values and related patient-data,
care-finding, and specialist-link rows. Intended for controlled audit use.
"""

import json

import database
from psycopg.rows import dict_row


def rows(cursor, sql, params=()):
    cursor.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def main():
    with database.get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT * FROM case_studies ORDER BY case_study_id")
            studies = [dict(row) for row in cursor.fetchall()]
            for study in studies:
                study_id = study["case_study_id"]
                payload = {
                    "study": study,
                    "patient_data": rows(
                        cursor,
                        "SELECT * FROM case_study_patient_data WHERE case_study_id = %s ORDER BY patient_data_id",
                        (study_id,),
                    ),
                    "care_findings": rows(
                        cursor,
                        "SELECT * FROM case_study_care_findings WHERE case_study_id = %s ORDER BY care_finding_id",
                        (study_id,),
                    ),
                    "specialist_links": rows(
                        cursor,
                        """
                        SELECT css.*, s.specialist_name
                        FROM case_study_specialists css
                        JOIN specialists s ON s.specialist_id = css.specialist_id
                        WHERE css.case_study_id = %s
                        ORDER BY css.case_study_specialist_id
                        """,
                        (study_id,),
                    ),
                }
                print("RESEARCH_AUDIT_JSON " + json.dumps(payload, default=str, separators=(",", ":")))


if __name__ == "__main__":
    main()
