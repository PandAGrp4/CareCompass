"""Inference from saved centroids and fixed public-use demonstration records."""

import json
from math import dist
from pathlib import Path


APP_DIRECTORY = Path(__file__).resolve().parent
MODEL = json.loads((APP_DIRECTORY / "fitted_model.json").read_text(encoding="utf-8"))
SAMPLE_RECORDS = json.loads(
    (APP_DIRECTORY / "demo_records.json").read_text(encoding="utf-8")
)
PROFILES = {profile["raw_cluster_id"]: profile for profile in MODEL["profiles"]}


def assign_cluster(record):
    """Apply the original scaling and select the nearest saved centroid."""
    preprocessing = MODEL["preprocessing"]
    coordinates = [
        (record[feature] - mean) / scale
        for feature, mean, scale in zip(
            preprocessing["numeric_features"],
            preprocessing["mean"],
            preprocessing["scale"],
            strict=True,
        )
    ]
    coordinates.append(
        preprocessing["sex_encoding"][record["sex_recorded"]]
        * preprocessing["sex_indicator_weight"]
    )
    distances = [dist(coordinates, center) for center in MODEL["centers"]]
    raw_cluster_id = min(range(len(distances)), key=distances.__getitem__)
    profile = PROFILES[raw_cluster_id]
    return {
        **record,
        "raw_cluster_id": raw_cluster_id,
        "segment_id": profile["segment_id"],
        "relative_burden_tier": profile["burden_tier"],
        "profile_label": profile["profile_label"],
        "decision": profile["information_package"],
        "distance_to_center": distances[raw_cluster_id],
    }


def get_cluster_results():
    """Classify the bundled inputs; no database or model fitting is involved."""
    records = [assign_cluster(record) for record in SAMPLE_RECORDS]
    groups = [
        {
            "segment_id": profile["segment_id"],
            "relative_burden_tier": profile["burden_tier"],
            "profile_label": profile["profile_label"],
            "decision": profile["information_package"],
            "count": sum(
                record["segment_id"] == profile["segment_id"] for record in records
            ),
        }
        for profile in MODEL["profiles"]
    ]
    return {
        "model": {
            "family": MODEL["model_family"],
            "clusters": MODEL["selected_k"],
            "source": MODEL["source"],
            "interpretation": MODEL["risk_interpretation"],
        },
        "total_records": len(records),
        "groups": groups,
        "records": records,
    }
