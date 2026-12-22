"""Add recovery-code storage without altering patient or research records."""
import database


def migrate():
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS patient_results_access (
                    patient_id bigint PRIMARY KEY
                        REFERENCES user_database_information(patient_id) ON DELETE CASCADE,
                    code_digest char(64) NOT NULL,
                    expires_at timestamptz NOT NULL,
                    attempts integer NOT NULL DEFAULT 0,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
            """)


if __name__ == "__main__" and database.is_configured():
    migrate()
