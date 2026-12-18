"""One-time, backwards-compatible intake migration, run before Gunicorn starts."""

import database


def migrate():
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            cursor.execute("""
                SELECT attname, attnotnull FROM pg_attribute
                WHERE attrelid = 'patient_intake_information'::regclass
                  AND attnum > 0 AND NOT attisdropped
            """)
            existing = dict(cursor.fetchall())
            if not {"age_at_diagnosis", "currently_pregnant", "age_at_intake", "intake_bmi"} <= existing.keys():
                cursor.execute("""
                    ALTER TABLE patient_intake_information
                    ADD COLUMN IF NOT EXISTS age_at_diagnosis smallint,
                    ADD COLUMN IF NOT EXISTS currently_pregnant boolean,
                    ADD COLUMN IF NOT EXISTS age_at_intake smallint,
                    ADD COLUMN IF NOT EXISTS intake_bmi numeric
                """)
            if existing.get("date_of_diagnosis"):
                cursor.execute("""
                    ALTER TABLE patient_intake_information
                    ALTER COLUMN date_of_diagnosis DROP NOT NULL
                """)


if __name__ == "__main__" and database.is_configured():
    migrate()
