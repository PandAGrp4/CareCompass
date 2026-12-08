"""Request validation for patient intake and health survey payloads."""

from datetime import date
from decimal import Decimal, InvalidOperation
import re


class ValidationError(ValueError):
    def __init__(self, errors: dict):
        super().__init__("Request validation failed.")
        self.errors = errors


INTAKE_REQUIRED = (
    "first_name", "last_name", "phone_number", "email_address",
    "date_of_birth", "sex_at_birth", "race_ethnicity", "height", "weight",
    "medical_condition", "date_of_diagnosis", "disease_stage",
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


def _positive_decimal(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() and number > 0 else None


def validate_intake(payload):
    if not isinstance(payload, dict):
        raise ValidationError({"request": "A JSON object is required."})

    cleaned = {key: _clean_text(payload.get(key)) for key in INTAKE_REQUIRED}
    cleaned.update({key: _clean_text(payload.get(key)) for key in INTAKE_OPTIONAL})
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
    cleaned["date_of_diagnosis"] = _iso_date(payload.get("date_of_diagnosis"))
    for key in ("date_of_birth", "date_of_diagnosis"):
        if not cleaned[key]:
            errors[key] = "Use a valid date that is not in the future."
    if (
        cleaned.get("date_of_birth") and cleaned.get("date_of_diagnosis")
        and cleaned["date_of_diagnosis"] < cleaned["date_of_birth"]
    ):
        errors["date_of_diagnosis"] = "Date of diagnosis cannot be before date of birth."

    if cleaned.get("email_address") and not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned["email_address"]
    ):
        errors["email_address"] = "Enter a valid email address."

    if cleaned.get("sex_at_birth") not in {"Female", "Male", "Intersex"}:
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

    for key in ("height", "weight"):
        cleaned[key] = _positive_decimal(payload.get(key))
        if cleaned[key] is None:
            errors[key] = "Enter a number greater than zero."

    if errors:
        raise ValidationError(errors)
    return cleaned


SURVEY_CHOICES = {
    "insulin": {"Yes", "No", "Not sure"},
    "hypertension": {"Yes", "No", "Pregnancy only", "Borderline only", "Not sure"},
    "exercise30": {"Yes", "No", "Not sure"},
    "walking_serious": {"Yes", "No", "Not sure"},
    "smoking": {"never", "former", "current", "Not sure"},
    "vision_severe": {"Yes", "No", "Not sure"},
    "hearing_status": {"Excellent", "Good", "A little trouble", "Moderate trouble", "A lot of trouble", "Deaf", "Not sure"},
    "slow_foot_sore": {"Yes", "No", "Not sure"},
    "walk_quartermile": {"none", "little", "somewhat", "very", "cannot", "does_not_do", "Not sure"},
    "joint_symptom_screen": {"Yes", "No", "Not sure"},
    "balance_vertigo": {"Yes", "No", "Not sure"},
    "balance_blurred_vision": {"Yes", "No", "Not sure"},
    "balance_unsteady": {"Yes", "No", "Not sure"},
    "balance_lightheaded": {"Yes", "No", "Not sure"},
    "stroke_dx": {"Yes", "No", "Not sure"},
    "kidney_dx": {"Yes", "No", "Not sure"},
    "toothloss": {"none", "1-5", "6+_not_all", "all", "Not sure"},
    "dental_recency": {"<1_year", "1-<2_years", "2-<5_years", "5+_years", "never", "Not sure"},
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
        if joint_yes and value not in {"Yes", "No", "Not sure"}:
            errors[key] = "Choose a valid option."
        cleaned[key] = value if joint_yes else None

    for name in NUTRITION_NAMES:
        frequency_key, period_key = f"{name}_frequency", f"{name}_period"
        frequency, period = payload.get(frequency_key), payload.get(period_key)
        if frequency is None and period is None:
            cleaned[frequency_key] = cleaned[period_key] = None
            continue
        number = _positive_decimal(frequency)
        if number is None and str(frequency) not in {"0", "0.0"}:
            errors[frequency_key] = "Enter zero or a positive number, or choose Not sure."
        if period not in {"day", "week", "month"}:
            errors[period_key] = "Choose day, week, or month."
        cleaned[frequency_key] = Decimal("0") if str(frequency) in {"0", "0.0"} else number
        cleaned[period_key] = period

    if errors:
        raise ValidationError(errors)
    return cleaned
