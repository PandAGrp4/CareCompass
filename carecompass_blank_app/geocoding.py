"""Forward geocoding with Census primary; Google then Mapbox opt-in fallbacks.

Provider results are not all licensed for indefinite retention. Only a
Mapbox permanent-geocoding result or a Census result is persisted; Google's
result is used for this immediate response but not written to PostgreSQL.
No diagnoses, patient names, or survey data leave this module.
"""
from dataclasses import dataclass
import json
import logging
import os
import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOG = logging.getLogger(__name__)
TIMEOUT_SECONDS = 3
# In-process circuit breaker; also works safely with multiple Gunicorn workers.
_FAILURES = {}
_DISABLED_UNTIL = {}


@dataclass(frozen=True)
class GeoResult:
    latitude: float
    longitude: float
    provider: str
    accuracy: str
    persistable: bool

    def as_public_dict(self):
        return {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "provider": self.provider,
            "accuracy": self.accuracy,
            "stored": self.persistable,
        }


def _get_json(url, params):
    # url is one of the hardcoded HTTPS endpoints below (not user-controlled).
    request = Request(url + "?" + urlencode(params), headers={
        "Accept": "application/json",
        "User-Agent": "CareCompass/1.0 (geocoding; contact administrator via app)",
    })
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.load(response)


def _point(lat, lon, provider, accuracy, persistable):
    try:
        latitude, longitude = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return GeoResult(latitude, longitude, provider, accuracy, persistable)


def _mapbox(address, zipcode, allow_area=False):
    token = os.getenv("MAPBOX_ACCESS_TOKEN", "").strip()
    if not token:
        return None
    # Storable Mapbox coordinates require the separately billed permanent mode.
    permanent = os.getenv("MAPBOX_PERMANENT_GEOCODING", "").lower() == "true"
    payload = _get_json("https://api.mapbox.com/search/geocode/v6/forward", {
        "q": address, "access_token": token, "limit": 1,
        "country": "us", "autocomplete": "false",
        "permanent": str(permanent).lower(),
    })
    for feature in payload.get("features", []):
        properties = feature.get("properties") or {}
        permitted = ("address", "street", "postcode", "place", "locality") if allow_area else ("address", "street")
        if properties.get("feature_type") not in permitted:
            continue
        match = properties.get("match_code") or {}
        if match.get("confidence") in ("low", "very_low"):
            continue
        if zipcode:
            context = properties.get("context") or {}
            found_zip = (context.get("postcode") or {}).get("name", "")
            if found_zip and found_zip.split("-")[0] != zipcode[:5]:
                continue
        coords = (feature.get("geometry") or {}).get("coordinates") or []
        if len(coords) >= 2:
            result = _point(coords[1], coords[0], "mapbox",
                            (properties.get("coordinates") or {}).get(
                                "accuracy", "area_approximate" if allow_area else "address"),
                            permanent)
            if result:
                return result
    return None


def _google(address, zipcode, allow_area=False):
    key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not key:
        return None
    payload = _get_json("https://maps.googleapis.com/maps/api/geocode/json", {
        "address": address, "key": key, "region": "us",
    })
    status = payload.get("status")
    if status == "ZERO_RESULTS":
        return None
    if status != "OK":
        raise RuntimeError("Google geocoding request refused or unavailable")
    for match in payload.get("results", []):
        if match.get("partial_match"):
            continue
        types = ("street_address", "premise", "subpremise", "postal_code", "locality") if allow_area else ("street_address", "premise", "subpremise")
        if not any(t in match.get("types", []) for t in types):
            continue
        postal = next((c.get("long_name", "") for c in match.get("address_components", [])
                       if "postal_code" in c.get("types", [])), "")
        if zipcode and postal and zipcode[:5] != postal[:5]:
            continue
        geo = (match.get("geometry") or {})
        loc = geo.get("location") or {}
        result = _point(loc.get("lat"), loc.get("lng"), "google",
                        geo.get("location_type", "address"), False)
        if result:
            return result
    return None


def _census(address, zipcode, allow_area=False):
    # The Census address geocoder needs a street number. For a preferred
    # 5-digit ZIP search use the Census TIGERweb ZCTA's approximate center.
    # ZCTAs approximate ZIP delivery areas; they are not exact addresses.
    if allow_area and re.fullmatch(r"[0-9]{5}", address.strip()):
        payload = _get_json(
            "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
            "PUMA_TAD_TAZ_UGA_ZCTA/MapServer/1/query",
            {
                "where": f"ZCTA5='{address.strip()}'",
                "outFields": "ZCTA5,CENTLAT,CENTLON",
                "returnGeometry": "false",
                "f": "json",
            },
        )
        for feature in payload.get("features", []):
            attrs = feature.get("attributes") or {}
            if attrs.get("ZCTA5") == address.strip():
                result = _point(
                    attrs.get("CENTLAT"), attrs.get("CENTLON"),
                    "census", "zcta_center_approximate", True,
                )
                if result:
                    return result
        return None
    payload = _get_json(
        "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress",
        {"address": address, "benchmark": "Public_AR_Current", "format": "json"},
    )
    for match in (payload.get("result") or {}).get("addressMatches", []):
        components = match.get("addressComponents") or {}
        found_zip = str(components.get("zip") or "")
        if zipcode and found_zip and found_zip[:5] != zipcode[:5]:
            continue
        coords = match.get("coordinates") or {}
        result = _point(coords.get("y"), coords.get("x"), "census",
                        "street_range_approximation", True)
        if result:
            return result
    return None


def geocode(address, zipcode="", allow_area=False):
    """Resolve a complete US address; never silently substitute a ZIP centroid."""
    address = (address or "").strip()
    if not address or len(address) > 256:
        return None
    providers = [("census", _census)]
    # Commercial providers are disabled by default, even if credentials happen
    # to be present. Explicit opt-in is required to enable either fallback.
    if os.getenv("ENABLE_SECONDARY_GEOCODERS", "").strip().lower() == "true":
        providers.extend((("google", _google), ("mapbox", _mapbox)))
    for name, lookup in providers:
        if name == "mapbox" and not os.getenv("MAPBOX_ACCESS_TOKEN"):
            continue
        if name == "google" and not os.getenv("GOOGLE_MAPS_API_KEY"):
            continue
        if monotonic() < _DISABLED_UNTIL.get(name, 0):
            continue
        try:
            result = lookup(address, zipcode, allow_area=allow_area)
        except Exception:
            # A malformed vendor response must not disable the remaining fallbacks.
            # Do not log the address, query URL, token, or raw response body.
            LOG.warning("Geocoding provider %s unavailable", name)
            failures = _FAILURES.get(name, 0) + 1
            _FAILURES[name] = failures
            if failures >= 3:
                _DISABLED_UNTIL[name] = monotonic() + 120
                _FAILURES[name] = 0
            continue
        _FAILURES[name] = 0
        if result:
            return result
    return None


def home_address(data):
    return ", ".join(filter(None, (
        " ".join((data["street_number"], data["street_name"])).strip(),
        data["city"], data["state"], data["zip_code"],
    )))


def geocode_intake(data):
    """Prefer user's optional search location; keep home geocoding independent."""
    home = geocode(home_address(data), data["zip_code"])
    preferred_text = (data.get("preferred_search_location") or "").strip()
    preferred = geocode(preferred_text, allow_area=True) if preferred_text else None
    return {
        "home": home,
        "preferred": preferred,
        "preferred_entered": bool(preferred_text),
    }
