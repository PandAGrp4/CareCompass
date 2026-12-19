import json
import unittest
from decimal import Decimal

from input_contract import PACKAGE
from model_inputs import CONTRACT, derive_measurements, prepare_inputs
from tests.test_validation import valid_intake, valid_survey
from validation import JOINT_FIELDS, ValidationError, validate_intake, validate_survey


class InputTests(unittest.TestCase):
    def setUp(self):
        self.intake = validate_intake({**valid_intake(), "medical_condition": "Type 2 diabetes"})
        self.intake.update(age_at_intake=52, age_at_diagnosis=42, bmi=Decimal("24.9999"))
        self.survey = validate_survey(valid_survey())

    def test_reject_invalid_diagnosis_age_or_missing_pregnancy(self):
        for age in ("", None, "-1", "18.5", 80, True):
            with self.subTest(age=age), self.assertRaises(ValidationError):
                validate_intake({**valid_intake(), "age_at_diagnosis": age})
        for answer in ("Not sure", None, ""):
            with self.subTest(answer=answer), self.assertRaises(ValidationError):
                validate_intake({**valid_intake(), "currently_pregnant": answer})
        payload = {**valid_intake(), "age_at_diagnosis": 0}
        self.assertEqual(validate_intake(payload)["age_at_diagnosis"], 0)
        age = validate_intake(payload)["age_at_intake"]
        self.assertEqual(validate_intake({**payload, "age_at_diagnosis": age})["age_at_diagnosis"], age)
        with self.assertRaises(ValidationError):
            validate_intake({**payload, "age_at_diagnosis": age + 1})

    def test_all_11_vectors_match_saved_order_and_scaling(self):
        result = prepare_inputs(self.intake, self.survey)
        expected = {
            "PCP": [1, 0, 1, 1, 0, 1, 0, 0, 1, 0],
            "ENDO": [1, 0, 1, 1, 2, 0],
            "RD": [1, 0, 1, 1, 1, 1, 1],
            "EYE": [1, 0, 1, 1, 0, 1, 0, 0, 0],
            "FOOT": [1, 0, 1, 1, 0, 0, 0, 0, 0, 0],
            "HEAR": [1, 0, 1, 1, 1, 0, 0, 0],
            "DENT": [1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
            "NEURO": [1, 0, 1, 0, 0],
            "RENAL": [1, 0, 1, 1, 0, 0],
            "DERM": [1, 0, 1, 1, 0, 1, 0, 0, 0],
            "EXER": [1, 0, 1, 1, 1, 0],
        }
        self.assertEqual(set(expected), set(result["prepared"]))
        self.assertFalse(result["skipped"])
        self.assertEqual(len(derive_measurements(self.intake, self.survey)), 21)
        for spec in PACKAGE.glob("*_model.json"):
            model = json.loads(spec.read_text())
            code = model["specialist"]
            self.assertEqual(CONTRACT["specialists"][code]["centroids_scaled"], model["centroids_scaled"])
            actual = result["prepared"][code]
            self.assertEqual(actual["feature_order"], model["feature_order"])
            self.assertEqual(actual["encoded"], expected[code])
            self.assertEqual(actual["scaled"], [
                x * w for x, w in zip(expected[code], model["scaling_multipliers"], strict=True)
            ])

    def test_pregnancy_excludes_only_bmi_dependent_inputs(self):
        intake = validate_intake({
            **valid_intake(), "medical_condition": "Type 2 diabetes",
            "currently_pregnant": "Yes", "bmi": 22,
        })
        self.assertIsNone(intake["bmi"])
        result = prepare_inputs(intake, self.survey)
        self.assertEqual(list(result["prepared"]), ["NEURO"])
        self.assertEqual(len(result["skipped"]), 10)
        self.assertEqual(set(result["skipped"].values()), {"pregnancy_bmi_excluded"})

    def test_unsupported_condition_and_legacy_records_do_not_assume_eligibility(self):
        for update in ({"medical_condition": "Prediabetes"}, {"currently_pregnant": None}):
            result = prepare_inputs({**self.intake, **update}, self.survey)
            self.assertFalse(result["prepared"])
            self.assertEqual(len(result["skipped"]), 11)

    def test_unit_switch_preserves_exact_bmi_cutoffs(self):
        for weight, code in (("53.465", 1), ("72.25", 2), ("86.70", 3)):
            intake = validate_intake({
                **valid_intake(), "medical_condition": "Type 2 diabetes",
                "unit_system": "imperial", "height_unit": "cm", "weight_unit": "kg",
                "height": "170", "weight": weight,
            })
            result = prepare_inputs(intake, self.survey)
            self.assertEqual(result["prepared"]["ENDO"]["encoded"][3], code)
        with self.assertRaises(ValidationError):
            validate_intake({**valid_intake(), "height_unit": "lb"})

    def test_exact_band_cutoffs(self):
        for bmi, code in (("18.49", 0), ("18.5", 1), ("24.9999", 1), ("25", 2), ("30", 3)):
            result = prepare_inputs({**self.intake, "bmi": Decimal(bmi)}, self.survey)
            self.assertEqual(result["prepared"]["ENDO"]["encoded"][3], code)
        for age, code in ((20, 0), (39, 0), (40, 1), (59, 1), (60, 2), (79, 2)):
            result = prepare_inputs({**self.intake, "age_at_intake": age, "age_at_diagnosis": age}, self.survey)
            self.assertEqual(result["prepared"]["ENDO"]["encoded"][0], code)
        for years, code in ((0, 0), (4, 0), (5, 1), (9, 1), (10, 2), (19, 2), (20, 3)):
            result = prepare_inputs({**self.intake, "age_at_diagnosis": 52 - years}, self.survey)
            self.assertEqual(result["prepared"]["ENDO"]["encoded"][4], code)

    def test_diet_thresholds_and_valid_zero(self):
        survey = validate_survey({
            **valid_survey(), "fruit_frequency": "1", "fruit_period": "week",
            "fruit_juice_frequency": "6", "fruit_juice_period": "week",
            "leafy_salads_frequency": "0", "other_potatoes_frequency": "0",
            "fried_potatoes_frequency": "0", "other_vegetables_frequency": "29.9",
            "other_vegetables_period": "month",
        })
        self.assertEqual(prepare_inputs(self.intake, survey)["prepared"]["RD"]["encoded"][-2:], [1, 0])
        survey.update(fruit_frequency=Decimal("0.9"), other_vegetables_frequency=Decimal("30"))
        self.assertEqual(prepare_inputs(self.intake, survey)["prepared"]["RD"]["encoded"][-2:], [0, 1])

    def test_special_categories_and_aggregates(self):
        payload = {
            **valid_survey(), **dict.fromkeys(JOINT_FIELDS, "No"), "joint_symptom_screen": "Yes",
            "right_toe_symptoms": "Yes", "walk_quartermile": "does_not_do", "balance_vertigo": "Yes",
            "dental_recency": "never", "toothloss": "6+_not_all", "smoking": "former",
            "hearing_status": "A little trouble", "hypertension": "Pregnancy only",
        }
        x = prepare_inputs(self.intake, validate_survey(payload))["prepared"]
        self.assertEqual(x["HEAR"]["encoded"][-4:], [0, 1, 0, 1])
        self.assertEqual(x["FOOT"]["encoded"][4:], [1, .5, .5, .5, .5, 1])
        self.assertEqual(x["DENT"]["encoded"][7:], [2, .5, .5, .5, 1])
        self.assertEqual(x["NEURO"]["encoded"][-2:], [1, 0])
        self.assertEqual(x["RENAL"]["encoded"][-2], 0)
        payload.update(dental_recency="2-<5_years", walk_quartermile="somewhat",
                       hypertension="Borderline only", right_toe_symptoms="No")
        x = prepare_inputs(self.intake, validate_survey(payload))["prepared"]
        self.assertEqual(x["FOOT"]["encoded"][4:], [0, 1, 1, 0, 0, 0])
        self.assertEqual(x["DENT"]["encoded"][-4:], [1, 1, 0, 0])
        self.assertEqual(x["RENAL"]["encoded"][-2], 0)
