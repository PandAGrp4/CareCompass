"""Fit the paper-level research clustering model. No user rows are read or used."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from statistics import median

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from research_model_common import (
    AGE_RANGE,
    DURATION_RANGE,
    FEATURE_WEIGHTS,
    MISSING_OVERLAP_PENALTY,
    RACE_CATEGORIES,
    canonical_condition,
    distance,
    merge_race_evidence,
    merge_sex_evidence,
    numeric_center,
    profile_feature_count,
    study_quality_weight,
)

MODEL_FAMILY = "Missing-aware Gower distance + weighted k-medoids"
MODEL_NAME = "research_demographic_specialist_model"
MIN_FEATURE_FAMILIES = 2  # condition + at least one demographic/clinical context field
K_MIN = 2
K_MAX = 8
RESTARTS = 8


def fetch_research(connection):
    with connection.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT case_study_id, study_code, study_name, pmid, doi, publication_year,
                   condition_name, condition_subtype, specialist_focus, total_sample_size,
                   verification_status, study_quality, risk_of_bias, directness
            FROM case_studies
            ORDER BY case_study_id
        """)
        studies = {row["case_study_id"]: dict(row) for row in cur.fetchall()}

        cur.execute("""
            SELECT *
            FROM case_study_patient_data
            ORDER BY case_study_id, patient_data_id
        """)
        patient_rows = defaultdict(list)
        for row in cur.fetchall():
            patient_rows[row["case_study_id"]].append(dict(row))

        cur.execute("""
            SELECT css.case_study_id, sp.specialist_id, sp.specialist_name
            FROM case_study_specialists css
            JOIN specialists sp USING (specialist_id)
            ORDER BY css.case_study_id, sp.specialist_id
        """)
        specialists = defaultdict(list)
        for row in cur.fetchall():
            specialists[row["case_study_id"]].append({
                "specialist_id": row["specialist_id"],
                "specialist_name": row["specialist_name"],
            })
    return studies, patient_rows, specialists


def _median_or_none(values):
    clean = [float(v) for v in values if v is not None]
    return median(clean) if clean else None


def build_profiles(studies, patient_rows, specialist_map):
    profiles = []
    excluded = []
    for case_id, study in studies.items():
        rows = patient_rows.get(case_id, [])
        if not rows:
            excluded.append({"case_study_id": case_id, "reason": "no_patient_profile_data"})
            continue

        diabetes_values = [row.get("diabetes_type") for row in rows if row.get("diabetes_type")]
        condition = canonical_condition(
            title=study.get("study_name"),
            subtype=study.get("condition_subtype") or study.get("condition_name"),
            diabetes_values=diabetes_values,
        )

        ages = []
        durations = []
        for row in rows:
            age = numeric_center(row, "mean_age", "median_age", "age_min", "age_max")
            if age is not None and 0 <= age <= 100:
                ages.append(age)
            duration = numeric_center(
                row, "years_since_diagnosis", "years_since_diagnosis", "duration_min", "duration_max"
            )
            if duration is not None and 0 <= duration <= 80:
                durations.append(duration)

        feature_profile = {
            "condition_group": condition,
            "age_years": _median_or_none(ages),
            "male_fraction": merge_sex_evidence(rows),
            "race_distribution": merge_race_evidence(rows),
            "duration_years": _median_or_none(durations),
        }
        feature_count = profile_feature_count(feature_profile)
        if feature_count < MIN_FEATURE_FAMILIES:
            excluded.append({
                "case_study_id": case_id,
                "reason": "insufficient_feature_overlap",
                "feature_count": feature_count,
            })
            continue

        quality_weight = study_quality_weight(
            study.get("verification_status"),
            study.get("total_sample_size"),
        )
        profiles.append({
            "case_study_id": case_id,
            "study_code": study.get("study_code"),
            "pmid": study.get("pmid"),
            "doi": study.get("doi"),
            "title": study.get("study_name"),
            "publication_year": study.get("publication_year"),
            "verification_status": study.get("verification_status"),
            "sample_size": study.get("total_sample_size"),
            "quality_weight": quality_weight,
            "features": feature_profile,
            "specialists": specialist_map.get(case_id, []),
        })
    return profiles, excluded


def distance_matrix(profiles):
    n = len(profiles)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = distance(profiles[i]["features"], profiles[j]["features"])
            matrix[i][j] = matrix[j][i] = d
    return matrix


def initial_medoids(matrix, k, restart):
    n = len(matrix)
    central = sorted(range(n), key=lambda i: (sum(matrix[i]), i))
    window = min(len(central), max(RESTARTS, k * 2))
    first = central[restart % window]
    medoids = [first]
    while len(medoids) < k:
        candidates = [i for i in range(n) if i not in medoids]
        next_idx = max(
            candidates,
            key=lambda i: (min(matrix[i][m] for m in medoids), -i),
        )
        medoids.append(next_idx)
    return sorted(medoids)


def assign(matrix, medoids):
    assignments = []
    for i in range(len(matrix)):
        cluster = min(range(len(medoids)), key=lambda c: (matrix[i][medoids[c]], c))
        assignments.append(cluster)
    return assignments


def improve_medoids(matrix, profiles, medoids, max_iter=100):
    medoids = list(medoids)
    for _ in range(max_iter):
        assignments = assign(matrix, medoids)
        changed = False
        new_medoids = list(medoids)
        for cluster_id in range(len(medoids)):
            members = [i for i, c in enumerate(assignments) if c == cluster_id]
            if not members:
                continue
            best = min(
                members,
                key=lambda candidate: (
                    sum(
                        profiles[j]["quality_weight"] * matrix[candidate][j]
                        for j in members
                    ),
                    candidate,
                ),
            )
            if best != medoids[cluster_id]:
                new_medoids[cluster_id] = best
                changed = True
        medoids = new_medoids
        if not changed:
            break
    assignments = assign(matrix, medoids)
    cost = sum(
        profiles[i]["quality_weight"] * matrix[i][medoids[assignments[i]]]
        for i in range(len(profiles))
    )
    return medoids, assignments, cost


def silhouette(matrix, assignments, weights):
    cluster_ids = sorted(set(assignments))
    by_cluster = {c: [i for i, a in enumerate(assignments) if a == c] for c in cluster_ids}
    values = []
    value_weights = []
    for i, own in enumerate(assignments):
        own_members = [j for j in by_cluster[own] if j != i]
        if not own_members:
            s = 0.0
        else:
            a = sum(matrix[i][j] * weights[j] for j in own_members) / sum(weights[j] for j in own_members)
            other_means = []
            for c in cluster_ids:
                if c == own or not by_cluster[c]:
                    continue
                members = by_cluster[c]
                other_means.append(
                    sum(matrix[i][j] * weights[j] for j in members) / sum(weights[j] for j in members)
                )
            b = min(other_means) if other_means else 0.0
            denom = max(a, b)
            s = (b - a) / denom if denom > 0 else 0.0
        values.append(s)
        value_weights.append(weights[i])
    return sum(v * w for v, w in zip(values, value_weights)) / sum(value_weights)


def fit_candidate(matrix, profiles, k):
    best = None
    for restart in range(RESTARTS):
        medoids = initial_medoids(matrix, k, restart)
        medoids, assignments, cost = improve_medoids(matrix, profiles, medoids)
        sizes = Counter(assignments)
        score = silhouette(matrix, assignments, [p["quality_weight"] for p in profiles])
        result = {
            "k": k,
            "medoids": medoids,
            "assignments": assignments,
            "cost": cost,
            "silhouette": score,
            "cluster_sizes": [sizes[i] for i in range(k)],
        }
        if best is None or (result["cost"], -result["silhouette"]) < (best["cost"], -best["silhouette"]):
            best = result
    return best


def select_model(matrix, profiles):
    upper = min(K_MAX, max(K_MIN, len(profiles) // 8))
    candidates = []
    min_cluster_size = max(5, round(len(profiles) * 0.04))
    for k in range(K_MIN, upper + 1):
        result = fit_candidate(matrix, profiles, k)
        result["minimum_cluster_size_required"] = min_cluster_size
        result["valid_cluster_sizes"] = min(result["cluster_sizes"]) >= min_cluster_size
        candidates.append(result)
    valid = [c for c in candidates if c["valid_cluster_sizes"]]
    pool = valid or candidates
    selected = max(pool, key=lambda c: (c["silhouette"], -c["k"]))
    return selected, candidates


def average_race(profiles):
    vectors = [p["features"]["race_distribution"] for p in profiles if p["features"]["race_distribution"]]
    if not vectors:
        return None
    result = {cat: sum(v[cat] for v in vectors) / len(vectors) for cat in RACE_CATEGORIES}
    total = sum(result.values())
    return {cat: round(result[cat] / total, 4) for cat in RACE_CATEGORIES} if total else None


def summarize_clusters(profiles, selected):
    clusters = []
    assignments = selected["assignments"]
    for cluster_id, medoid_idx in enumerate(selected["medoids"]):
        members = [p for i, p in enumerate(profiles) if assignments[i] == cluster_id]
        condition_counts = Counter(p["features"]["condition_group"] for p in members)
        status_counts = Counter(p["verification_status"] or "unknown" for p in members)
        ages = [p["features"]["age_years"] for p in members if p["features"]["age_years"] is not None]
        durations = [p["features"]["duration_years"] for p in members if p["features"]["duration_years"] is not None]
        sex = [p["features"]["male_fraction"] for p in members if p["features"]["male_fraction"] is not None]

        support = defaultdict(lambda: {"study_count": 0, "weighted_support": 0.0})
        cluster_weight = sum(p["quality_weight"] for p in members)
        for p in members:
            for specialist in p["specialists"]:
                row = support[specialist["specialist_name"]]
                row["study_count"] += 1
                row["weighted_support"] += p["quality_weight"]
        specialist_support = []
        for name, values in support.items():
            specialist_support.append({
                "specialist": name,
                "study_count": values["study_count"],
                "weighted_support": round(values["weighted_support"], 4),
                "cluster_evidence_share": round(values["weighted_support"] / cluster_weight, 4)
                if cluster_weight else 0.0,
            })
        specialist_support.sort(
            key=lambda row: (-row["weighted_support"], -row["study_count"], row["specialist"])
        )

        medoid = profiles[medoid_idx]
        clusters.append({
            "cluster_id": cluster_id + 1,
            "size": len(members),
            "medoid_case_study_id": medoid["case_study_id"],
            "medoid_pmid": medoid["pmid"],
            "medoid_title": medoid["title"],
            "medoid_features": medoid["features"],
            "condition_counts": dict(sorted(condition_counts.items())),
            "median_age_years": round(median(ages), 2) if ages else None,
            "age_coverage": len(ages),
            "median_male_fraction": round(median(sex), 4) if sex else None,
            "sex_coverage": len(sex),
            "average_race_distribution": average_race(members),
            "race_coverage": sum(p["features"]["race_distribution"] is not None for p in members),
            "median_duration_years": round(median(durations), 2) if durations else None,
            "duration_coverage": len(durations),
            "verification_status_counts": dict(sorted(status_counts.items())),
            "specialist_support": specialist_support,
        })
    return clusters


def training_signature(profiles):
    payload = [{
        "case_study_id": p["case_study_id"],
        "pmid": p["pmid"],
        "features": p["features"],
        "specialists": p["specialists"],
        "verification_status": p["verification_status"],
    } for p in profiles]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def build_model(connection):
    studies, patient_rows, specialists = fetch_research(connection)
    profiles, excluded = build_profiles(studies, patient_rows, specialists)
    if len(profiles) < 20:
        raise RuntimeError(f"Only {len(profiles)} eligible study profiles; clustering is not credible.")

    matrix = distance_matrix(profiles)
    selected, candidates = select_model(matrix, profiles)
    signature = training_signature(profiles)
    assignments = selected["assignments"]
    for idx, profile in enumerate(profiles):
        profile["cluster_id"] = assignments[idx] + 1
        profile["distance_to_medoid"] = round(
            matrix[idx][selected["medoids"][assignments[idx]]], 6
        )

    candidate_metrics = [{
        "k": row["k"],
        "weighted_silhouette": round(row["silhouette"], 6),
        "weighted_cost": round(row["cost"], 6),
        "cluster_sizes": row["cluster_sizes"],
        "valid_cluster_sizes": row["valid_cluster_sizes"],
        "minimum_cluster_size_required": row["minimum_cluster_size_required"],
    } for row in candidates]

    feature_coverage = {}
    for key in FEATURE_WEIGHTS:
        feature_coverage[key] = sum(p["features"].get(key) is not None for p in profiles)

    model = {
        "schema_version": 1,
        "model_family": MODEL_FAMILY,
        "model_name": MODEL_NAME,
        "model_version": f"research-gower-kmedoids-v1-{signature[:12]}",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_source": {
            "database_tables": [
                "case_studies",
                "case_study_patient_data",
                "case_study_specialists",
                "specialists",
            ],
            "all_case_studies": len(studies),
            "studies_with_patient_rows": len(patient_rows),
            "eligible_study_profiles": len(profiles),
            "excluded_study_profiles": len(excluded),
            "minimum_feature_families": MIN_FEATURE_FAMILIES,
            "training_signature_sha256": signature,
            "verification_status_counts": dict(sorted(Counter(
                p["verification_status"] or "unknown" for p in profiles
            ).items())),
        },
        "features": {
            "weights": FEATURE_WEIGHTS,
            "age_range_years": AGE_RANGE,
            "duration_range_years": DURATION_RANGE,
            "missing_overlap_penalty": MISSING_OVERLAP_PENALTY,
            "race_categories": list(RACE_CATEGORIES),
            "coverage": feature_coverage,
            "excluded_from_v1": {
                "bmi": "Research extraction does not yet contain standardized BMI for enough papers.",
                "disease_stage": "Too sparse in the paper-level research data.",
                "comorbidities": "Too sparse and inconsistently represented for clustering.",
                "location": "Geography is not treated as a clinical-need feature.",
            },
            "race_ethnicity_policy": (
                "Low-weight contextual evidence match only. It must not be used to suppress "
                "a specialist recommendation supported by clinical evidence."
            ),
        },
        "selected_k": selected["k"],
        "validation": {
            "selection_metric": "weighted silhouette with minimum cluster-size guard",
            "candidates": candidate_metrics,
            "selected_weighted_silhouette": round(selected["silhouette"], 6),
            "selected_weighted_cost": round(selected["cost"], 6),
        },
        "clusters": summarize_clusters(profiles, selected),
        "profiles": profiles,
        "limitations": [
            "Paper cohorts are aggregate evidence, not individual patients.",
            "Research-match scores produced from this model are similarity scores, not calibrated disease or referral probabilities.",
            "Missing study demographics are ignored and penalized rather than statistically imputed.",
            "Specialist labels are not used to form distances or clusters; they annotate clusters after fitting.",
            "Version 1 cannot use BMI, disease stage, or comorbidities reliably because the current paper extraction is too sparse for those fields.",
        ],
    }
    return model, excluded


def ensure_model_tables(cur):
    cur.execute("""
        CREATE TABLE IF NOT EXISTS research_cluster_models (
            model_id BIGSERIAL PRIMARY KEY,
            model_name VARCHAR(120) NOT NULL,
            model_version VARCHAR(160) NOT NULL UNIQUE,
            model_family TEXT NOT NULL,
            trained_at TIMESTAMPTZ NOT NULL,
            selected_k INTEGER NOT NULL,
            training_studies INTEGER NOT NULL,
            weighted_silhouette NUMERIC,
            training_signature_sha256 VARCHAR(64) NOT NULL,
            model_json JSONB NOT NULL,
            active BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS research_cluster_assignments (
            model_id BIGINT NOT NULL REFERENCES research_cluster_models(model_id) ON DELETE CASCADE,
            case_study_id BIGINT NOT NULL REFERENCES case_studies(case_study_id) ON DELETE CASCADE,
            cluster_id INTEGER NOT NULL,
            distance_to_medoid NUMERIC NOT NULL,
            PRIMARY KEY (model_id, case_study_id)
        )
    """)


def save_model(connection, model):
    with connection.cursor() as cur:
        ensure_model_tables(cur)
        cur.execute(
            "UPDATE research_cluster_models SET active = FALSE WHERE model_name = %s",
            (model["model_name"],),
        )
        cur.execute("""
            INSERT INTO research_cluster_models (
                model_name, model_version, model_family, trained_at, selected_k,
                training_studies, weighted_silhouette, training_signature_sha256,
                model_json, active
            )
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE)
            ON CONFLICT (model_version) DO UPDATE SET
                model_json=EXCLUDED.model_json,
                weighted_silhouette=EXCLUDED.weighted_silhouette,
                active=TRUE
            RETURNING model_id
        """, (
            model["model_name"],
            model["model_version"],
            model["model_family"],
            model["trained_at"],
            model["selected_k"],
            model["training_source"]["eligible_study_profiles"],
            model["validation"]["selected_weighted_silhouette"],
            model["training_source"]["training_signature_sha256"],
            Jsonb(model),
        ))
        model_id = cur.fetchone()[0]
        cur.execute("DELETE FROM research_cluster_assignments WHERE model_id=%s", (model_id,))
        cur.executemany("""
            INSERT INTO research_cluster_assignments
                (model_id, case_study_id, cluster_id, distance_to_medoid)
            VALUES (%s,%s,%s,%s)
        """, [
            (model_id, p["case_study_id"], p["cluster_id"], p["distance_to_medoid"])
            for p in model["profiles"]
        ])
    connection.commit()
    return model_id


def concise_summary(model, excluded):
    return {
        "model_version": model["model_version"],
        "eligible_profiles": model["training_source"]["eligible_study_profiles"],
        "excluded_profiles": len(excluded),
        "feature_coverage": model["features"]["coverage"],
        "selected_k": model["selected_k"],
        "weighted_silhouette": model["validation"]["selected_weighted_silhouette"],
        "candidate_models": model["validation"]["candidates"],
        "clusters": [{
            "cluster_id": c["cluster_id"],
            "size": c["size"],
            "condition_counts": c["condition_counts"],
            "median_age_years": c["median_age_years"],
            "age_coverage": c["age_coverage"],
            "median_male_fraction": c["median_male_fraction"],
            "sex_coverage": c["sex_coverage"],
            "race_coverage": c["race_coverage"],
            "median_duration_years": c["median_duration_years"],
            "duration_coverage": c["duration_coverage"],
            "top_specialists": c["specialist_support"][:5],
            "medoid_pmid": c["medoid_pmid"],
            "medoid_title": c["medoid_title"],
        } for c in model["clusters"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        model, excluded = build_model(connection)
        print("RESEARCH_MODEL_SUMMARY " + json.dumps(
            concise_summary(model, excluded), default=str, ensure_ascii=False
        ), flush=True)
        if args.apply:
            model_id = save_model(connection, model)
            print("RESEARCH_MODEL_SAVED " + json.dumps({
                "model_id": model_id,
                "model_version": model["model_version"],
                "selected_k": model["selected_k"],
                "training_studies": model["training_source"]["eligible_study_profiles"],
                "weighted_silhouette": model["validation"]["selected_weighted_silhouette"],
            }), flush=True)


if __name__ == "__main__":
    main()
