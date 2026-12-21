import json, os, psycopg
with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
  with conn.cursor() as cur:
    cur.execute("""SELECT table_name FROM information_schema.tables
                   WHERE table_schema='public' AND table_type='BASE TABLE'
                   ORDER BY table_name""")
    tables=[r[0] for r in cur.fetchall()]
    counts={}
    for t in tables:
      cur.execute('SELECT COUNT(*) FROM "'+t+'"')
      counts[t]=cur.fetchone()[0]
    print("TABLE_COUNTS "+json.dumps(counts), flush=True)

    cur.execute("SELECT specialist_id,specialist_name FROM specialists ORDER BY specialist_id")
    print("SPECIALISTS "+json.dumps([{"id":r[0],"name":r[1]} for r in cur.fetchall()]), flush=True)

    cur.execute("SELECT condition_id,condition_name FROM medical_conditions ORDER BY condition_id")
    print("CONDITIONS "+json.dumps([{"id":r[0],"name":r[1]} for r in cur.fetchall()]), flush=True)

    cur.execute("""
      SELECT tc.table_name,kcu.column_name,ccu.table_name,ccu.column_name,tc.constraint_name
      FROM information_schema.table_constraints tc
      JOIN information_schema.key_column_usage kcu
        ON tc.constraint_name=kcu.constraint_name AND tc.table_schema=kcu.table_schema
      JOIN information_schema.constraint_column_usage ccu
        ON ccu.constraint_name=tc.constraint_name AND ccu.table_schema=tc.table_schema
      WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='public'
        AND ccu.table_name='case_studies'
      ORDER BY tc.table_name,tc.constraint_name
    """)
    print("CASE_STUDY_DEPENDENTS "+json.dumps([
      {"table":r[0],"column":r[1],"ref_table":r[2],"ref_column":r[3],"constraint":r[4]}
      for r in cur.fetchall()
    ]), flush=True)

    for t in ["case_studies","case_study_patient_data","case_study_care_findings"]:
      cur.execute("""SELECT column_name,data_type,is_nullable,column_default,udt_name
                     FROM information_schema.columns
                     WHERE table_schema='public' AND table_name=%s
                     ORDER BY ordinal_position""",(t,))
      print("COLUMNS_"+t.upper()+" "+json.dumps([
        {"name":r[0],"type":r[1],"nullable":r[2],"default":r[3],"udt":r[4]} for r in cur.fetchall()
      ], default=str), flush=True)

    cur.execute("""SELECT case_study_id,study_code,study_name,pmid,doi,verification_status
                   FROM case_studies ORDER BY case_study_id LIMIT 10""")
    print("CASE_STUDY_SAMPLE "+json.dumps([
      {"id":r[0],"code":r[1],"name":r[2],"pmid":r[3],"doi":r[4],"status":r[5]} for r in cur.fetchall()
    ]), flush=True)
