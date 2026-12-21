"""Shared feature engineering and missing-aware distance for the research-paper model."""

from __future__ import annotations

from math import log10
import re
from statistics import median

RACE_CATEGORIES = (
    "white",
    "black",
    "hispanic_latino",
    "asian",
    "indigenous",
    "pacific_islander",
    "other_mixed",
)

FEATURE_WEIGHTS = {
    "condition_group": 0.40,
    "age_years": 0.30,
    "male_fraction": 0.15,
    "race_distribution": 0.10,
    "duration_years": 0.05,
}
TOTAL_FEATURE_WEIGHT = sum(FEATURE_WEIGHTS.values())
AGE_RANGE = 100.0
DURATION_RANGE = 50.0
MISSING_OVERLAP_PENALTY = 0.15


def _text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def canonical_condition(title="", subtype="", diabetes_values=()):
    """Map paper/user diabetes descriptions to a small matching vocabulary."""
    title_text = _text(title).casefold()
    all_text = " ".join([_text(subtype), *(_text(x) for x in diabetes_values)]).casefold()

    # Explicit paper titles are the strongest signal and correct several legacy extraction miscategorizations.
    if re.search(r"\btype\s*1\b|\bt1d\b|\btype\s*i\b", title_text):
        return "type_1"
    if re.search(r"\btype\s*2\b|\bt2d\b|\btype\s*ii\b", title_text):
        return "type_2"

    if "diabetic kidney disease" in all_text or re.search(r"\bdkd\b", all_text):
        return "diabetic_kidney_disease"
    if ("type 1" in all_text and "type 2" in all_text) or "type 1 and type 2" in all_text:
        return "mixed"
    if re.search(r"\btype\s*1\b|\bt1d\b", all_text):
        return "type_1"
    if re.search(r"\btype\s*2\b|\bt2d\b", all_text):
        return "type_2"
    return "diabetes_unspecified"


def condition_distance(left, right):
    if left == right:
        return 0.0
    pair = {left, right}
    if "diabetes_unspecified" in pair:
        return 0.35
    if "mixed" in pair and ({"type_1", "type_2"} & pair):
        return 0.25
    if "diabetic_kidney_disease" in pair:
        other = next(iter(pair - {"diabetic_kidney_disease"}), None)
        return {
            "type_2": 0.40,
            "type_1": 0.50,
            "mixed": 0.30,
        }.get(other, 0.35)
    return 1.0


def canonical_races(label):
    text = _text(label).casefold()
    if not text or text in {
        "all", "all patients", "all participants", "all groups", "all strata",
        "baseline", "cohort ascertainment", "study population",
    }:
        return set()
    categories = set()
    if "white" in text:
        categories.add("white")
    if "black" in text or "african american" in text:
        categories.add("black")
    if "hispanic" in text or "latino" in text or "mexican" in text:
        categories.add("hispanic_latino")
    if "asian" in text:
        categories.add("asian")
    if any(term in text for term in ("american indian", "alaska native", "native american", "indigenous")):
        categories.add("indigenous")
    if "pacific island" in text or "native hawaiian" in text:
        categories.add("pacific_islander")
    if not categories and any(term in text for term in ("other", "mixed", "multiracial")):
        categories.add("other_mixed")
    return categories


def race_distribution_from_json(value):
    if not isinstance(value, dict) or not value:
        return None
    totals = {key: 0.0 for key in RACE_CATEGORIES}
    total_weight = 0.0
    for raw_label, payload in value.items():
        cats = canonical_races(raw_label)
        if not cats:
            continue
        if isinstance(payload, dict):
            weight = payload.get("percent")
            if weight is None:
                weight = payload.get("n")
        else:
            weight = payload
        try:
            weight = float(weight)
        except (TypeError, ValueError):
            weight = 1.0
        if weight < 0:
            continue
        share = weight / len(cats)
        for cat in cats:
            totals[cat] += share
        total_weight += weight
    if total_weight <= 0:
        return None
    vector_sum = sum(totals.values())
    if vector_sum <= 0:
        return None
    return {key: totals[key] / vector_sum for key in RACE_CATEGORIES}


def merge_race_evidence(rows):
    vectors = []
    categorical_mass = {key: 0.0 for key in RACE_CATEGORIES}
    categorical_total = 0.0
    for row in rows:
        vector = race_distribution_from_json(row.get("race_ethnicity_distribution"))
        if vector:
            vectors.append(vector)
        label = row.get("race") or row.get("ethnicity")
        cats = canonical_races(label)
        if cats:
            try:
                weight = float(row.get("percentage_of_study") or 1.0)
            except (TypeError, ValueError):
                weight = 1.0
            for cat in cats:
                categorical_mass[cat] += weight / len(cats)
            categorical_total += weight
    if categorical_total > 0:
        total = sum(categorical_mass.values())
        vectors.append({key: categorical_mass[key] / total for key in RACE_CATEGORIES})
    if not vectors:
        return None
    merged = {key: sum(v[key] for v in vectors) / len(vectors) for key in RACE_CATEGORIES}
    total = sum(merged.values())
    return {key: merged[key] / total for key in RACE_CATEGORIES} if total else None


def sex_fraction_from_json(value):
    if not isinstance(value, dict) or not value:
        return None
    male = female = 0.0
    for raw_label, payload in value.items():
        label = _text(raw_label).casefold()
        if isinstance(payload, dict):
            weight = payload.get("percent")
            if weight is None:
                weight = payload.get("n")
        else:
            weight = payload
        try:
            weight = float(weight)
        except (TypeError, ValueError):
            continue
        if label.startswith("male") or label in {"m", "men"}:
            male += weight
        elif label.startswith("female") or label in {"f", "women"}:
            female += weight
    total = male + female
    return male / total if total > 0 else None


def merge_sex_evidence(rows):
    fractions = []
    male_mass = female_mass = 0.0
    for row in rows:
        fraction = sex_fraction_from_json(row.get("sex_distribution"))
        if fraction is not None:
            fractions.append(fraction)
        label = _text(row.get("sex") or row.get("gender")).casefold()
        try:
            weight = float(row.get("percentage_of_study") or 1.0)
        except (TypeError, ValueError):
            weight = 1.0
        if label in {"male", "m", "men"}:
            male_mass += weight
        elif label in {"female", "f", "women"}:
            female_mass += weight
    if male_mass + female_mass > 0:
        fractions.append(male_mass / (male_mass + female_mass))
    return median(fractions) if fractions else None


def numeric_center(row, mean_key, median_key, min_key, max_key):
    for key in (mean_key, median_key):
        value = row.get(key)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
    low = row.get(min_key)
    high = row.get(max_key)
    try:
        low = float(low) if low is not None else None
    except (TypeError, ValueError):
        low = None
    try:
        high = float(high) if high is not None else None
    except (TypeError, ValueError):
        high = None
    if low is not None and high is not None:
        return (low + high) / 2.0
    return low if low is not None else high


def study_quality_weight(status, sample_size=None):
    base = {
        "fulltext_reverified": 1.00,
        "fulltext_verified": 0.95,
        "fulltext_unstructured": 0.72,
        "metadata_only": 0.50,
        "unverified": 0.40,
    }.get(_text(status).casefold(), 0.50)
    try:
        n = max(0.0, float(sample_size or 0))
    except (TypeError, ValueError):
        n = 0.0
    sample_bonus = min(0.15 * log10(n + 1.0), 0.45)
    return round(base * (1.0 + sample_bonus), 6)


def profile_feature_count(profile):
    return sum(profile.get(key) is not None for key in FEATURE_WEIGHTS)


def distance(profile_a, profile_b, return_overlap=False):
    weighted = 0.0
    used = 0.0

    left = profile_a.get("condition_group")
    right = profile_b.get("condition_group")
    if left is not None and right is not None:
        weight = FEATURE_WEIGHTS["condition_group"]
        weighted += weight * condition_distance(left, right)
        used += weight

    left = profile_a.get("age_years")
    right = profile_b.get("age_years")
    if left is not None and right is not None:
        weight = FEATURE_WEIGHTS["age_years"]
        weighted += weight * min(abs(float(left) - float(right)) / AGE_RANGE, 1.0)
        used += weight

    left = profile_a.get("male_fraction")
    right = profile_b.get("male_fraction")
    if left is not None and right is not None:
        weight = FEATURE_WEIGHTS["male_fraction"]
        weighted += weight * min(abs(float(left) - float(right)), 1.0)
        used += weight

    left = profile_a.get("race_distribution")
    right = profile_b.get("race_distribution")
    if left is not None and right is not None:
        weight = FEATURE_WEIGHTS["race_distribution"]
        l1 = sum(abs(float(left.get(cat, 0.0)) - float(right.get(cat, 0.0))) for cat in RACE_CATEGORIES)
        weighted += weight * min(l1 / 2.0, 1.0)
        used += weight

    left = profile_a.get("duration_years")
    right = profile_b.get("duration_years")
    if left is not None and right is not None:
        weight = FEATURE_WEIGHTS["duration_years"]
        weighted += weight * min(abs(float(left) - float(right)) / DURATION_RANGE, 1.0)
        used += weight

    if used <= 0:
        result = 1.0
        overlap = 0.0
    else:
        overlap = used / TOTAL_FEATURE_WEIGHT
        result = weighted / used + MISSING_OVERLAP_PENALTY * (1.0 - overlap)
        result = min(max(result, 0.0), 1.0)
    return (result, overlap) if return_overlap else result


def user_profile(data):
    """Convert future intake data into the same feature vocabulary without touching the database."""
    age = data.get("age_at_intake")
    duration = None
    if age is not None and data.get("age_at_diagnosis") is not None:
        try:
            duration = max(0.0, float(age) - float(data["age_at_diagnosis"]))
        except (TypeError, ValueError):
            duration = None

    sex = _text(data.get("sex_at_birth")).casefold()
    male_fraction = 1.0 if sex == "male" else 0.0 if sex == "female" else None

    races = data.get("race_ethnicity") or []
    if isinstance(races, str):
        races = [races]
    race_mass = {key: 0.0 for key in RACE_CATEGORIES}
    matched = 0
    for label in races:
        cats = canonical_races(label)
        if not cats:
            continue
        for cat in cats:
            race_mass[cat] += 1.0 / len(cats)
        matched += 1
    race_distribution = None
    if matched:
        total = sum(race_mass.values())
        race_distribution = {key: race_mass[key] / total for key in RACE_CATEGORIES}

    try:
        age = float(age) if age is not None else None
    except (TypeError, ValueError):
        age = None

    return {
        "condition_group": canonical_condition(
            subtype=data.get("medical_condition") or data.get("condition_subtype") or ""
        ),
        "age_years": age,
        "male_fraction": male_fraction,
        "race_distribution": race_distribution,
        "duration_years": duration,
    }
