"""Contract tests for the research-informed care discussion integration."""

import unittest

from model_inputs import prepare_inputs
from research_recommendations import build_research_informed_care_plan
from specialist_clusters import cluster_report
from tests.test_validation import valid_intake, valid_survey
from validation import validate_intake, validate_survey


class ResearchRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.intake = validate_intake({**valid_intake(), "medical_condition": "Type 2 diabetes"})
        self.answers = validate_survey(valid_survey())

    def make_plan(self, intake=None, answers=None):
        intake = self.intake if intake is None else intake
        answers = self.answers if answers is None else answers
        report = cluster_report(prepare_inputs(intake, answers))
        return build_research_informed_care_plan(answers, intake, report)

    def test_physical_therapy_is_survey_only_and_last(self):
        trainer = {"code": "EXER", "specialist": "Physical trainer",
                   "cluster_id": 1, "model_version": "test"}
        for report in ([], [trainer]):
            for condition in ("Type 2 diabetes", "Prediabetes"):
                intake = {**self.intake, "medical_condition": condition}
                for field, value in (("walk_quartermile", "little"),
                                     ("walking_serious", "Yes"), ("balance_unsteady", "Yes")):
                    with self.subTest(condition=condition, field=field, report=report):
                        answers = {**self.answers, field: value, "hearing_status": "A lot of trouble"}
                        plan = build_research_informed_care_plan(answers, intake, report)
                        self.assertEqual(plan[-1]["specialist"], "Physical therapist")
                        self.assertNotIn("model_context", plan[-1])
            for value in ("none", "does_not_do"):
                answers = {**self.answers, "walk_quartermile": value}
                plan = build_research_informed_care_plan(answers, self.intake, report)
                self.assertNotIn("Physical therapist", [card["specialist"] for card in plan])

    def test_baseline_diabetes_prevention_and_context(self):
        plan = self.make_plan()
        names = [card["specialist"] for card in plan]
        self.assertEqual(names, [
            "Primary care provider", "Eye care professional", "Registered dietitian", "Dentist",
        ])
        for card in plan:
            self.assertIn("discussion_level", card)
            self.assertNotIn("risk_probability", card)
            self.assertNotIn("likelihood", card)
            self.assertIn("model_context", card)
            self.assertTrue(1 <= card["model_context"]["cluster_id"])

    def test_reported_concerns_go_before_preventive_discussions(self):
        answers = dict(self.answers, slow_foot_sore="Yes", vision_severe="Yes",
                       kidney_dx="Yes", insulin="Yes")
        plan = self.make_plan(answers=answers)
        names = [card["specialist"] for card in plan]
        self.assertEqual(names[:4], [
            "Primary care provider", "Podiatrist", "Eye care professional", "Nephrologist",
        ])
        self.assertIn("Endocrinologist", names)

    def test_age_at_diagnosis_does_not_change_recommendations_or_order(self):
        first = self.make_plan()
        changed = {**self.intake, "age_at_diagnosis": 20}
        second = self.make_plan(intake=changed)
        self.assertEqual(
            [(card["specialist"], card["discussion_level"]) for card in first],
            [(card["specialist"], card["discussion_level"]) for card in second],
        )
        # Previous model's clusters may depend on a duration input; the
        # discussion plan intentionally does not use cluster IDs to rank.

    def test_non_diabetes_condition_preserves_existing_rules(self):
        intake = {**self.intake, "medical_condition": "Prediabetes"}
        plan = self.make_plan(intake=intake)
        self.assertEqual([card["specialist"] for card in plan], ["Primary care provider"])

    def test_unavailable_model_still_has_clinically_appropriate_discussions(self):
        intake = {**self.intake, "currently_pregnant": True, "bmi": None}
        plan = self.make_plan(intake=intake)
        self.assertIn("Eye care professional", [card["specialist"] for card in plan])
        self.assertTrue(any("model_context" not in card for card in plan))

    def test_model_context_cannot_add_specialists_without_supported_indications(self):
        # An arbitrary cluster ID alone is never a referral trigger.
        fake_report = [
            {"code": "RENAL", "specialist": "Nephrologist", "cluster_id": 6,
             "model_version": "1.1.0", "pattern_matches": ["kidney disease history"]}
        ]
        plan = build_research_informed_care_plan(self.answers, self.intake, fake_report)
        self.assertNotIn("Nephrologist", [card["specialist"] for card in plan])


if __name__ == "__main__":
    unittest.main()
