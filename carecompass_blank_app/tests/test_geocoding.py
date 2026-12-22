"""Offline tests for geocoder fallback, data validation and provider storage rules."""
import os
import unittest
from unittest.mock import patch

import geocoding
from geocoding import GeoResult, geocode, home_address, geocode_intake


class GeocodingTests(unittest.TestCase):
    def setUp(self):
        geocoding._FAILURES.clear()
        geocoding._DISABLED_UNTIL.clear()

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "test-token", "GOOGLE_MAPS_API_KEY": "test-key",
                               "ENABLE_SECONDARY_GEOCODERS": "true"})
    @patch("geocoding._census")
    @patch("geocoding._google")
    @patch("geocoding._mapbox")
    def test_census_primary_falls_back_to_google_then_mapbox(self, mapbox, google, census):
        census.side_effect = TimeoutError("Census temporarily unavailable")
        google.side_effect = TimeoutError("Google temporarily unavailable")
        mapbox.return_value = GeoResult(40.7, -73.9, "mapbox", "address", False)
        result = geocode("123 Main St, New York, NY 10001", "10001")
        self.assertEqual(result.provider, "mapbox")
        self.assertEqual(census.call_count, 1)
        self.assertEqual(google.call_count, 1)
        self.assertEqual(mapbox.call_count, 1)

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "test-token", "GOOGLE_MAPS_API_KEY": "test-key",
                               "ENABLE_SECONDARY_GEOCODERS": "false"})
    @patch("geocoding._census")
    @patch("geocoding._google")
    @patch("geocoding._mapbox")
    def test_census_primary_and_commercial_providers_disabled(self, mapbox, google, census):
        census.return_value = GeoResult(40.7, -73.9, "census", "street_range_approximation", True)
        self.assertEqual(geocode("123 Main St", "10001").provider, "census")
        google.assert_not_called()
        mapbox.assert_not_called()

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "test-token", "GOOGLE_MAPS_API_KEY": "test-key"},
                clear=True)
    @patch("geocoding._census")
    @patch("geocoding._google")
    @patch("geocoding._mapbox")
    def test_commercial_geocoders_disabled_by_default_even_when_keys_exist(
        self, mapbox, google, census,
    ):
        census.return_value = None
        self.assertIsNone(geocode("123 Main St", "10001"))
        census.assert_called_once()
        google.assert_not_called()
        mapbox.assert_not_called()

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "", "GOOGLE_MAPS_API_KEY": ""})
    @patch("geocoding._census")
    def test_census_operates_without_commercial_keys(self, census):
        census.return_value = GeoResult(40.7, -73.9, "census", "street_range_approximation", True)
        self.assertEqual(geocode("123 Main St, New York, NY 10001").provider, "census")

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "token", "MAPBOX_PERMANENT_GEOCODING": "false"})
    @patch("geocoding._get_json")
    def test_mapbox_temporary_result_not_persistable(self, request):
        request.return_value = {"features": [{
            "properties": {"feature_type": "address", "match_code": {"confidence": "exact"},
                           "context": {"postcode": {"name": "10001"}}},
            "geometry": {"coordinates": [-73.9, 40.7]},
        }]}
        match = geocoding._mapbox("123 Main Street, NY 10001", "10001")
        self.assertFalse(match.persistable)
        self.assertEqual(request.call_args.args[1]["permanent"], "false")

    @patch.dict(os.environ, {"MAPBOX_ACCESS_TOKEN": "token", "MAPBOX_PERMANENT_GEOCODING": "true"})
    @patch("geocoding._get_json")
    def test_mapbox_permanent_mode_is_explicit_opt_in(self, request):
        request.return_value = {"features": [{
            "properties": {"feature_type": "address", "match_code": {"confidence": "exact"}},
            "geometry": {"coordinates": [-73.9, 40.7]},
        }]}
        self.assertTrue(geocoding._mapbox("123 Main St", "").persistable)
        self.assertEqual(request.call_args.args[1]["permanent"], "true")

    @patch.dict(os.environ, {"GOOGLE_MAPS_API_KEY": "test-key"})
    @patch("geocoding._get_json")
    def test_google_result_is_not_saved(self, request):
        request.return_value = {"status": "OK", "results": [{
            "types": ["street_address"], "partial_match": False,
            "geometry": {"location": {"lat": 40.7, "lng": -73.9},
                         "location_type": "ROOFTOP"},
            "address_components": [{"types": ["postal_code"], "long_name": "10001"}],
        }]}
        result = geocoding._google("123 Main St", "10001")
        self.assertEqual(result.provider, "google")
        self.assertFalse(result.persistable)

    @patch("geocoding._get_json")
    def test_census_rejects_other_zip(self, request):
        request.return_value = {"result": {"addressMatches": [{
            "addressComponents": {"zip": "10011"},
            "coordinates": {"x": -73.9, "y": 40.7},
        }]}}
        self.assertIsNone(geocoding._census("123 Main St NY", "10001"))

    @patch("geocoding._get_json")
    def test_census_zip_area_center_is_approximate(self, request):
        request.return_value = {"features": [{
            "attributes": {"ZCTA5": "10962", "CENTLAT": "+41.033000", "CENTLON": "-73.975000"},
        }]}
        result = geocoding._census("10962", "", allow_area=True)
        self.assertEqual(result.provider, "census")
        self.assertEqual(result.accuracy, "zcta_center_approximate")
        self.assertEqual(result.latitude, 41.033)
        self.assertTrue(result.persistable)
        self.assertIn("PUMA_TAD_TAZ_UGA_ZCTA", request.call_args.args[0])
        self.assertFalse(request.call_args.args[1]["returnGeometry"] == "true")

    def test_address_uses_no_patient_identity_or_medical_details(self):
        address = home_address({
            "street_number": "123", "street_name": "Main Street", "city": "New York",
            "state": "NY", "zip_code": "10001", "first_name": "TEST",
            "medical_condition": "TEST DIAGNOSIS",
        })
        self.assertEqual(address, "123 Main Street, New York, NY, 10001")
        self.assertNotIn("TEST", address)


if __name__ == "__main__":
    unittest.main()
