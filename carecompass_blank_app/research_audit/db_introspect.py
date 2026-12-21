import json, os
import psycopg

url = os.environ["DATABASE_URL"]
with psycopg.connect(url) as conn:
    with conn.cursor() as cur:
        cur.execute("""
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_schema NOT IN ('pg_catalog','information_schema')
          AND table_type='BASE TABLE'
        ORDER BY table_schema, table_name
        """)
        tables = cur.fetchall()
        out = []
        for schema, table in tables:
            cur.execute("""
            SELECT column_name, data_type, is_nullable, column_default, udt_name
            FROM information_schema.columns
            WHERE table_schema=%s AND table_name=%s
            ORDER BY ordinal_position
            """, (schema, table))
            cols = [
                {"name":r[0],"type":r[1],"nullable":r[2],"default":r[3],"udt":r[4]}
                for r in cur.fetchall()
            ]
            cur.execute("""
            SELECT tc.constraint_name, tc.constraint_type,
                   kcu.column_name,
                   ccu.table_schema AS foreign_table_schema,
                   ccu.table_name AS foreign_table_name,
                   ccu.column_name AS foreign_column_name
            FROM information_schema.table_constraints tc
            LEFT JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name=kcu.constraint_name AND tc.table_schema=kcu.table_schema
            LEFT JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name=tc.constraint_name AND ccu.table_schema=tc.table_schema
            WHERE tc.table_schema=%s AND tc.table_name=%s
            ORDER BY tc.constraint_type, tc.constraint_name, kcu.ordinal_position
            """, (schema, table))
            cons = [
                {"name":r[0],"type":r[1],"column":r[2],
                 "foreign_schema":r[3],"foreign_table":r[4],"foreign_column":r[5]}
                for r in cur.fetchall()
            ]
            cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
            count = cur.fetchone()[0]
            out.append({"schema":schema,"table":table,"count":count,"columns":cols,"constraints":cons})
        print("SCHEMA_JSON "+json.dumps(out, default=str), flush=True)
