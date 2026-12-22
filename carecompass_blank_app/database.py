"""PostgreSQL access for CareCompass.

All values are passed separately from the SQL text and patient creation uses a
single transaction so a partial intake cannot be committed.
"""

import os

import psycopg
from psycopg.rows import dict_row


# TEAMMATE TODO: replace the empty string with a query for your ACTUAL schema.
# The query must accept one %s value (the specialist name) and return one count.
# Example ONLY, if your real table/column have these names:
# COUNT_SQL = "SELECT COUNT(*) FROM studies WHERE specialist = %s"
# Change the table/column names in the SQL text to match your own database.
# Keep %s unquoted. Values are supplied separately in get_record_count().
COUNT_SQL = ""


class DatabaseNotConfigured(RuntimeError):
    """DATABASE_URL has not been set."""


class QueryNotConfigured(RuntimeError):
    """The teammate has not filled in COUNT_SQL."""


class InvalidQueryResult(RuntimeError):
    """The configured count query returned an unexpected result."""


def is_configured() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


def is_query_configured() -> bool:
    return bool(COUNT_SQL.strip())


def get_connection():
    """Create a connection; callers use `with` to close it after each request."""
    connection_url = os.environ.get("DATABASE_URL", "").strip()
    if not connection_url:
        raise DatabaseNotConfigured()
    return psycopg.connect(connection_url, connect_timeout=5)


def test_connection() -> None:
    """Check access to PostgreSQL without assuming any table names."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            if cursor.fetchone() != (1,):
                raise InvalidQueryResult()


def get_record_count(specialist: str) -> int:
    """Run the configured count query with the visitor's input as a parameter."""
    if not is_query_configured():
        raise QueryNotConfigured()

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(COUNT_SQL, (specialist,))
            row = cursor.fetchone()

    if row is None or len(row) != 1 or type(row[0]) is not int or row[0] < 0:
        raise InvalidQueryResult()
    return row[0]


def fallback_medical_conditions() -> list[str]:
    """Diagnoses offered when the research catalog database is not configured."""
    return [
        "Diabetes",
        "Diabetic kidney disease",
        "Type 1 diabetes",
        "Type 2 diabetes",
    ]


def list_medical_conditions() -> list[str]:
    """Return conditions backed by the research catalog."""
    # Study subtypes also contain cohort descriptions. Only expose labels
    # that identify a diagnosis, and consolidate alternate spellings.
    diabetes_subtypes = {
        "type 1": "Type 1 diabetes",
        "type 1 diabetes": "Type 1 diabetes",
        "type 2": "Type 2 diabetes",
        "type 2 diabetes": "Type 2 diabetes",
        "type 2 diabetes (niddm)": "Type 2 diabetes",
        "diabetic kidney disease": "Diabetic kidney disease",
    }
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT DISTINCT BTRIM(condition_name), BTRIM(condition_subtype)
                FROM case_studies
                WHERE NULLIF(BTRIM(condition_name), '') IS NOT NULL
                """
            )
            rows = cursor.fetchall()

    conditions = {condition for condition, _ in rows}
    for condition, subtype in rows:
        if condition.casefold() == "diabetes" and subtype:
            diagnosis = diabetes_subtypes.get(subtype.casefold())
            if diagnosis:
                conditions.add(diagnosis)
    return sorted(conditions, key=str.casefold)


def create_patient(data: dict) -> int:
    """Create the user and intake rows atomically and return the new ID."""
    user_values = (
        data["last_name"],
        data["first_name"],
        data.get("middle_name"),
        data["phone_number"],
        data["email_address"],
        data["street_number"],
        data.get("apartment_number"),
        data.get("insurance_company"),
        data.get("plan_type"),
        data.get("group_number"),
        data.get("emergency_contact"),
        data.get("emergency_relationship"),
        data.get("emergency_phone_number"),
        data.get("preferred_search_location"),
    )

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO user_database_information (
                    last_name, first_name, middle_name, phone_number,
                    email_address, street_number, apartment_number,
                    insurance_company, plan_type, group_number,
                    emergency_contact, emergency_relationship,
                    emergency_phone_number, preferred_search_location
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s
                )
                RETURNING patient_id
                """,
                user_values,
            )
            patient_id = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO patient_intake_information (
                    patient_id, date_of_birth, sex_at_birth, race_ethnicity,
                    height, weight, medical_condition, age_at_diagnosis, date_of_diagnosis,
                    currently_pregnant, age_at_intake, intake_bmi,
                    disease_stage, comorbidities, father_medical_conditions,
                    mother_medical_conditions, street_name, city, state,
                    zip_code
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, NULL,
                    %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    patient_id,
                    data["date_of_birth"],
                    data["sex_at_birth"],
                    data["race_ethnicity"],
                    data["height"],
                    data["weight"],
                    data["medical_condition"],
                    data["age_at_diagnosis"],
                    data["currently_pregnant"],
                    data["age_at_intake"],
                    data["bmi"],
                    data["disease_stage"],
                    data.get("comorbidities"),
                    data.get("father_medical_conditions"),
                    data.get("mother_medical_conditions"),
                    data["street_name"],
                    data["city"],
                    data["state"],
                    data["zip_code"],
                ),
            )

    return patient_id


def get_input_context(patient_id: int) -> dict:
    """Load only the intake values needed to prepare the signed-in patient's survey."""
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT medical_condition, age_at_intake, age_at_diagnosis,
                       sex_at_birth, currently_pregnant, intake_bmi AS bmi
                FROM patient_intake_information WHERE patient_id = %s
            """, (patient_id,))
            intake = cursor.fetchone()
            if intake is None:
                raise PatientNotFound(patient_id)
            return intake


SURVEY_COLUMNS = (
    "insulin", "hypertension", "exercise30", "walking_serious", "smoking",
    "vision_severe", "hearing_status", "slow_foot_sore", "walk_quartermile",
    "joint_symptom_screen", "right_ankle_symptoms", "left_ankle_symptoms",
    "right_toe_symptoms", "left_toe_symptoms", "balance_vertigo",
    "balance_blurred_vision", "balance_unsteady", "balance_lightheaded",
    "stroke_dx", "kidney_dx", "toothloss", "dental_recency",
    "fruit_frequency", "fruit_period", "fruit_juice_frequency",
    "fruit_juice_period", "leafy_salads_frequency", "leafy_salads_period",
    "fried_potatoes_frequency", "fried_potatoes_period",
    "other_potatoes_frequency", "other_potatoes_period",
    "other_vegetables_frequency", "other_vegetables_period",
)


def save_patient_survey(patient_id: int, data: dict) -> None:
    """Save one health survey for an existing intake record."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM patient_intake_information WHERE patient_id = %s",
                (patient_id,),
            )
            if cursor.fetchone() is None:
                raise PatientNotFound(patient_id)

            columns = ", ".join(("patient_id", *SURVEY_COLUMNS))
            placeholders = ", ".join(["%s"] * (len(SURVEY_COLUMNS) + 1))
            cursor.execute(
                f"INSERT INTO patient_health_survey ({columns}) "
                f"VALUES ({placeholders})",
                (patient_id, *(data[column] for column in SURVEY_COLUMNS)),
            )



def save_patient_geocodes(patient_id: int, geocodes: dict) -> None:
    """Persist only provider results whose storage terms allow it.

    Temporary Mapbox and Google coordinates are never stored; their status
    and provider are recorded to explain why coordinates may be absent.
    """
    home = geocodes.get("home")
    preferred = geocodes.get("preferred")

    def coordinates(value):
        if value and value.persistable:
            return (value.latitude, value.longitude)
        return (None, None)

    home_lat, home_lon = coordinates(home)
    preferred_lat, preferred_lon = coordinates(preferred)
    consented = bool(geocodes.get("consented"))
    home_status = ("not_requested" if not consented else
                   "stored" if home and home.persistable else
                   "temporary" if home else "unresolved")
    preferred_status = ("not_requested" if not consented else
                        "stored" if preferred and preferred.persistable else
                        "temporary" if preferred else
                        "unresolved" if geocodes.get("preferred_entered") else
                        "not_requested")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE patient_intake_information
                   SET latitude=%s, longitude=%s,
                       geocode_home_status=%s, geocode_home_provider=%s,
                       geocode_home_accuracy=%s, geocode_home_updated_at=now()
                 WHERE patient_id=%s
            """, (
                home_lat, home_lon, home_status,
                home.provider if home else None,
                home.accuracy if home else None, patient_id,
            ))
            if cursor.rowcount != 1:
                raise PatientNotFound(patient_id)
            cursor.execute("""
                UPDATE user_database_information
                   SET preferred_search_latitude=%s,
                       preferred_search_longitude=%s,
                       location_geocoding_consent=%s,
                       preferred_geocode_status=%s, preferred_geocode_provider=%s,
                       preferred_geocode_accuracy=%s,
                       preferred_geocode_updated_at=now()
                 WHERE patient_id=%s
            """, (
                preferred_lat, preferred_lon, consented, preferred_status,
                preferred.provider if preferred else None,
                preferred.accuracy if preferred else None, patient_id,
            ))
            if cursor.rowcount != 1:
                raise PatientNotFound(patient_id)


def get_patient_geocode_status(patient_id: int) -> dict:
    """Return location-status metadata to the same browser session only."""
    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT p.latitude, p.longitude, p.geocode_home_status,
                       p.geocode_home_provider, p.geocode_home_accuracy,
                       u.preferred_search_location, u.location_geocoding_consent,
                       u.preferred_search_latitude, u.preferred_search_longitude,
                       u.preferred_geocode_status, u.preferred_geocode_provider,
                       u.preferred_geocode_accuracy
                  FROM patient_intake_information p
                  JOIN user_database_information u USING (patient_id)
                 WHERE p.patient_id=%s
            """, (patient_id,))
            row = cursor.fetchone()
            if row is None:
                raise PatientNotFound(patient_id)
            return dict(row)



def set_preferred_search_zip(patient_id: int, zip_code: str, result) -> None:
    """Store a consented ZIP search point without changing the home address.

    Caller has already validated ZIP and obtained a persistable Census result.
    Do not write temporary or restricted third-party geocoding coordinates.
    """
    if not result.persistable:
        raise ValueError("Provider result is not eligible for storage")
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE user_database_information
                   SET preferred_search_location=%s,
                       preferred_search_latitude=%s,
                       preferred_search_longitude=%s,
                       preferred_geocode_status='stored',
                       preferred_geocode_provider=%s,
                       preferred_geocode_accuracy=%s,
                       preferred_geocode_updated_at=now(),
                       location_geocoding_consent=true,
                       updated_at=now()
                 WHERE patient_id=%s
            """, (zip_code, result.latitude, result.longitude,
                  result.provider, result.accuracy, patient_id))
            if cursor.rowcount != 1:
                raise PatientNotFound(patient_id)



def get_saved_survey(patient_id: int) -> dict | None:
    """Return the saved original survey fields for authorized reconstruction."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT * FROM patient_health_survey WHERE patient_id=%s
                ORDER BY patient_id DESC LIMIT 1
            """, (patient_id,))
            row = cursor.fetchone()
            return {name: row[name] for name in SURVEY_COLUMNS} if row else None


def get_demographics(patient_id: int) -> dict:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT date_of_birth, sex_at_birth, race_ethnicity,
                       age_at_intake, age_at_diagnosis
                  FROM patient_intake_information WHERE patient_id=%s
            """, (patient_id,))
            row = cursor.fetchone()
            if row is None:
                raise PatientNotFound(patient_id)
            return dict(row)


def update_demographics(patient_id: int, values: dict) -> None:
    """Atomically update only intake step 2. Never insert a duplicate patient."""
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT age_at_diagnosis FROM patient_intake_information
                 WHERE patient_id=%s FOR UPDATE
            """, (patient_id,))
            row = cursor.fetchone()
            if row is None:
                raise PatientNotFound(patient_id)
            if row[0] is not None and values["age_at_intake"] < row[0]:
                raise ValueError("Birth date would make age at diagnosis greater than current age.")
            cursor.execute("""
                UPDATE patient_intake_information
                   SET date_of_birth=%s, sex_at_birth=%s, race_ethnicity=%s,
                       age_at_intake=%s, updated_at=now()
                 WHERE patient_id=%s
            """, (values["date_of_birth"], values["sex_at_birth"],
                  values["race_ethnicity"], values["age_at_intake"], patient_id))


def get_saved_intake(patient_id: int) -> dict:
    """Authorized patient's original intake, including contact and editable fields."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("""
                SELECT u.first_name, u.last_name, u.middle_name,
                       u.phone_number, u.email_address, u.street_number,
                       u.apartment_number, u.insurance_company, u.plan_type,
                       u.group_number, u.emergency_contact,
                       u.emergency_relationship, u.emergency_phone_number,
                       u.preferred_search_location, u.location_geocoding_consent,
                       p.date_of_birth, p.sex_at_birth, p.race_ethnicity,
                       p.height, p.weight, p.medical_condition,
                       p.age_at_diagnosis, p.currently_pregnant, p.disease_stage,
                       p.comorbidities, p.father_medical_conditions,
                       p.mother_medical_conditions, p.street_name,
                       p.city, p.state, p.zip_code
                  FROM user_database_information u
                  JOIN patient_intake_information p USING (patient_id)
                 WHERE u.patient_id=%s
            """, (patient_id,))
            data = cur.fetchone()
            if data is None:
                raise PatientNotFound(patient_id)
            result = dict(data)
            result["date_of_birth"] = result["date_of_birth"].isoformat()
            # Postgres stores height in cm and weight in lb; the frontend will
            # prefill a metric-height / imperial-weight measurement snapshot.
            result["height"] = str(result["height"])
            result["weight"] = str(result["weight"])
            result["currently_pregnant"] = "Yes" if result["currently_pregnant"] else "No"
            return result


def update_saved_intake(patient_id: int, data: dict) -> None:
    """Update page 2 onward without duplicating an intake or changing identity."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 1 FROM user_database_information WHERE patient_id=%s FOR UPDATE
            """, (patient_id,))
            if cur.fetchone() is None:
                raise PatientNotFound(patient_id)
            cur.execute("""
                UPDATE patient_intake_information SET
                    date_of_birth=%s, sex_at_birth=%s, race_ethnicity=%s,
                    height=%s, weight=%s, medical_condition=%s,
                    age_at_diagnosis=%s, currently_pregnant=%s,
                    age_at_intake=%s, intake_bmi=%s, disease_stage=%s,
                    comorbidities=%s, father_medical_conditions=%s,
                    mother_medical_conditions=%s,
                    street_name=%s, city=%s, state=%s, zip_code=%s,
                    latitude=NULL, longitude=NULL,
                    geocode_home_status='unresolved',
                    geocode_home_provider=NULL, geocode_home_accuracy=NULL,
                    updated_at=now()
                WHERE patient_id=%s
            """, (
                data["date_of_birth"], data["sex_at_birth"],
                data["race_ethnicity"], data["height"], data["weight"],
                data["medical_condition"], data["age_at_diagnosis"],
                data["currently_pregnant"], data["age_at_intake"], data["bmi"],
                data["disease_stage"], data.get("comorbidities"),
                data.get("father_medical_conditions"),
                data.get("mother_medical_conditions"), data["street_name"],
                data["city"], data["state"], data["zip_code"], patient_id,
            ))
            cur.execute("""
                UPDATE user_database_information SET
                    street_number=%s, apartment_number=%s, insurance_company=%s,
                    plan_type=%s, group_number=%s, emergency_contact=%s,
                    emergency_relationship=%s, emergency_phone_number=%s,
                    preferred_search_location=%s,
                    location_geocoding_consent=%s,
                    preferred_search_latitude=NULL,
                    preferred_search_longitude=NULL,
                    preferred_geocode_status='unresolved',
                    preferred_geocode_provider=NULL,
                    preferred_geocode_accuracy=NULL, updated_at=now()
                WHERE patient_id=%s
            """, (
                data["street_number"], data.get("apartment_number"), data.get("insurance_company"),
                data.get("plan_type"), data.get("group_number"),
                data.get("emergency_contact"), data.get("emergency_relationship"),
                data.get("emergency_phone_number"),
                data.get("preferred_search_location"),
                data.get("location_geocoding_consent", False), patient_id,
            ))


def upsert_patient_survey(patient_id: int, data: dict) -> None:
    """Replace an authorized user's previous survey, not another patient's."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM patient_intake_information WHERE patient_id=%s", (patient_id,))
            if cur.fetchone() is None:
                raise PatientNotFound(patient_id)
            columns = ", ".join(("patient_id", *SURVEY_COLUMNS))
            holders = ", ".join(["%s"] * (len(SURVEY_COLUMNS) + 1))
            updates = ", ".join(f"{key}=EXCLUDED.{key}" for key in SURVEY_COLUMNS)
            cur.execute(
                f"INSERT INTO patient_health_survey ({columns}) VALUES ({holders}) "
                f"ON CONFLICT (patient_id) DO UPDATE SET {updates}",
                (patient_id, *(data[column] for column in SURVEY_COLUMNS)),
            )


def get_nearby_doctor_rows() -> list[dict]:
    """Directory only. Do not expose entire physician coordinates to the browser."""
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("""
                SELECT d.doctor_id, d.doctor_first_name, d.doctor_last_name,
                       d.doctor_title, d.specialist_id,
                       d.office_business_name, d.office_street_address,
                       d.office_city, d.office_state, d.office_zip_code,
                       d.website_link, d.office_latitude, d.office_longitude
                FROM doctors d
                WHERE d.office_latitude IS NOT NULL
                  AND d.office_longitude IS NOT NULL
            """)
            return list(cur.fetchall())


class PatientNotFound(LookupError):
    """The requested patient intake does not exist."""
