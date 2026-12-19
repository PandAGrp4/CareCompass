"""Assign a survey to the nearest saved cluster in each specialist model."""

from math import dist

from model_inputs import CONTRACT


def nearest_cluster(scaled, spec):
    # Both sides are already scaled. A tie goes to the first saved center.
    centers = spec["centroids_scaled"]
    index = min(range(len(centers)), key=lambda i: dist(scaled, centers[i]))
    return index + spec["cluster_id_offset"]


def cluster_report(inputs):
    """Keep all specialists in the report, including those missing required inputs."""
    rows = []
    for code, spec in CONTRACT["specialists"].items():
        vector = inputs["prepared"].get(code)
        rows.append({
            "code": code,
            "specialist": spec["name"],
            "model_version": spec["model_version"],
            "cluster_id": nearest_cluster(vector["scaled"], spec) if vector else None,
            "cluster_count": len(spec["centroids_scaled"]),
            "reason": None if vector else inputs["skipped"][code],
        })
    return sorted(rows, key=lambda row: row["specialist"])
