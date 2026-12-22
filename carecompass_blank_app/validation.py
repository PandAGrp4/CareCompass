"""Request validation for patient intake and health survey payloads."""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re


class ValidationError(ValueError):
    def __init__(self, errors: dict):
        super().__init__("Request validation failed.")
        self.errors = errors


INTAKE_REQUIRED = (
    "first_name", "last_name", "phone_number", "email_address",
    "date_of_birth", "sex_at_birth", "race_ethnicity", "height", "weight",
    "medical_condition", "currently_pregnant", "disease_stage",
    "street_number", "street_name", "city", "state", "zip_code",
)
INTAKE_OPTIONAL = (
    "middle_name", "comorbidities", "father_medical_conditions",
    "mother_medical_conditions", "apartment_number", "insurance_company",
    "plan_type", "group_number", "emergency_contact",
    "emergency_relationship", "emergency_phone_number",
    "preferred_search_location",
)
RACE_VALUES = {
    "American Indian or Alaska Native", "Asian", "Black or African American",
    "Hispanic or Latino", "Middle Eastern or North African",
    "Native Hawaiian or Other Pacific Islander", "White", "Other",
}


def _clean_text(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value else None


def _iso_date(value):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return parsed.isoformat() if parsed <= date.today() else None


MIN_AGE = 20
MAX_AGE = 79
CM_PER_INCH = Decimal("2.54")
KG_PER_POUND = Decimal("0.45359237")


def birth_date_bounds():
    """Inclusive dates for completed ages 20–79, shared by intake and validation."""
    today = date.today()

    def years_ago(years):
        year = today.year - years
        day = min(today.day, monthrange(year, today.month)[1])
        return date(year, today.month, day)

    earliest = years_ago(MAX_AGE + 1) + timedelta(days=1)
    return {"min": earliest.isoformat(), "max": years_ago(MIN_AGE).isoformat(), "today": today.isoformat()}


def _decimal(value, *, allow_zero=False):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite() or number < 0 or (number == 0 and not allow_zero):
        return None
    return number


def validate_intake(payload):
    if not isinstance(payload, dict):
        raise ValidationError({"request": "A JSON object is required."})

    cleaned = {key: _clean_text(payload.get(key)) for key in INTAKE_REQUIRED}
    cleaned.update({key: _clean_text(payload.get(key)) for key in INTAKE_OPTIONAL})
    consent = payload.get("location_geocoding_consent", False)
    cleaned["location_geocoding_consent"] = consent is True or consent == "yes"

    errors = {}
    field_limits = {
        "first_name": 150, "last_name": 150, "middle_name": 150,
        "phone_number": 30, "email_address": 255, "street_number": 20,
        "apartment_number": 50, "insurance_company": 255,
        "plan_type": 150, "group_number": 100, "emergency_contact": 255,
        "emergency_relationship": 150, "emergency_phone_number": 30,
        "preferred_search_location": 255, "sex_at_birth": 50,
        "disease_stage": 50, "street_name": 255, "city": 150,
        "state": 100, "zip_code": 20,
    }

    for key in INTAKE_REQUIRED:
        if key in {"race_ethnicity", "height", "weight"}:
            continue
        if not cleaned[key]:
            errors[key] = "This field is required."

    for key, maximum in field_limits.items():
        if cleaned.get(key) and len(cleaned[key]) > maximum:
            errors[key] = f"Use {maximum} characters or fewer."

    cleaned["date_of_birth"] = _iso_date(payload.get("date_of_birth"))
    birth = cleaned["date_of_birth"]
    bounds = birth_date_bounds()
    if not birth or not bounds["min"] <= birth <= bounds["max"]:
        errors["date_of_birth"] = f"CareCompass supports ages {MIN_AGE} to {MAX_AGE}."
    else:
        dob = date.fromisoformat(birth)
        today = date.today()
        cleaned["age_at_intake"] = today.year - dob.year - (
            (today.month, today.day) < (dob.month, dob.day)
        )

    diagnosis = str(payload.get("age_at_diagnosis", "")).strip()
    if not re.fullmatch(r"[0-9]{1,2}", diagnosis) or int(diagnosis) > cleaned.get("age_at_intake", MAX_AGE):
        errors["age_at_diagnosis"] = "Enter a whole number from 0 to your current age."
    else:
        cleaned["age_at_diagnosis"] = int(diagnosis)

    if cleaned["currently_pregnant"] not in {"Yes", "No"}:
        errors["currently_pregnant"] = "Please answer the current pregnancy question."
    else:
        cleaned["currently_pregnant"] = cleaned["currently_pregnant"] == "Yes"

    if cleaned.get("email_address") and not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned["email_address"]
    ):
        errors["email_address"] = "Enter a valid email address."

    if cleaned.get("sex_at_birth") not in {"Female", "Male"}:
        errors["sex_at_birth"] = "Choose a valid option."
    if cleaned.get("disease_stage") not in {
        "Early", "Intermediate", "Advanced", "Unknown", "Not Applicable"
    }:
        errors["disease_stage"] = "Choose a valid option."

    races = payload.get("race_ethnicity")
    if not isinstance(races, list) or not races or any(x not in RACE_VALUES for x in races):
        errors["race_ethnicity"] = "Choose at least one valid option."
    else:
        cleaned["race_ethnicity"] = list(dict.fromkeys(races))

    units = payload.get("unit_system")
    if units not in ("metric", "imperial"):
        errors["unit_system"] = "Choose Metric or Imperial for your measurements."
    # A unit toggle can leave the last edit of each measurement in different units.
    # Convert the original inputs here, before any browser display rounding.
    height_unit = payload.get("height_unit", "cm" if units == "metric" else "in")
    weight_unit = payload.get("weight_unit", "kg" if units == "metric" else "lb")
    if height_unit not in ("cm", "in") or weight_unit not in ("kg", "lb"):
        errors["unit_system"] = "Choose valid height and weight units."
    height = _decimal(payload.get("height"))
    weight = _decimal(payload.get("weight"))
    # Guard decimal arithmetic against extreme exponents in direct API requests.
    if height is None or not Decimal("0.01") <= height < 10000:
        errors["height"] = "Enter a valid positive height."
    if weight is None or not Decimal("0.01") <= weight < 10000:
        errors["weight"] = "Enter a valid positive weight."

    if errors:
        raise ValidationError(errors)

    # Existing database rows use centimeters and pounds.
    height_cm = height if height_unit == "cm" else height * CM_PER_INCH
    weight_kg = weight if weight_unit == "kg" else weight * KG_PER_POUND
    cleaned["height"] = height_cm
    cleaned["weight"] = weight if weight_unit == "lb" else weight / KG_PER_POUND
    cleaned["bmi"] = None if cleaned["currently_pregnant"] else weight_kg / (height_cm / 100) ** 2
    return cleaned


def validate_demographics(payload):
    """Validate the exact fields from intake page 2 without requiring a new intake."""
    if not isinstance(payload, dict):
        raise ValidationError({"request": "A JSON object is required."})
    errors = {}
    birth = _iso_date(payload.get("date_of_birth"))
    bounds = birth_date_bounds()
    if birth is None or not bounds["min"] <= birth <= bounds["max"]:
        errors["date_of_birth"] = "Choose a valid date for ages 20–79."
    sex = payload.get("sex_at_birth")
    if sex not in {"Female", "Male"}:
        errors["sex_at_birth"] = "Choose a valid option."
    races = payload.get("race_ethnicity")
    if not isinstance(races, list) or not races or any(x not in RACE_VALUES for x in races):
        errors["race_ethnicity"] = "Choose at least one valid option."
    if errors:
        raise ValidationError(errors)
    today = date.today()
    dob = date.fromisoformat(birth)
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return {"date_of_birth": birth, "sex_at_birth": sex,
            "race_ethnicity": list(dict.fromkeys(races)), "age_at_intake": age}


SURVEY_CHOICES = {
    "insulin": {"Yes", "No"},
    "hypertension": {"Yes", "No", "Pregnancy only", "Borderline only"},
    "exercise30": {"Yes", "No"},
    "walking_serious": {"Yes", "No"},
    "smoking": {"never", "former", "current"},
    "vision_severe": {"Yes", "No"},
    "hearing_status": {"Excellent", "Good", "A little trouble", "Moderate trouble", "A lot of trouble", "Deaf"},
    "slow_foot_sore": {"Yes", "No"},
    "walk_quartermile": {"none", "little", "somewhat", "very", "cannot", "does_not_do"},
    "joint_symptom_screen": {"Yes", "No"},
    "balance_vertigo": {"Yes", "No"},
    "balance_blurred_vision": {"Yes", "No"},
    "balance_unsteady": {"Yes", "No"},
    "balance_lightheaded": {"Yes", "No"},
    "stroke_dx": {"Yes", "No"},
    "kidney_dx": {"Yes", "No"},
    "toothloss": {"none", "1-5", "6+_not_all", "all"},
    "dental_recency": {"<1_year", "1-<2_years", "2-<5_years", "5+_years", "never"},
}
JOINT_FIELDS = (
    "right_ankle_symptoms", "left_ankle_symptoms",
    "right_toe_symptoms", "left_toe_symptoms",
)
NUTRITION_NAMES = (
    "fruit", "fruit_juice", "leafy_salads", "fried_potatoes",
    "other_potatoes", "other_vegetables",
)


def validate_survey(payload):
    if not isinstance(payload, dict):
        raise ValidationError({"request": "A JSON object is required."})
    cleaned, errors = {}, {}

    for key, choices in SURVEY_CHOICES.items():
        value = _clean_text(payload.get(key))
        if value not in choices:
            errors[key] = "Choose a valid option."
        else:
            cleaned[key] = value

    joint_yes = cleaned.get("joint_symptom_screen") == "Yes"
    for key in JOINT_FIELDS:
        value = _clean_text(payload.get(key))
        if joint_yes and value not in {"Yes", "No"}:
            errors[key] = "Choose a valid option."
        cleaned[key] = value if joint_yes else None

    for name in NUTRITION_NAMES:
        frequency_key, period_key = f"{name}_frequency", f"{name}_period"
        frequency, period = payload.get(frequency_key), payload.get(period_key)
        number = _decimal(frequency, allow_zero=True)
        if number is None or (number and abs(number.adjusted()) > 20):
            errors[frequency_key] = "Enter zero or a positive number."
        if period not in ("day", "week", "month"):
            errors[period_key] = "Choose day, week, or month."
        cleaned[frequency_key] = number
        cleaned[period_key] = period

    if errors:
        raise ValidationError(errors)
    return cleaned
