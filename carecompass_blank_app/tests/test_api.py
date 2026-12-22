import unittest
from unittest.mock import patch

from app import app
from geocoding import GeoResult
from validation import birth_date_bounds, validate_intake, validate_survey
from tests.test_validation import valid_intake, valid_survey


class ApiTests(unittest.TestCase):
    def setUp(self):
        config = patch.dict(app.config, TESTING=True, SECRET_KEY="test-only-session-key")
        config.start()
        self.addCleanup(config.stop)
        self.client = app.test_client()
        geocode = patch("app.geocode_intake", return_value={
            "home": None, "preferred": None, "preferred_entered": False,
        })
        self.mock_geocode = geocode.start()
        self.addCleanup(geocode.stop)
        save_location = patch("app.database.save_patient_geocodes")
        self.mock_save_location = save_location.start()
        self.addCleanup(save_location.stop)
        context = patch("app.database.get_input_context", return_value=validate_intake({
            **valid_intake(), "medical_condition": "Type 2 diabetes",
        }))
        self.context = context.start()
        self.addCleanup(context.stop)

    def set_patient_session(self, patient_id):
        with self.client.session_transaction() as session:
            session["patient_id"] = patient_id
            session["patient_cohort"] = "pilot-after-december-2026-reset"

    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    @patch("app.database.create_patient", return_value=42)
    def test_create_patient_returns_generated_id(self, create_patient, _conditions):
        response = self.client.post("/api/patients", json=valid_intake())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["patient_id"], "42")
        self.assertAlmostEqual(response.get_json()["bmi"], 145 * 0.45359237 / (65 * 0.0254) ** 2)
        with self.client.session_transaction() as session:
            self.assertEqual(session["patient_id"], 42)
        create_patient.assert_called_once()

    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    @patch("app.database.create_patient", return_value=12)
    def test_address_is_not_sent_to_geocoder_without_consent(self, _create, _conditions):
        response = self.client.post("/api/patients", json=valid_intake())
        self.assertEqual(response.status_code, 201)
        self.mock_geocode.assert_not_called()
        self.assertEqual(response.get_json()["geocoding"]["home"], None)
        self.mock_save_location.assert_called_once()
        self.assertFalse(self.mock_save_location.call_args.args[1]["consented"])

    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    @patch("app.database.create_patient", return_value=13)
    def test_explicit_consent_enables_geocoding(self, _create, _conditions):
        payload = {**valid_intake(), "location_geocoding_consent": True}
        response = self.client.post("/api/patients", json=payload)
        self.assertEqual(response.status_code, 201)
        self.mock_geocode.assert_called_once()
        self.assertTrue(self.mock_save_location.call_args.args[1]["consented"])

    @patch("app.database.get_patient_geocode_status", return_value={
        "latitude": 40.7, "longitude": -73.9, "geocode_home_status": "stored",
    })
    def test_location_requires_signed_patient_session(self, fetch_location):
        self.assertEqual(self.client.get("/api/patients/42/location").status_code, 403)
        self.set_patient_session(42)
        response = self.client.get("/api/patients/42/location")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["geocode_home_status"], "stored")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertEqual(self.client.get("/api/patients/41/location").status_code, 403)
        fetch_location.assert_called_once_with(42)

    @patch("app.database.create_patient")
    def test_missing_or_unknown_measurement_system_is_not_saved(self, create_patient):
        for units in (None, "mixed", ""):
            payload = valid_intake()
            if units is None:
                del payload["unit_system"]
            else:
                payload["unit_system"] = units
            response = self.client.post("/api/patients", json=payload)
            self.assertEqual(response.status_code, 400)
            self.assertIn("unit_system", response.get_json()["errors"])
        create_patient.assert_not_called()

    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    def test_medical_conditions_returns_catalog(self, _conditions):
        response = self.client.get("/api/medical-conditions")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "conditions": ["Diabetes"], "birth_date_bounds": birth_date_bounds(),
        })

    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    @patch("app.database.create_patient")
    def test_intake_rejects_conditions_outside_catalog(self, create_patient, _conditions):
        payload = {**valid_intake(), "medical_condition": "Unsupported condition"}
        response = self.client.post("/api/patients", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("medical_condition", response.get_json()["errors"])
        create_patient.assert_not_called()

    @patch("app.database.upsert_patient_survey")
    def test_survey_is_saved_for_route_patient(self, save_survey):
        self.set_patient_session(42)
        payload = valid_survey()
        payload["fruit_frequency"] = "0"
        response = self.client.post("/api/patients/42/survey", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["patient_id"], "42")
        self.context.assert_called_once_with(42)
        self.assertEqual(len(response.get_json()["input_readiness"]["prepared"]), 11)
        report = response.get_json()["cluster_report"]
        self.assertEqual(len(report), 11)
        self.assertEqual({row["code"] for row in report},
                         set(response.get_json()["input_readiness"]["prepared"]))
        for row in report:
            self.assertTrue(1 <= row["cluster_id"] <= row["cluster_count"])
        for private in ("centroids", "scaled", "encoded"):
            self.assertNotIn(private, response.get_data(as_text=True))
        self.assertEqual(
            [card["specialist"] for card in response.get_json()["recommendations"]],
            ["Primary care provider", "Eye care professional", "Registered dietitian", "Dentist"],
        )
        args = save_survey.call_args.args
        self.assertEqual(args[0], 42)
        self.assertEqual(args[1]["fruit_frequency"], 0)

    @patch("app.database.upsert_patient_survey")
    def test_care_plan_orders_matching_specialists_and_explains_each(self, save_survey):
        self.set_patient_session(42)
        payload = valid_survey()
        payload.update(
            vision_severe="Yes", slow_foot_sore="Yes", kidney_dx="Yes",
            walking_serious="Yes", walk_quartermile="very", balance_unsteady="Yes",
            hearing_status="Moderate trouble", toothloss="1-5", dental_recency="never",
        )
        response = self.client.post("/api/patients/42/survey", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        cards = response.get_json()["recommendations"]
        self.assertEqual(
            [card["specialist"] for card in cards],
            ["Primary care provider", "Podiatrist", "Eye care professional",
             "Nephrologist", "Physical therapist", "Audiologist", "Dentist",
             "Registered dietitian"],
        )
        self.assertTrue(all(card["why"] and card["role"] and card["next_step"] for card in cards))
        self.assertTrue(all(card["discussion_level"] for card in cards))
        self.assertTrue(any(card.get("model_context") for card in cards))
        self.assertNotIn("probability", response.get_json()["recommendations"][0])
        save_survey.assert_called_once()

    @patch("app.database.upsert_patient_survey")
    def test_unknown_answers_are_rejected_before_save(self, save_survey):
        self.set_patient_session(42)
        payload = valid_survey()
        for field in ("vision_severe", "hearing_status", "kidney_dx", "slow_foot_sore",
                      "walking_serious", "walk_quartermile", "balance_unsteady",
                      "toothloss", "dental_recency"):
            payload[field] = "Not sure"
        response = self.client.post("/api/patients/42/survey", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("vision_severe", response.get_json()["errors"])
        save_survey.assert_not_called()

    @patch("app.database.create_patient")
    def test_unsupported_intake_is_not_saved(self, create_patient):
        for field, value in [("date_of_birth", "1900-01-01"), ("sex_at_birth", "Intersex")]:
            with self.subTest(field=field):
                payload = {**valid_intake(), field: value}
                response = self.client.post("/api/patients", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.get_json()["errors"])
        create_patient.assert_not_called()

    @patch("app.database.upsert_patient_survey")
    def test_survey_rejects_other_patient_id(self, save_survey):
        self.set_patient_session(41)
        response = self.client.post("/api/patients/42/survey", json=valid_survey())
        self.assertEqual(response.status_code, 403)
        self.context.assert_not_called()
        save_survey.assert_not_called()

    @patch("app.database.get_saved_survey", return_value=None)
    def test_saved_results_are_session_protected(self, _saved):
        self.assertEqual(self.client.get("/api/my/results").status_code, 401)
        self.set_patient_session(42)
        self.assertEqual(self.client.get("/api/my/results").status_code, 404)

    @patch("app.recover_patient", return_value=None)
    def test_recover_does_not_grant_access_when_code_is_invalid(self, _recover):
        response = self.client.post("/api/results/recover", json={
            "first_name": "Jane", "last_name": "Doe", "email_address": "jane@example.com",
            "phone_number": "5550100", "recovery_code": "incorrect",
        })
        self.assertEqual(response.status_code, 403)
        with self.client.session_transaction() as session:
            self.assertNotIn("patient_id", session)

    @patch("app.database.get_saved_survey", return_value=validate_survey(valid_survey()))
    @patch("app.recover_patient", return_value=42)
    def test_recovery_unlocks_saved_results(self, recover, saved):
        response = self.client.post("/api/results/recover", json={
            "first_name": "Jane", "last_name": "Doe",
            "email_address": "jane@example.com",
            "phone_number": "5550100", "recovery_code": "valid",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["patient_id"], "42")
        self.assertTrue(response.get_json()["recommendations"])
        with self.client.session_transaction() as session:
            self.assertEqual(session["patient_id"], 42)
        self.assertEqual(self.client.get("/api/my/results").status_code, 200)

    @patch("app.issue_code", return_value="private-result-code")
    @patch("app.database.get_saved_survey", return_value=validate_survey(valid_survey()))
    def test_existing_browser_can_generate_recovery_code(self, saved, issue):
        self.assertEqual(self.client.post("/api/my/recovery-code").status_code, 401)
        self.set_patient_session(42)
        response = self.client.post("/api/my/recovery-code")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["recovery_code"], "private-result-code")
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    @patch("app.database.get_saved_survey", return_value=None)
    @patch("app.recover_patient", return_value=42)
    def test_recovery_does_not_open_incomplete_survey(self, _recover, _saved):
        response = self.client.post("/api/results/recover", json={"recovery_code": "test"})
        self.assertEqual(response.status_code, 404)

    @patch("app.database.update_demographics")
    @patch("app.database.get_saved_survey", return_value=None)
    def test_page_two_edit_updates_existing_patient(self, _survey, update):
        self.set_patient_session(42)
        payload = {
            "date_of_birth": "1980-01-02", "sex_at_birth": "Female",
            "race_ethnicity": ["Asian", "White"],
        }
        response = self.client.put("/api/my/demographics", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["updated"])
        self.assertEqual(response.get_json()["results"], None)
        update.assert_called_once()
        self.assertEqual(update.call_args.args[0], 42)

    @patch("app.database.update_demographics")
    def test_page_two_edit_rejects_unauthorized_and_invalid(self, update):
        valid = {"date_of_birth": "1980-01-02", "sex_at_birth": "Female",
                 "race_ethnicity": ["White"]}
        self.assertEqual(self.client.put("/api/my/demographics", json=valid).status_code, 401)
        self.set_patient_session(42)
        self.assertEqual(self.client.put("/api/my/demographics",
                                         json={**valid, "sex_at_birth": "?"}).status_code, 400)
        update.assert_not_called()

    @patch("app.database.get_saved_intake")
    @patch("app.database.update_saved_intake")
    @patch("app.database.list_medical_conditions", return_value=["Diabetes"])
    def test_review_updates_same_patient_not_new_record(self, _catalog, update, saved):
        original = valid_intake()
        saved.return_value = {**original, "first_name": "Original",
                              "last_name": "Person", "email_address": "original@example.com",
                              "phone_number": "5551234567"}
        self.set_patient_session(42)
        payload = valid_intake()
        payload["first_name"] = "Malicious edit"
        payload["last_name"] = "Wrong"
        response = self.client.put("/api/my/intake", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["patient_id"], "42")
        update.assert_called_once()
        self.assertEqual(update.call_args.args[0], 42)
        self.assertEqual(update.call_args.args[1]["first_name"], "Original")
        self.assertEqual(update.call_args.args[1]["last_name"], "Person")

    @patch("app.database.update_saved_intake")
    def test_review_intake_is_protected_without_session(self, update):
        self.assertEqual(self.client.get("/api/my/intake").status_code, 401)
        self.assertEqual(self.client.get("/api/my/survey").status_code, 401)
        self.assertEqual(self.client.get("/api/my/nearby-doctors").status_code, 401)
        self.assertEqual(self.client.put("/api/my/intake", json=valid_intake()).status_code, 401)
        update.assert_not_called()

    @patch("app.nearest_by_specialty", return_value={
        "status": "ok", "source": "preferred",
        "specialties": {"Endocrinologist": []},
    })
    @patch("app._saved_results", return_value={
        "recommendations": [{"specialist": "Endocrinologist"}],
    })
    def test_doctors_endpoint_uses_authenticated_recommendations(self, saved, nearest):
        self.set_patient_session(42)
        response = self.client.get("/api/my/nearby-doctors")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")
        nearest.assert_called_once_with(42, [{"specialist": "Endocrinologist"}])

    @patch("app.database.set_preferred_search_zip")
    @patch("app.nearest_by_specialty", return_value={
        "status": "ok", "source": "preferred", "specialties": {
            "Endocrinologist": [{"doctor_id": 3, "distance_miles": 0.8}],
        },
    })
    @patch("app._saved_results", return_value={
        "recommendations": [{"specialist": "Endocrinologist"}],
    })
    @patch("geocoding._census", return_value=GeoResult(
        40.748, -73.99, "census", "zcta_center_approximate", True))
    def test_zip_search_returns_nearest_results_without_paid_key(
        self, census, saved, nearest, update,
    ):
        self.set_patient_session(42)
        response = self.client.post("/api/my/doctor-search-location", json={
            "zip_code": "10001", "consent": True,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["location"]["zip_code"], "10001")
        self.assertEqual(response.get_json()["nearby"]["specialties"]["Endocrinologist"][0]["doctor_id"], 3)
        census.assert_called_once_with("10001", "", allow_area=True)
        update.assert_called_once()
        self.assertEqual(update.call_args.args[0:2], (42, "10001"))
        nearest.assert_called_once_with(42, [{"specialist": "Endocrinologist"}])

    @patch("app.database.set_preferred_search_zip")
    @patch("geocoding._census")
    def test_zip_search_requires_signed_session_and_opt_in(self, census, update):
        self.assertEqual(self.client.post("/api/my/doctor-search-location",
                         json={"zip_code": "10001", "consent": True}).status_code, 401)
        self.set_patient_session(42)
        self.assertEqual(self.client.post("/api/my/doctor-search-location",
                         json={"zip_code": "10001"}).status_code, 400)
        self.assertEqual(self.client.post("/api/my/doctor-search-location",
                         json={"zip_code": "bad", "consent": True}).status_code, 400)
        census.assert_not_called()
        update.assert_not_called()

    def test_invalid_json_returns_field_errors(self):
        response = self.client.post("/api/patients", json={})
        self.assertEqual(response.status_code, 400)
        self.assertIn("first_name", response.get_json()["errors"])


if __name__ == "__main__":
    unittest.main()
