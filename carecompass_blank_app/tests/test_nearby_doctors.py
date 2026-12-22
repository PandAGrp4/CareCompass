"""Location-matching tests: ranking, specialty identity, and safe fallback."""
import unittest
from unittest.mock import patch

from nearby_doctors import distance_miles, nearest_by_specialty, patient_origin


class NearbyDoctorTests(unittest.TestCase):
    def test_haversine_zero_and_known_scale(self):
        self.assertAlmostEqual(distance_miles(40.75, -73.99, 40.75, -73.99), 0)
        self.assertTrue(60 < distance_miles(40.75, -73.99, 41.75, -73.99) < 75)

    @patch("nearby_doctors.patient_origin", return_value={
        "status": "ok", "source": "preferred",
        "latitude": 40.75, "longitude": -73.99,
    })
    @patch("nearby_doctors.database.get_nearby_doctor_rows")
    def test_returns_five_nearest_only_for_matching_specialty(self, fetch, _origin):
        records = []
        for doctor_id in range(1, 8):
            records.append({
                "doctor_id": doctor_id, "doctor_first_name": "Test",
                "doctor_last_name": str(doctor_id), "doctor_title": "MD",
                "specialist_id": 3, "office_business_name": "Office",
                "office_street_address": "1 Test Street",
                "office_city": "New York", "office_state": "NY",
                "office_zip_code": "10001", "website_link": "https://example.org",
                "office_latitude": 40.75 + doctor_id * 0.001,
                "office_longitude": -73.99,
            })
        records.append({**records[0], "doctor_id": 99, "specialist_id": 7,
                        "office_latitude": 40.75, "office_longitude": -73.99})
        fetch.return_value = records
        result = nearest_by_specialty(5, [
            {"specialist": "Endocrinologist"},
            {"specialist": "Dentist"},
            {"specialist": "Physical therapist"},
        ])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["source"], "preferred")
        self.assertEqual(result["distance_type"], "straight_line")
        self.assertEqual(
            [d["doctor_id"] for d in result["specialties"]["Endocrinologist"]],
            [1, 2, 3, 4, 5],
        )
        self.assertEqual(
            [d["doctor_id"] for d in result["specialties"]["Dentist"]], [99],
        )
        self.assertEqual(result["specialties"]["Physical therapist"], [])

    @patch("nearby_doctors.patient_origin", return_value={"status": "consent_required"})
    @patch("nearby_doctors.database.get_nearby_doctor_rows")
    def test_no_lookup_when_address_consent_absent(self, fetch, _origin):
        result = nearest_by_specialty(5, [{"specialist": "Endocrinologist"}])
        self.assertEqual(result["status"], "consent_required")
        fetch.assert_not_called()

    @patch("nearby_doctors.geocode")
    @patch("nearby_doctors.database.get_patient_geocode_status")
    def test_preferred_area_never_silently_falls_back_home(self, saved, geocode):
        saved.return_value = {
            "location_geocoding_consent": True,
            "preferred_search_location": "Unknown Area",
            "preferred_search_latitude": None,
            "preferred_search_longitude": None,
            "latitude": 40.7,
            "longitude": -73.9,
        }
        geocode.return_value = None
        origin = patient_origin(8)
        self.assertEqual(origin["status"], "location_unavailable")
        self.assertEqual(origin["source"], "preferred")
        geocode.assert_called_once_with("Unknown Area", allow_area=True)


if __name__ == "__main__":
    unittest.main()
