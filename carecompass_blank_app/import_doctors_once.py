"""One-time controlled import of the user's Manhattan specialist directory.

Run only on an explicitly selected deployment. Aborts before writing if the
doctor table or specialty mapping doesn't match, or if doctor IDs conflict.
"""

import csv
import os
from pathlib import Path
from decimal import Decimal

import psycopg
from psycopg import sql

CSV = Path(__file__).with_name("imports") / "manhattan_diabetes_specialists_geocoded.csv"
EXPECTED_FIELDS = [
    "doctor_id", "doctor_last_name", "doctor_first_name", "doctor_title",
    "specialist_id", "condition_specialization", "office_business_name",
    "office_street_address", "office_city", "office_state",
    "office_zip_code", "website_link", "latitude", "longitude",
]
# These are partial keywords, checked against the actual specialist reference rows.
EXPECTED_SPECIALTIES = {
    1: ("primary", "family", "internal"),
    2: ("nephro", "kidney", "renal"),
    3: ("endo", "diabet"),
    4: ("optom", "ophthal", "eye"),
    5: ("pod", "foot"),
    6: ("audio", "hearing"),
    7: ("dent",),
    8: ("dermat", "skin"),
    12: ("neuro",),
    19: ("diet", "nutrition"),
    17: ("trainer", "exercise", "fitness"),
}
SOURCE_TO_DATABASE_SPECIALIST_ID = {13: 19, 14: 17}


def target_specialist_id(source_id):
    return SOURCE_TO_DATABASE_SPECIALIST_ID.get(int(source_id), int(source_id))


INSERT_FIELDS = EXPECTED_FIELDS[:-2] + ["office_latitude", "office_longitude"]


def main():
    with CSV.open(newline="", encoding="utf-8-sig") as fp:
        reader = csv.DictReader(fp)
        if reader.fieldnames != EXPECTED_FIELDS:
            raise ValueError("Unexpected doctor CSV columns")
        data = list(reader)
    if len(data) != 197:
        raise ValueError(f"Expected 197 doctor records, got {len(data)}")

    ids = [int(row["doctor_id"]) for row in data]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate doctor IDs")
    for row in data:
        if any(not row[column].strip() for column in EXPECTED_FIELDS):
            raise ValueError(f"Incomplete record: {row['doctor_id']}")
        lat, lon = Decimal(row["latitude"]), Decimal(row["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Out-of-range coordinate: {row['doctor_id']}")

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '10s'")
            cur.execute("SET LOCAL statement_timeout = '60s'")
            cur.execute("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema='public' AND table_name='doctors'
            """)
            actual_cols = {name for (name,) in cur.fetchall()}
            if not set(INSERT_FIELDS).issubset(actual_cols):
                raise RuntimeError("Doctor table columns don't match CSV mapping")

            cur.execute(
                "SELECT specialist_id, specialist_name FROM public.specialists "
                "WHERE specialist_id = ANY(%s)", (list(EXPECTED_SPECIALTIES),)
            )
            named = dict(cur.fetchall())
            cur.execute("SELECT specialist_id, specialist_name FROM public.specialists ORDER BY specialist_id")
            print("SPECIALIST_CATALOG " + repr(cur.fetchall()), flush=True)
            for sid, keywords in EXPECTED_SPECIALTIES.items():
                if sid not in named or not any(k in named[sid].lower() for k in keywords):
                    raise RuntimeError(
                        f"Specialist ID {sid} is missing or has unexpected name: {named.get(sid)}"
                    )
            cur.execute(
                "SELECT doctor_id, doctor_first_name, doctor_last_name, specialist_id "
                "FROM public.doctors WHERE doctor_id = ANY(%s)", (ids,)
            )
            existing = {row[0]: row[1:] for row in cur.fetchall()}
            for row in data:
                pk = int(row["doctor_id"])
                old = existing.get(pk)
                expected = (row["doctor_first_name"], row["doctor_last_name"],
                            target_specialist_id(row["specialist_id"]))
                if old is not None and old != expected:
                    raise RuntimeError(
                        f"Doctor ID {pk} already belongs to another doctor or specialty"
                    )

            stmt = sql.SQL(
                "INSERT INTO public.doctors ({}) VALUES ({}) "
                "ON CONFLICT (doctor_id) DO UPDATE SET "
                "condition_specialization=EXCLUDED.condition_specialization, "
                "doctor_title=EXCLUDED.doctor_title, "
                "office_business_name=EXCLUDED.office_business_name, "
                "office_street_address=EXCLUDED.office_street_address, "
                "office_city=EXCLUDED.office_city, "
                "office_state=EXCLUDED.office_state, "
                "office_zip_code=EXCLUDED.office_zip_code, "
                "website_link=EXCLUDED.website_link, "
                "office_latitude=EXCLUDED.office_latitude, "
                "office_longitude=EXCLUDED.office_longitude"
            ).format(
                sql.SQL(", ").join(map(sql.Identifier, INSERT_FIELDS)),
                sql.SQL(", ").join(sql.Placeholder() for _ in INSERT_FIELDS)
            )
            for row in data:
                values = [
                    int(row["doctor_id"]), row["doctor_last_name"],
                    row["doctor_first_name"], row["doctor_title"],
                    target_specialist_id(row["specialist_id"]), row["condition_specialization"],
                    row["office_business_name"], row["office_street_address"],
                    row["office_city"], row["office_state"],
                    row["office_zip_code"], row["website_link"],
                    Decimal(row["latitude"]), Decimal(row["longitude"]),
                ]
                cur.execute(stmt, values)

            cur.execute(
                "SELECT COUNT(*) FROM public.doctors WHERE doctor_id = ANY(%s)", (ids,)
            )
            matched_count = cur.fetchone()[0]
            if matched_count != len(ids):
                raise RuntimeError(f"Doctor import count mismatch: {matched_count}")

            # Explicit primary key IDs need their owned sequence raised accordingly.
            cur.execute("SELECT pg_get_serial_sequence('public.doctors', 'doctor_id')")
            seq = cur.fetchone()[0]
            if seq:
                cur.execute("SELECT MAX(doctor_id) FROM public.doctors")
                max_id = cur.fetchone()[0]
                cur.execute("SELECT setval(%s::regclass, %s, true)", (seq, max_id))
            print(
                f"DOCTOR_IMPORT_SUCCESS matched={matched_count} "
                f"new={matched_count - len(existing)} existing={len(existing)} "
                f"specialties={named}",
                flush=True,
            )


if __name__ == "__main__":
    main()
