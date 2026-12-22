"""One-time transactional wipe of pilot patient data and dependent patient-only rows.

Discovers dependent tables using actual PostgreSQL foreign keys. Refuses to
touch research, doctors, specialists, or any table not unmistakably named as
patient- or recommendation-related. Never use CASCADE or TRUNCATE.
"""
from psycopg import sql
import database

ROOT_TABLES = {
    "user_database_information",
    "patient_intake_information",
    "patient_health_survey",
    "patient_results_access",
}


def reset():
    with database.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '8s'")
            cur.execute("SET LOCAL statement_timeout = '90s'")
            cur.execute("""
                SELECT t.table_name FROM information_schema.tables t
                WHERE t.table_schema='public' AND t.table_type='BASE TABLE'
            """)
            existing_tables = {r[0] for r in cur.fetchall()}
            if not ROOT_TABLES.issubset(existing_tables):
                raise RuntimeError("Patient reset aborted: missing required tables")

            cur.execute("""
                SELECT child.relname, parent.relname
                FROM pg_constraint fk
                JOIN pg_class child ON child.oid=fk.conrelid
                JOIN pg_namespace cs ON cs.oid=child.relnamespace
                JOIN pg_class parent ON parent.oid=fk.confrelid
                JOIN pg_namespace ps ON ps.oid=parent.relnamespace
                WHERE fk.contype='f' AND cs.nspname='public' AND ps.nspname='public'
            """)
            relations = cur.fetchall()
            # Find the full transitive closure of child tables that depend on
            # patient data. A future unexpected table name stops the operation.
            patient_tables = set(ROOT_TABLES)
            changed = True
            while changed:
                changed = False
                for child, parent in relations:
                    if parent in patient_tables and child not in patient_tables:
                        if not (child.startswith("patient_") or child.startswith("recommendation_")):
                            raise RuntimeError(
                                f"Patient reset aborted: unexpected referencing table {child}"
                            )
                        patient_tables.add(child)
                        changed = True
            if len(patient_tables) > 15:
                raise RuntimeError("Patient reset aborted: too many patient-linked tables")
            # Delete children first. Reject cycles instead of forcing constraints.
            order, done, visiting = [], set(), set()

            def visit(parent):
                if parent in visiting:
                    raise RuntimeError("Patient reset aborted: cyclic patient foreign keys")
                if parent in done:
                    return
                visiting.add(parent)
                for child, referenced in relations:
                    if referenced == parent and child in patient_tables and child != parent:
                        visit(child)
                visiting.remove(parent)
                done.add(parent)
                order.append(parent)

            for table in sorted(patient_tables):
                visit(table)

            counts = {}
            for table in order:
                cur.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(table)))
                counts[table] = cur.fetchone()[0]
            if any(n > 200 for n in counts.values()):
                raise RuntimeError("Patient reset aborted: unexpected patient volume")
            print(f"PATIENT_RESET_PREFLIGHT tables={order} counts={counts}", flush=True)

            for table in order:
                cur.execute(sql.SQL("DELETE FROM public.{}").format(sql.Identifier(table)))
            for table in order:
                cur.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(table)))
                if cur.fetchone()[0] != 0:
                    raise RuntimeError(f"Patient reset aborted: rows remain in {table}")
            for table, key in (
                ("user_database_information", "patient_id"),
                ("recommendation_runs", "recommendation_run_id"),
                ("patient_specialist_recommendations", "recommendation_id"),
            ):
                if table not in patient_tables:
                    continue
                cur.execute("SELECT pg_get_serial_sequence(%s,%s)", (f"public.{table}", key))
                seq = cur.fetchone()[0]
                if seq:
                    cur.execute(sql.SQL("ALTER SEQUENCE {} RESTART WITH 1").format(
                        sql.Identifier(*seq.replace('"', '').split("."))
                    ))
            cur.execute("SELECT count(*) FROM public.doctors")
            doctors = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM public.case_studies")
            studies = cur.fetchone()[0]
            if doctors < 197 or studies < 400:
                raise RuntimeError("Patient reset aborted: research or doctor data missing")
            print(
                f"PATIENT_RESET_SUCCESS removed={counts} doctors_preserved={doctors} "
                f"research_preserved={studies}", flush=True,
            )


if __name__ == "__main__":
    reset()
