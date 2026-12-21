"""Inference against the saved research-paper clustering model.

This module does not read user tables. Call score_demographics() with a validated
intake-shaped dictionary when the application is ready to use the research model.
"""

from __future__ import annotations

from collections import defaultdict
from math import log1p

from psycopg.rows import dict_row

from research_model_common import distance, user_profile

MODEL_NAME = "research_demographic_specialist_model"
MAX_PAPERS_PER_SPECIALIST = 8


class ResearchModelNotFound(LookupError):
    pass


def load_active_model(connection):
    with connection.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT model_id, model_version, model_json
            FROM research_cluster_models
            WHERE model_name = %s AND active = TRUE
            ORDER BY created_at DESC, model_id DESC
            LIMIT 1
        """, (MODEL_NAME,))
        row = cur.fetchone()
        if row is None:
            raise ResearchModelNotFound(MODEL_NAME)
        model = row["model_json"]
        model["_model_id"] = row["model_id"]
        model["_model_version"] = row["model_version"]
        return model


def _race_nonnegative_similarity(user, paper):
    """Race/ethnicity may improve context match, but mismatch cannot lower it."""
    full_distance, full_overlap = distance(user, paper, return_overlap=True)
    user_without_race = dict(user)
    paper_without_race = dict(paper)
    user_without_race["race_distribution"] = None
    paper_without_race["race_distribution"] = None
    base_distance, base_overlap = distance(
        user_without_race, paper_without_race, return_overlap=True
    )
    full_similarity = 1.0 - full_distance
    base_similarity = 1.0 - base_distance
    if full_similarity > base_similarity:
        return full_similarity, full_overlap, "race_context_improved_match"
    return base_similarity, base_overlap, "race_not_used_to_reduce_match"


def _cluster_matches(user, model):
    rows = []
    for cluster in model["clusters"]:
        similarity, overlap, race_policy = _race_nonnegative_similarity(
            user, cluster["medoid_features"]
        )
        rows.append({
            "cluster_id": cluster["cluster_id"],
            "similarity": round(similarity, 4),
            "feature_overlap": round(overlap, 4),
            "race_policy": race_policy,
            "size": cluster["size"],
            "condition_counts": cluster["condition_counts"],
            "median_age_years": cluster["median_age_years"],
        })
    rows.sort(key=lambda row: (-row["similarity"], -row["feature_overlap"], row["cluster_id"]))
    return rows


def _specialist_matches(user, model):
    evidence = defaultdict(list)
    total_support = defaultdict(int)

    for paper in model["profiles"]:
        if not paper["specialists"]:
            continue
        similarity, overlap, race_policy = _race_nonnegative_similarity(
            user, paper["features"]
        )
        quality = float(paper.get("quality_weight") or 0.5)
        weighted_match = similarity * quality
        for specialist in paper["specialists"]:
            name = specialist["specialist_name"]
            total_support[name] += 1
            evidence[name].append({
                "case_study_id": paper["case_study_id"],
                "pmid": paper.get("pmid"),
                "title": paper["title"],
                "cluster_id": paper["cluster_id"],
                "verification_status": paper.get("verification_status"),
                "similarity": similarity,
                "feature_overlap": overlap,
                "quality_weight": quality,
                "weighted_match": weighted_match,
                "race_policy": race_policy,
            })

    ranked = []
    for specialist, studies in evidence.items():
        studies.sort(
            key=lambda row: (-row["weighted_match"], -row["feature_overlap"], row["case_study_id"])
        )
        top = studies[:MAX_PAPERS_PER_SPECIALIST]
        quality_total = sum(row["quality_weight"] for row in top)
        match = (
            sum(row["weighted_match"] for row in top) / quality_total
            if quality_total else 0.0
        )
        overlap = (
            sum(row["feature_overlap"] * row["quality_weight"] for row in top) / quality_total
            if quality_total else 0.0
        )
        breadth = min(1.0, log1p(total_support[specialist]) / log1p(12.0))
        ranking_score = match * (0.75 + 0.25 * breadth)

        ranked.append({
            "specialist": specialist,
            "research_match_score": round(100.0 * match, 1),
            "ranking_score": round(100.0 * ranking_score, 1),
            "mean_feature_overlap": round(overlap, 3),
            "supporting_studies_total": total_support[specialist],
            "studies_used_for_score": len(top),
            "evidence_breadth": round(breadth, 3),
            "top_supporting_studies": [{
                "pmid": row["pmid"],
                "title": row["title"],
                "cluster_id": row["cluster_id"],
                "similarity": round(row["similarity"], 3),
                "feature_overlap": round(row["feature_overlap"], 3),
                "verification_status": row["verification_status"],
            } for row in top[:3]],
        })

    ranked.sort(
        key=lambda row: (
            -row["ranking_score"],
            -row["research_match_score"],
            -row["supporting_studies_total"],
            row["specialist"],
        )
    )
    return ranked


def score_demographics(data, model):
    """Score validated demographic/intake data against research-paper profiles.

    The result is evidence similarity, not a probability that a person needs a
    specialist and not a diagnosis.
    """
    profile = user_profile(data)
    clusters = _cluster_matches(profile, model)
    specialists = _specialist_matches(profile, model)
    return {
        "model_version": model.get("model_version") or model.get("_model_version"),
        "model_family": model["model_family"],
        "input_profile": profile,
        "best_cluster_id": clusters[0]["cluster_id"] if clusters else None,
        "cluster_matches": clusters,
        "specialist_matches": specialists,
        "interpretation": (
            "Research-match scores measure similarity to published study cohorts and "
            "the breadth/quality of specialist evidence. They are not calibrated "
            "probabilities, diagnoses, or automatic referral decisions."
        ),
        "race_ethnicity_policy": (
            "Race/ethnicity can improve contextual evidence matching but is never "
            "allowed to lower a specialist research-match score."
        ),
    }
