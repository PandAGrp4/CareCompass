"""Fit the paper-level research clustering model.

No CareCompass user rows are read or used. Diagnosis date / age at diagnosis is
not a model feature.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from statistics import median

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from research_model_common import (
    AGE_RANGE,
    BMI_RANGE,
    FEATURE_WEIGHTS,
    MISSING_OVERLAP_PENALTY,
    RACE_CATEGORIES,
    canonical_comorbidities,
    canonical_condition,
    canonical_severity,
    distance,
    merge_race_evidence,
    merge_sex_evidence,
    numeric_center,
    profile_feature_count,
    sex_fraction_from_json,
    study_quality_weight,
)

MODEL_FAMILY = "Missing-aware Gower distance + weighted k-medoids"
MODEL_NAME = "research_demographic_specialist_model"
MIN_FEATURE_FAMILIES = 2  # condition plus at least one current demographic/clinical feature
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
            SELECT *
            FROM case_study_demographic_profiles
            ORDER BY case_study_id
        """)
        demographic_profiles = {
            row["case_study_id"]: dict(row) for row in cur.fetchall()
        }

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

    return studies, patient_rows, demographic_profiles, specialists


def _median_or_none(values):
    clean = [float(v) for v in values if v is not None]
    return median(clean) if clean else None


def _clean_bmi(value):
    try:
        value = float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
    return value if value is not None and 10 <= value <= 80 else None


def _demographic_age(profile):
    if not profile:
        return None
    return numeric_center(profile, "mean_age", "mean_age", "age_min", "age_max")


def _merge_comorbidities(demographic, rows):
    values = []
    if demographic:
        values.append(demographic.get("comorbidities"))
    for row in rows:
        values.extend((row.get("comorbidity"), row.get("comorbidities")))
    return canonical_comorbidities(*values)


def _merge_severity(demographic, rows):
    if demographic:
        severity = canonical_severity(demographic.get("severity_markers"))
        if severity is not None:
            return severity

    row_stages = [row.get("disease_stage") for row in rows if row.get("disease_stage")]
    return canonical_severity(row_stages)


def build_profiles(studies, patient_rows, demographic_profiles, specialist_map):
    profiles = []
    excluded = []

    for case_id, study in studies.items():
        rows = patient_rows.get(case_id, [])
        demographic = demographic_profiles.get(case_id)
        if not rows and not demographic:
            excluded.append({"case_study_id": case_id, "reason": "no_profile_data"})
            continue

        diabetes_values = [
            row.get("diabetes_type") for row in rows if row.get("diabetes_type")
        ]
        condition = canonical_condition(
            title=study.get("study_name"),
            subtype=study.get("condition_subtype") or study.get("condition_name"),
            diabetes_values=diabetes_values,
        )

        # Prefer the clean, full-text demographic profile when it has a value.
        age = _demographic_age(demographic)
        if age is None:
            ages = []
            for row in rows:
                candidate = numeric_center(
                    row, "mean_age", "median_age", "age_min", "age_max"
                )
                if candidate is not None and 0 <= candidate <= 100:
                    ages.append(candidate)
            age = _median_or_none(ages)
        if age is not None and not 0 <= age <= 100:
            age = None

        title_text = (study.get("study_name") or "").casefold()
        if "gestational" in title_text or "prediabet" in title_text or "pre-diabet" in title_text:
            excluded.append({
                "case_study_id": case_id,
                "reason": "outside_supported_diabetes_population",
            })
            continue

        upper_age_candidates = []
        if demographic and demographic.get("age_max") is not None:
            try:
                upper_age_candidates.append(float(demographic["age_max"]))
            except (TypeError, ValueError):
                pass
        for row in rows:
            if row.get("age_max") is not None:
                try:
                    upper_age_candidates.append(float(row["age_max"]))
                except (TypeError, ValueError):
                    pass
        maximum_reported_age = max(upper_age_candidates) if upper_age_candidates else None
        pediatric_title = bool(re.search(r"\bchild|adolesc|pediatric|paediatric|youth\b", title_text))
        pediatric_only = (
            (age is not None and age < 18 and (maximum_reported_age is None or maximum_reported_age < 20))
            or (pediatric_title and (age is None or age < 20))
        )
        if pediatric_only:
            excluded.append({
                "case_study_id": case_id,
                "reason": "pediatric_only_population_outside_intake_scope",
            })
            continue

        bmi = _clean_bmi(demographic.get("mean_bmi") if demographic else None)

        merged_rows = list(rows)
        if demographic:
            # The shared sex/race merging functions understand these keys.
            merged_rows.append({
                "sex_distribution": demographic.get("sex_distribution"),
                "race_ethnicity_distribution": demographic.get(
                    "race_ethnicity_distribution"
                ),
            })

        male_fraction = merge_sex_evidence(merged_rows)
        race_distribution = merge_race_evidence(merged_rows)
        comorbidity_set = _merge_comorbidities(demographic, rows)
        severity_level = _merge_severity(demographic, rows)

        features = {
            "condition_group": condition,
            "age_years": age,
            "bmi": bmi,
            "male_fraction": male_fraction,
            "race_distribution": race_distribution,
            "comorbidity_set": comorbidity_set,
            "severity_level": severity_level,
        }

        feature_count = profile_feature_count(features)
        if feature_count < MIN_FEATURE_FAMILIES:
            excluded.append({
                "case_study_id": case_id,
                "reason": "insufficient_feature_overlap",
                "feature_count": feature_count,
            })
            continue

        sample_size = (
            demographic.get("sample_size") if demographic else None
        ) or study.get("total_sample_size")
        quality_weight = study_quality_weight(
            study.get("verification_status"),
            sample_size,
        )

        profiles.append({
            "case_study_id": case_id,
            "study_code": study.get("study_code"),
            "pmid": study.get("pmid"),
            "doi": study.get("doi"),
            "title": study.get("study_name"),
            "publication_year": study.get("publication_year"),
            "verification_status": study.get("verification_status"),
            "sample_size": sample_size,
            "quality_weight": quality_weight,
            "demographic_source_kind": demographic.get("source_kind") if demographic else None,
            "features": features,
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
        cluster = min(
            range(len(medoids)),
            key=lambda c: (matrix[i][medoids[c]], c),
        )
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
    by_cluster = {
        c: [i for i, assignment in enumerate(assignments) if assignment == c]
        for c in cluster_ids
    }

    values = []
    value_weights = []
    for i, own in enumerate(assignments):
        own_members = [j for j in by_cluster[own] if j != i]
        if not own_members:
            score = 0.0
        else:
            own_weight = sum(weights[j] for j in own_members)
            a = (
                sum(matrix[i][j] * weights[j] for j in own_members) / own_weight
                if own_weight else 0.0
            )
            other_means = []
            for cluster_id in cluster_ids:
                if cluster_id == own or not by_cluster[cluster_id]:
                    continue
                members = by_cluster[cluster_id]
                member_weight = sum(weights[j] for j in members)
                if member_weight:
                    other_means.append(
                        sum(matrix[i][j] * weights[j] for j in members)
                        / member_weight
                    )
            b = min(other_means) if other_means else 0.0
            denom = max(a, b)
            score = (b - a) / denom if denom > 0 else 0.0

        values.append(score)
        value_weights.append(weights[i])

    total_weight = sum(value_weights)
    return (
        sum(v * w for v, w in zip(values, value_weights)) / total_weight
        if total_weight else 0.0
    )


def fit_candidate(matrix, profiles, k):
    best = None
    for restart in range(RESTARTS):
        medoids = initial_medoids(matrix, k, restart)
        medoids, assignments, cost = improve_medoids(
            matrix, profiles, medoids
        )
        sizes = Counter(assignments)
        score = silhouette(
            matrix,
            assignments,
            [profile["quality_weight"] for profile in profiles],
        )
        result = {
            "k": k,
            "medoids": medoids,
            "assignments": assignments,
            "cost": cost,
            "silhouette": score,
            "cluster_sizes": [sizes[i] for i in range(k)],
        }
        if best is None or (
            result["cost"], -result["silhouette"]
        ) < (
            best["cost"], -best["silhouette"]
        ):
            best = result
    return best


def select_model(matrix, profiles):
    upper = min(K_MAX, max(K_MIN, len(profiles) // 8))
    candidates = []
    min_cluster_size = max(5, round(len(profiles) * 0.04))

    for k in range(K_MIN, upper + 1):
        result = fit_candidate(matrix, profiles, k)
        result["minimum_cluster_size_required"] = min_cluster_size
        result["valid_cluster_sizes"] = (
            min(result["cluster_sizes"]) >= min_cluster_size
        )
        candidates.append(result)

    valid = [candidate for candidate in candidates if candidate["valid_cluster_sizes"]]
    pool = valid or candidates
    selected = max(pool, key=lambda candidate: (
        candidate["silhouette"], -candidate["k"]
    ))
    return selected, candidates


def average_race(profiles):
    vectors = [
        profile["features"]["race_distribution"]
        for profile in profiles
        if profile["features"]["race_distribution"]
    ]
    if not vectors:
        return None

    result = {
        category: sum(vector[category] for vector in vectors) / len(vectors)
        for category in RACE_CATEGORIES
    }
    total = sum(result.values())
    return (
        {category: round(result[category] / total, 4) for category in RACE_CATEGORIES}
        if total else None
    )


def summarize_clusters(profiles, selected):
    clusters = []
    assignments = selected["assignments"]

    for cluster_id, medoid_idx in enumerate(selected["medoids"]):
        members = [
            profile for i, profile in enumerate(profiles)
            if assignments[i] == cluster_id
        ]

        condition_counts = Counter(
            profile["features"]["condition_group"] for profile in members
        )
        status_counts = Counter(
            profile["verification_status"] or "unknown" for profile in members
        )
        ages = [
            profile["features"]["age_years"] for profile in members
            if profile["features"]["age_years"] is not None
        ]
        bmis = [
            profile["features"]["bmi"] for profile in members
            if profile["features"]["bmi"] is not None
        ]
        sex = [
            profile["features"]["male_fraction"] for profile in members
            if profile["features"]["male_fraction"] is not None
        ]
        severities = [
            profile["features"]["severity_level"] for profile in members
            if profile["features"]["severity_level"] is not None
        ]

        comorbidity_counts = Counter()
        comorbidity_coverage = 0
        for profile in members:
            values = profile["features"]["comorbidity_set"]
            if values:
                comorbidity_coverage += 1
                comorbidity_counts.update(values)

        support = defaultdict(lambda: {
            "study_count": 0,
            "weighted_support": 0.0,
        })
        cluster_weight = sum(profile["quality_weight"] for profile in members)
        for profile in members:
            for specialist in profile["specialists"]:
                row = support[specialist["specialist_name"]]
                row["study_count"] += 1
                row["weighted_support"] += profile["quality_weight"]

        specialist_support = []
        for name, values in support.items():
            specialist_support.append({
                "specialist": name,
                "study_count": values["study_count"],
                "weighted_support": round(values["weighted_support"], 4),
                "cluster_evidence_share": (
                    round(values["weighted_support"] / cluster_weight, 4)
                    if cluster_weight else 0.0
                ),
            })
        specialist_support.sort(
            key=lambda row: (
                -row["weighted_support"],
                -row["study_count"],
                row["specialist"],
            )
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
            "median_bmi": round(median(bmis), 2) if bmis else None,
            "bmi_coverage": len(bmis),
            "median_male_fraction": round(median(sex), 4) if sex else None,
            "sex_coverage": len(sex),
            "average_race_distribution": average_race(members),
            "race_coverage": sum(
                profile["features"]["race_distribution"] is not None
                for profile in members
            ),
            "top_comorbidities": [
                {"condition": name, "study_count": count}
                for name, count in comorbidity_counts.most_common(8)
            ],
            "comorbidity_coverage": comorbidity_coverage,
            "median_severity_level": (
                round(median(severities), 3) if severities else None
            ),
            "severity_coverage": len(severities),
            "verification_status_counts": dict(sorted(status_counts.items())),
            "specialist_support": specialist_support,
        })

    return clusters


def training_signature(profiles):
    payload = [{
        "case_study_id": profile["case_study_id"],
        "pmid": profile["pmid"],
        "features": profile["features"],
        "specialists": profile["specialists"],
        "verification_status": profile["verification_status"],
    } for profile in profiles]

    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def build_model(connection):
    studies, patient_rows, demographics, specialists = fetch_research(connection)
    profiles, excluded = build_profiles(
        studies,
        patient_rows,
        demographics,
        specialists,
    )
    if len(profiles) < 20:
        raise RuntimeError(
            f"Only {len(profiles)} eligible study profiles; clustering is not credible."
        )

    matrix = distance_matrix(profiles)
    selected, candidates = select_model(matrix, profiles)
    signature = training_signature(profiles)

    assignments = selected["assignments"]
    for idx, profile in enumerate(profiles):
        profile["cluster_id"] = assignments[idx] + 1
        profile["distance_to_medoid"] = round(
            matrix[idx][selected["medoids"][assignments[idx]]],
            6,
        )

    candidate_metrics = [{
        "k": row["k"],
        "weighted_silhouette": round(row["silhouette"], 6),
        "weighted_cost": round(row["cost"], 6),
        "cluster_sizes": row["cluster_sizes"],
        "valid_cluster_sizes": row["valid_cluster_sizes"],
        "minimum_cluster_size_required": row["minimum_cluster_size_required"],
    } for row in candidates]

    feature_coverage = {
        key: sum(
            profile["features"].get(key) is not None for profile in profiles
        )
        for key in FEATURE_WEIGHTS
    }

    source_kind_counts = Counter(
        profile.get("demographic_source_kind") or "legacy_factor_rows"
        for profile in profiles
    )

    model = {
        "schema_version": 2,
        "model_family": MODEL_FAMILY,
        "model_name": MODEL_NAME,
        "model_version": f"research-gower-kmedoids-v2-{signature[:12]}",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_source": {
            "database_tables": [
                "case_studies",
                "case_study_patient_data",
                "case_study_demographic_profiles",
                "case_study_specialists",
                "specialists",
            ],
            "all_case_studies": len(studies),
            "studies_with_patient_rows": len(patient_rows),
            "studies_with_clean_demographic_profiles": len(demographics),
            "eligible_study_profiles": len(profiles),
            "excluded_study_profiles": len(excluded),
            "minimum_feature_families": MIN_FEATURE_FAMILIES,
            "training_signature_sha256": signature,
            "demographic_source_kind_counts": dict(sorted(source_kind_counts.items())),
            "verification_status_counts": dict(sorted(Counter(
                profile["verification_status"] or "unknown"
                for profile in profiles
            ).items())),
        },
        "features": {
            "weights": FEATURE_WEIGHTS,
            "age_range_years": AGE_RANGE,
            "bmi_range": BMI_RANGE,
            "missing_overlap_penalty": MISSING_OVERLAP_PENALTY,
            "race_categories": list(RACE_CATEGORIES),
            "coverage": feature_coverage,
            "diagnosis_timing_policy": (
                "Date of diagnosis, age at diagnosis, and diagnosis-derived duration "
                "are intentionally excluded from clustering and inference."
            ),
            "severity_policy": (
                "Research severity contributes only when reported markers map "
                "unambiguously to one Early/Intermediate/Advanced level; mixed-stage "
                "cohorts remain missing rather than being averaged."
            ),
            "race_ethnicity_policy": (
                "Race/ethnicity is low-weight contextual evidence. During specialist "
                "inference it may improve a research match but may not reduce one."
            ),
            "location_policy": "Geography is not a clinical-need clustering feature.",
        },
        "selected_k": selected["k"],
        "validation": {
            "selection_metric": (
                "quality-weighted silhouette with minimum cluster-size guard"
            ),
            "candidates": candidate_metrics,
            "selected_weighted_silhouette": round(
                selected["silhouette"], 6
            ),
            "selected_weighted_cost": round(selected["cost"], 6),
        },
        "clusters": summarize_clusters(profiles, selected),
        "profiles": profiles,
        "limitations": [
            "Paper cohorts are aggregate evidence, not individual patients.",
            "Similarity scores are not calibrated probabilities of referral need.",
            "Missing study demographics are ignored and penalized rather than imputed.",
            "Specialist labels do not form clusters; they annotate clusters after fitting.",
            "Comorbidities are normalized to broad categories and do not preserve every clinical nuance.",
            "Severity is intentionally omitted for heterogeneous multi-stage cohorts.",
            "Diagnosis timing is intentionally excluded because diagnosis date does not establish disease onset.",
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
            model_id BIGINT NOT NULL
                REFERENCES research_cluster_models(model_id) ON DELETE CASCADE,
            case_study_id BIGINT NOT NULL
                REFERENCES case_studies(case_study_id) ON DELETE CASCADE,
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

        cur.execute(
            "DELETE FROM research_cluster_assignments WHERE model_id=%s",
            (model_id,),
        )
        cur.executemany("""
            INSERT INTO research_cluster_assignments (
                model_id, case_study_id, cluster_id, distance_to_medoid
            )
            VALUES (%s,%s,%s,%s)
        """, [
            (
                model_id,
                profile["case_study_id"],
                profile["cluster_id"],
                profile["distance_to_medoid"],
            )
            for profile in model["profiles"]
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
        "overall_severity_counts": dict(sorted(Counter(
            str(profile["features"]["severity_level"])
            for profile in model["profiles"]
            if profile["features"]["severity_level"] is not None
        ).items())),
        "clusters": [{
            "cluster_id": cluster["cluster_id"],
            "size": cluster["size"],
            "condition_counts": cluster["condition_counts"],
            "median_age_years": cluster["median_age_years"],
            "age_coverage": cluster["age_coverage"],
            "median_bmi": cluster["median_bmi"],
            "bmi_coverage": cluster["bmi_coverage"],
            "median_male_fraction": cluster["median_male_fraction"],
            "sex_coverage": cluster["sex_coverage"],
            "race_coverage": cluster["race_coverage"],
            "top_comorbidities": cluster["top_comorbidities"],
            "comorbidity_coverage": cluster["comorbidity_coverage"],
            "median_severity_level": cluster["median_severity_level"],
            "severity_coverage": cluster["severity_coverage"],
            "top_specialists": cluster["specialist_support"][:5],
            "medoid_pmid": cluster["medoid_pmid"],
            "medoid_title": cluster["medoid_title"],
        } for cluster in model["clusters"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        model, excluded = build_model(connection)
        print(
            "RESEARCH_MODEL_SUMMARY "
            + json.dumps(
                concise_summary(model, excluded),
                default=str,
                ensure_ascii=False,
            ),
            flush=True,
        )

        if args.apply:
            model_id = save_model(connection, model)
            print(
                "RESEARCH_MODEL_SAVED "
                + json.dumps({
                    "model_id": model_id,
                    "model_version": model["model_version"],
                    "selected_k": model["selected_k"],
                    "training_studies": model["training_source"]["eligible_study_profiles"],
                    "weighted_silhouette": model["validation"]["selected_weighted_silhouette"],
                }),
                flush=True,
            )


if __name__ == "__main__":
    main()
