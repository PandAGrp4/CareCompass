import unittest

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from validation import (
    JOINT_FIELDS, NUTRITION_NAMES, SURVEY_CHOICES, ValidationError,
    birth_date_bounds, validate_intake, validate_survey,
)


def valid_intake():
    return {
        "first_name": "Jane", "last_name": "Doe", "phone_number": "555-0100",
        "email_address": "jane@example.com", "date_of_birth": "1980-01-02",
        "sex_at_birth": "Female", "race_ethnicity": ["Asian", "White"],
        "unit_system": "imperial", "height": "65", "weight": "145",
        "medical_condition": "Diabetes",
        "age_at_diagnosis": "18", "currently_pregnant": "No", "disease_stage": "Unknown",
        "street_number": "10", "street_name": "Main St", "city": "Albany",
        "state": "NY", "zip_code": "12207",
    }


def valid_survey():
    result = {
        "insulin": "No", "hypertension": "No", "exercise30": "Yes",
        "walking_serious": "No", "smoking": "never", "vision_severe": "No",
        "hearing_status": "Good", "slow_foot_sore": "No",
        "walk_quartermile": "none", "joint_symptom_screen": "No",
        "balance_vertigo": "No", "balance_blurred_vision": "No",
        "balance_unsteady": "No", "balance_lightheaded": "No",
        "stroke_dx": "No", "kidney_dx": "No", "toothloss": "none",
        "dental_recency": "<1_year",
    }
    for name in (
        "fruit", "fruit_juice", "leafy_salads", "fried_potatoes",
        "other_potatoes", "other_vegetables",
    ):
        result[f"{name}_frequency"] = "1"
        result[f"{name}_period"] = "day"
    return result


class ValidationTests(unittest.TestCase):
    def test_intake_normalizes_values(self):
        result = validate_intake(valid_intake())
        self.assertEqual(result["first_name"], "Jane")
        self.assertEqual(result["race_ethnicity"], ["Asian", "White"])

    def test_equivalent_measurements_produce_same_bmi_and_storage_values(self):
        imperial = validate_intake({**valid_intake(), "height": "70", "weight": "150"})
        metric = validate_intake({
            **valid_intake(), "unit_system": "metric", "height": "177.8", "weight": "68.0388555",
        })
        for data in (imperial, metric):
            self.assertEqual(data["height"], Decimal("177.8"))
            self.assertEqual(data["weight"], Decimal("150"))
            self.assertEqual(data["bmi"], Decimal("68.0388555") / Decimal("1.778") ** 2)

    def test_metric_bmi_uses_original_weight_without_rounding(self):
        data = validate_intake({
            **valid_intake(), "unit_system": "metric", "height": "170", "weight": "70",
            "bmi": 999,
        })
        self.assertEqual(data["bmi"], Decimal("70") / Decimal("1.70") ** 2)
        self.assertEqual(data["weight"], Decimal("70") / Decimal("0.45359237"))

    def test_invalid_measurements(self):
        for field in ("height", "weight"):
            for value in (None, "", "NaN", "Infinity", "0", "-1", "1e999999"):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValidationError) as caught:
                        validate_intake({**valid_intake(), field: value})
                    self.assertIn(field, caught.exception.errors)

    def test_intake_rejects_bad_email_and_empty_race(self):
        payload = valid_intake()
        payload.update(email_address="bad", race_ethnicity=[])
        with self.assertRaises(ValidationError) as caught:
            validate_intake(payload)
        self.assertIn("email_address", caught.exception.errors)
        self.assertIn("race_ethnicity", caught.exception.errors)

    @patch("validation.date", wraps=date)
    def test_birthdays_at_both_limits(self, clock):
        clock.today.return_value = date(2026, 12, 18)
        for dob in ("1946-12-19", "2006-12-18"):
            self.assertEqual(validate_intake({**valid_intake(), "date_of_birth": dob})["date_of_birth"], dob)
        for dob in ("1946-12-18", "2006-12-19"):
            with self.assertRaises(ValidationError) as caught:
                validate_intake({**valid_intake(), "date_of_birth": dob})
            self.assertIn("date_of_birth", caught.exception.errors)

    @patch("validation.date", wraps=date)
    def test_leap_and_year_end_bounds(self, clock):
        clock.today.return_value = date(2024, 2, 29)
        self.assertEqual(birth_date_bounds(), {"min": "1944-03-01", "max": "2004-02-29", "today": "2024-02-29"})
        clock.today.return_value = date(2026, 12, 31)
        self.assertEqual(birth_date_bounds(), {"min": "1947-01-01", "max": "2006-12-31", "today": "2026-12-31"})

    def test_supported_sex_values(self):
        for sex in ("Female", "Male"):
            result = validate_intake({**valid_intake(), "sex_at_birth": sex})
            self.assertEqual(result["sex_at_birth"], sex)

    def test_every_visible_choice_rejects_unknown(self):
        payload = valid_survey()
        payload["joint_symptom_screen"] = "Yes"
        payload.update(dict.fromkeys(JOINT_FIELDS, "No"))
        validate_survey(payload)
        for key in (*SURVEY_CHOICES, *JOINT_FIELDS):
            with self.subTest(field=key):
                with self.assertRaises(ValidationError) as caught:
                    validate_survey({**payload, key: "Not sure"})
                self.assertIn(key, caught.exception.errors)

    def test_unknown_nutrition_is_rejected(self):
        for name in NUTRITION_NAMES:
            with self.subTest(food=name):
                payload = valid_survey()
                payload[f"{name}_frequency"] = None
                payload[f"{name}_period"] = None
                with self.assertRaises(ValidationError) as caught:
                    validate_survey(payload)
                self.assertIn(f"{name}_frequency", caught.exception.errors)
                self.assertIn(f"{name}_period", caught.exception.errors)

    def test_nutrition_requires_complete_pair(self):
        payload = valid_survey()
        payload["fruit_period"] = None
        with self.assertRaises(ValidationError) as caught:
            validate_survey(payload)
        self.assertIn("fruit_period", caught.exception.errors)


if __name__ == "__main__":
    unittest.main()
