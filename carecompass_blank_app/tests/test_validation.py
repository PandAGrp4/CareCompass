import unittest

from validation import ValidationError, validate_intake, validate_survey


def valid_intake():
    return {
        "first_name": "Jane", "last_name": "Doe", "phone_number": "555-0100",
        "email_address": "jane@example.com", "date_of_birth": "1980-01-02",
        "sex_at_birth": "Female", "race_ethnicity": ["Asian", "White"],
        "height": "65", "weight": "145", "medical_condition": "Diabetes",
        "date_of_diagnosis": "2020-02-03", "disease_stage": "Unknown",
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

    def test_intake_rejects_bad_email_and_empty_race(self):
        payload = valid_intake()
        payload.update(email_address="bad", race_ethnicity=[])
        with self.assertRaises(ValidationError) as caught:
            validate_intake(payload)
        self.assertIn("email_address", caught.exception.errors)
        self.assertIn("race_ethnicity", caught.exception.errors)

    def test_unknown_nutrition_stays_null(self):
        payload = valid_survey()
        payload["fruit_frequency"] = None
        payload["fruit_period"] = None
        result = validate_survey(payload)
        self.assertIsNone(result["fruit_frequency"])
        self.assertIsNone(result["fruit_period"])

    def test_nutrition_requires_complete_pair(self):
        payload = valid_survey()
        payload["fruit_period"] = None
        with self.assertRaises(ValidationError) as caught:
            validate_survey(payload)
        self.assertIn("fruit_period", caught.exception.errors)


if __name__ == "__main__":
    unittest.main()
