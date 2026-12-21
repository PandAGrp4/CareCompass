"""Assign a survey to specialist groups and describe shared response patterns.

The centroids were not trained to predict referral need or clinical outcomes.
Pattern matches below are descriptive ONLY, never risk or probability scores.
"""

from math import dist

from model_inputs import CONTRACT

# The selected columns are direct, reported health behaviors/concerns. Exclude
# age, sex, BMI and age at diagnosis from these descriptive matches. A marker
# is displayed only if the reported value and the matched center agree.
PATTERN_MARKERS = {
    "PCP": [("insulin", 1, "insulin use"), ("hypertension", 1, "high blood pressure")],
    "ENDO": [("insulin", 1, "insulin use")],
    "RD": [("fruit_daily", 0, "fruit less often than daily"),
           ("veg_daily", 0, "vegetables less often than daily")],
    "EYE": [("vision_severe", 1, "reported vision difficulty")],
    "FOOT": [("footjoint30", 1, "ankle or toe symptoms"),
             ("walk_quartermile__step_2", 1, "difficulty walking")],
    "HEAR": [("hearing_any", 1, "reported hearing difficulty")],
    "DENT": [("dental_recency__step_2", 1, "long gap since a dental visit")],
    "NEURO": [("balance12", 1, "balance symptoms"),
              ("stroke_dx", 1, "stroke history")],
    "RENAL": [("hypertension", 1, "high blood pressure"),
              ("kidney_dx", 1, "kidney disease history")],
    "DERM": [("slow_foot_sore", 1, "slow-healing foot problem")],
    "EXER": [("walking_serious", 1, "walking difficulty"),
             ("exercise30", 0, "no reported recent exercise")],
}


def nearest_cluster(scaled, spec):
    # Both sides are already scaled. A tie goes to the first saved center.
    centers = spec["centroids_scaled"]
    index = min(range(len(centers)), key=lambda i: dist(scaled, centers[i]))
    return index + spec["cluster_id_offset"]


def matched_patterns(vector, spec, cluster_id, code):
    """Describe observed answers common in the selected center (not outcomes)."""
    positions = {column: index for index, column in enumerate(spec["feature_order"])}
    center = spec["centroids_scaled"][cluster_id - spec["cluster_id_offset"]]
    matches = []
    for column, observed, label in PATTERN_MARKERS.get(code, ()):
        index = positions.get(column)
        if index is None or vector["encoded"][index] != observed:
            continue
        multiplier = spec["scaling_multipliers"][index]
        if multiplier and abs(center[index] / multiplier - observed) <= 0.45:
            matches.append(label)
    return matches


def cluster_report(inputs):
    """Keep all specialists in the report, including missing input reasons."""
    rows = []
    for code, spec in CONTRACT["specialists"].items():
        vector = inputs["prepared"].get(code)
        cluster_id = nearest_cluster(vector["scaled"], spec) if vector else None
        rows.append({
            "code": code,
            "specialist": spec["name"],
            "model_version": spec["model_version"],
            "cluster_id": cluster_id,
            "cluster_count": len(spec["centroids_scaled"]),
            "reason": None if vector else inputs["skipped"][code],
            "pattern_matches": matched_patterns(vector, spec, cluster_id, code) if vector else [],
        })
    return sorted(rows, key=lambda row: row["specialist"])
