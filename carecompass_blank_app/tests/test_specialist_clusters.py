import unittest
from decimal import Decimal

from model_inputs import CONTRACT, prepare_inputs
from specialist_clusters import cluster_report, nearest_cluster
from tests.test_validation import valid_intake, valid_survey
from validation import validate_intake, validate_survey


class SpecialistClusterTests(unittest.TestCase):
    def setUp(self):
        self.intake = validate_intake(valid_intake())
        self.intake.update(age_at_intake=52, age_at_diagnosis=42, bmi=Decimal("24.9999"))

    def report(self, survey, **updates):
        return cluster_report(prepare_inputs({**self.intake, **updates}, validate_survey(survey)))

    def test_reference_assignments_across_diabetes_options(self):
        # Reference IDs computed separately with squared distances on the fitted JSON files.
        expected = {"PCP": 3, "ENDO": 4, "RD": 3, "EYE": 5, "FOOT": 2, "HEAR": 4,
                    "DENT": 3, "NEURO": 4, "RENAL": 3, "DERM": 3, "EXER": 3}
        for condition in ("Diabetes", "Type 1 diabetes", "Type 2 diabetes", "Diabetic kidney disease"):
            with self.subTest(condition=condition):
                rows = self.report(valid_survey(), medical_condition=condition)
                self.assertEqual(len(rows), 11)
                self.assertEqual({r["code"]: r["cluster_id"] for r in rows}, expected)
                self.assertTrue(all(r["reason"] is None for r in rows))

    def test_different_answers_change_assignments_including_special_responses(self):
        rows = self.report(dict(
            valid_survey(), hearing_status="Deaf", smoking="current", dental_recency="never",
            walk_quartermile="does_not_do", insulin="Yes", toothloss="all", kidney_dx="Yes",
            stroke_dx="Yes", exercise30="No", walking_serious="Yes", vision_severe="Yes",
            slow_foot_sore="Yes", hypertension="Yes", balance_vertigo="Yes",
        ))
        self.assertEqual({r["code"]: r["cluster_id"] for r in rows}, {
            "PCP": 2, "ENDO": 2, "RD": 7, "EYE": 7, "FOOT": 3, "HEAR": 2,
            "DENT": 4, "NEURO": 3, "RENAL": 6, "DERM": 4, "EXER": 2,
        })

    def test_saved_centers_and_tie_break(self):
        for spec in CONTRACT["specialists"].values():
            for number, center in enumerate(spec["centroids_scaled"], start=1):
                self.assertEqual(nearest_cluster(center, spec), number)
        spec = {"centroids_scaled": [[0], [2]], "cluster_id_offset": 1}
        self.assertEqual(nearest_cluster([1], spec), 1)
        with self.assertRaises(ValueError):
            nearest_cluster([1, 2], spec)

    def test_skips_without_imputing(self):
        for changes, reason, count in [
            ({"currently_pregnant": True}, "pregnancy_bmi_excluded", 10),
            ({"bmi": None}, "missing_bmi", 10),
            ({"currently_pregnant": None}, "incomplete_intake", 11),
            ({"medical_condition": "Prediabetes"}, "unsupported_condition", 11),
        ]:
            rows = self.report(valid_survey(), **changes)
            skipped = [r for r in rows if r["cluster_id"] is None]
            self.assertEqual(len(skipped), count)
            self.assertEqual({r["reason"] for r in skipped}, {reason})
            if count == 10:
                self.assertEqual([r["code"] for r in rows if r["cluster_id"]], ["NEURO"])
