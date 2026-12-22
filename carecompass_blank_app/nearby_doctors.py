"""Nearest matching directory doctors for a patient's selected search location.

These results rank only geographic proximity within our limited directory,
not clinical appropriateness, appointment availability, or insurance coverage.
"""
from math import radians, sin, cos, asin, sqrt
import database
from geocoding import geocode, home_address

SPECIALTY_IDS = {
    "Primary care provider": (1,),
    "Nephrologist": (2,),
    "Endocrinologist": (3,),
    "Eye care professional": (4,),
    "Podiatrist": (5,),
    "Audiologist": (6,),
    "Dentist": (7,),
    "Dermatologist": (8,),
    "Neurologist": (12,),
    "Registered dietitian": (19,),
    # A physical trainer is not a physical therapist. Never conflate them.
}

def distance_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(radians, (float(lat1), float(lon1), float(lat2), float(lon2)))
    a = sin((lat2-lat1)/2)**2 + cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 3958.7613 * 2 * asin(min(1, sqrt(a)))


def patient_origin(patient_id):
    """Preferred area takes precedence; no silent fallback for an invalid area."""
    saved = database.get_patient_geocode_status(patient_id)
    if not saved.get("location_geocoding_consent"):
        return {"status": "consent_required"}
    preferred = (saved.get("preferred_search_location") or "").strip()
    if preferred:
        lat = saved.get("preferred_search_latitude")
        lon = saved.get("preferred_search_longitude")
        if lat is None or lon is None:
            # Mapbox temporary/Google results may be used immediately here,
            # but not written to the database without provider permission.
            result = geocode(preferred, allow_area=True)
            if result is None:
                return {"status": "location_unavailable", "source": "preferred"}
            lat, lon = result.latitude, result.longitude
        source = "preferred"
    else:
        source = "home"
        lat, lon = saved.get("latitude"), saved.get("longitude")
        if lat is None or lon is None:
            intake = database.get_saved_intake(patient_id)
            result = geocode(home_address(intake), intake["zip_code"])
            if result is None and intake.get("zip_code"):
                # An unmatched street address should not suppress a ZIP-area
                # estimate for a patient who explicitly opted into geocoding.
                result = geocode(intake["zip_code"][:5], allow_area=True)
                source = "home_zip_approximate"
            if result is None:
                return {"status": "location_unavailable", "source": "home"}
            lat, lon = result.latitude, result.longitude
            if result.accuracy == "zcta_center_approximate":
                source = "home_zip_approximate"
        if source != "home_zip_approximate":
            source = "home"
    return {"status": "ok", "source": source, "latitude": float(lat), "longitude": float(lon)}


def nearest_by_specialty(patient_id, recommendations, limit=5, origin_override=None):
    # Override is only a local per-request search point; never persisted.
    origin = origin_override if origin_override is not None else patient_origin(patient_id)
    if origin["status"] != "ok":
        return {"status": origin["status"], "source": origin.get("source"), "specialties": {}}
    results = {}
    doctors = database.get_nearby_doctor_rows()
    lat, lon = origin["latitude"], origin["longitude"]
    for card in recommendations:
        name = card["specialist"]
        ids = SPECIALTY_IDS.get(name, ())
        if not ids:
            results[name] = []
            continue
        candidates = []
        for doctor in doctors:
            if doctor["specialist_id"] not in ids:
                continue
            miles = distance_miles(lat, lon, doctor["office_latitude"], doctor["office_longitude"])
            candidates.append((miles, doctor["doctor_id"], doctor))
        candidates.sort(key=lambda item: (item[0], item[1]))
        results[name] = [{
            "doctor_id": doc["doctor_id"],
            "name": " ".join(filter(None, (doc["doctor_first_name"], doc["doctor_last_name"]))),
            "title": doc["doctor_title"],
            "office": doc["office_business_name"],
            "address": ", ".join(filter(None, (
                doc["office_street_address"], doc["office_city"],
                doc["office_state"], doc["office_zip_code"]
            ))),
            "website": doc["website_link"],
            "distance_miles": round(miles, 2),
        } for miles, _, doc in candidates[:limit]]
    return {
        "status": "ok",
        "source": origin["source"],
        "distance_type": "straight_line",
        "specialties": results,
    }
