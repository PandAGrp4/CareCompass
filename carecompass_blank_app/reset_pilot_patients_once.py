"""One-time destructive reset of seven explicitly scoped *pilot patient* tables.

DO NOT leave this command in the regular Docker startup. Runs in a single
transaction with strict table/foreign-key guards. Research and doctors remain.
"""
import psycopg
from psycopg import sql
import database

PATIENT_TABLES = (
    "patient_specialist_recommendations",
    "patient_results_access",
    "patient_doctors",
    "recommendation_runs",
    "patient_health_survey",
    "patient_intake_information",
    "user_database_information",
)


def reset():
    with database.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '7s'")
            cur.execute("SET LOCAL statement_timeout = '60s'")
            cur.execute("""
                SELECT t.table_name FROM information_schema.tables t
                WHERE t.table_schema='public' AND t.table_name=ANY(%s)
            """, (list(PATIENT_TABLES),))
            present = {row[0] for row in cur.fetchall()}
            if present != set(PATIENT_TABLES):
                raise RuntimeError("Patient reset aborted: expected exactly seven existing tables")

            cur.execute("""
                SELECT conrelid::regclass::text, conname
                FROM pg_constraint
                WHERE contype='f'
                  AND confrelid = ANY(ARRAY[
                    'public.user_database_information'::regclass,
                    'public.patient_intake_information'::regclass,
                    'public.patient_health_survey'::regclass,
                    'public.patient_results_access'::regclass,
                    'public.patient_doctors'::regclass,
                    'public.recommendation_runs'::regclass,
                    'public.patient_specialist_recommendations'::regclass
                  ])
                  AND conrelid <> ALL(ARRAY[
                    'public.user_database_information'::regclass,
                    'public.patient_intake_information'::regclass,
                    'public.patient_health_survey'::regclass,
                    'public.patient_results_access'::regclass,
                    'public.patient_doctors'::regclass,
                    'public.recommendation_runs'::regclass,
                    'public.patient_specialist_recommendations'::regclass
                  ])
            """)
            external = cur.fetchall()
            if external:
                raise RuntimeError(
                    "Patient reset aborted: unapproved FK referencing patient data: "
                    + str(external)
                )
            counts = {}
            for table in PATIENT_TABLES:
                cur.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(sql.Identifier(table)))
                counts[table] = cur.fetchone()[0]
            if any(n > 200 for n in counts.values()):
                raise RuntimeError("Patient reset aborted: unexpected patient population")

            for table in PATIENT_TABLES:
                cur.execute(sql.SQL("DELETE FROM public.{}").format(sql.Identifier(table)))
            for table in PATIENT_TABLES:
                cur.execute(sql.SQL("SELECT COUNT(*) FROM public.{}").format(sql.Identifier(table)))
                if cur.fetchone()[0]:
                    raise RuntimeError(f"Patient reset aborted: rows remain in {table}")

            cur.execute("SELECT pg_get_serial_sequence('public.user_database_information','patient_id')")
            seq = cur.fetchone()[0]
            if seq:
                parts = seq.replace('"', '').split(".")
                cur.execute(sql.SQL("ALTER SEQUENCE {} RESTART WITH 1").format(sql.Identifier(*parts)))
            cur.execute("SELECT COUNT(*) FROM public.doctors")
            doctors = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM public.case_studies")
            research = cur.fetchone()[0]
            if doctors < 197 or research < 400:
                raise RuntimeError("Patient reset aborted: protected doctors or research missing")
            print(f"PATIENT_RESET_SUCCESS removed={counts} doctors_preserved={doctors} research_preserved={research}", flush=True)


if __name__ == "__main__":
    reset()
