"""Evidence-informed discussion plan with exploratory specialist-cluster context.

The saved K-means models were trained without referral outcomes. A nearest
centroid is NOT a probability, triage rule, or evidence of needing a referral.
Clinical questions and published care guidance determine which discussions
appear. Clusters provide contextual response patterns only.
"""

from care_plan import build_care_plan
from model_inputs import DIABETES_CONDITIONS

ADA_CARE = "https://diabetesjournals.org/care/article/49/Supplement_1/S61/163931"
ADA_EYES = "https://diabetesjournals.org/care/article-lookup/doi/10.2337/dc26-S012"
ADA_FOOT = ADA_EYES

# The physical trainer model is intentionally NOT mapped to physical therapy.
# The specialties are different, and a training cluster cannot justify PT.
SPECIALIST_MODELS = {
    "Primary care provider": "PCP",
    "Eye care professional": "EYE",
    "Podiatrist": "FOOT",
    "Nephrologist": "RENAL",
    "Audiologist": "HEAR",
    "Dentist": "DENT",
    "Registered dietitian": "RD",
    "Endocrinologist": "ENDO",
    "Neurologist": "NEURO",
}


def _card(specialist, why, role, next_step, source):
    return {
        "specialist": specialist,
        "why": why,
        "role": role,
        "next_step": next_step,
        "source": source,
    }


def build_research_informed_care_plan(answers, intake, report):
    """Create a discussion plan, never a diagnosis or a medical-risk ranking.

    A clinician should assess symptoms and individual circumstances. Do not
    use age at diagnosis, time since diagnosis, centroid distance, or cluster
    ID to decide referral or priority. The latter is purely explanatory.
    """
    plan = build_care_plan(answers)
    condition = str(intake.get("medical_condition") or "").strip().casefold()
    if condition not in DIABETES_CONDITIONS:
        # No diabetes-derived preventive assumptions for unrelated conditions.
        return plan

    already = {card["specialist"] for card in plan}

    def add(card):
        if card["specialist"] not in already:
            already.add(card["specialist"])
            plan.append(card)

    add(_card(
        "Eye care professional",
        "Diabetes care generally includes retinal screening even without noticeable vision changes.",
        "An optometrist or ophthalmologist can examine your retina and eye health.",
        "Ask your care team when your next dilated retinal exam is due; timing depends on diabetes type and prior eye findings.",
        ADA_EYES,
    ))
    add(_card(
        "Registered dietitian",
        "Individualized medical nutrition therapy is a recommended part of diabetes care.",
        "Helps personalize eating plans around medication, nutrition, preferences, and daily life.",
        "Ask about an appointment with a registered dietitian who works with people with diabetes.",
        ADA_CARE,
    ))
    add(_card(
        "Dentist",
        "Oral and periodontal assessment is part of comprehensive diabetes care.",
        "Checks teeth and gums and helps prevent or treat dental problems.",
        "Discuss when you should schedule your next dental and gum examination.",
        ADA_CARE,
    ))
    if answers["insulin"] == "Yes":
        add(_card(
            "Endocrinologist",
            "You reported using insulin. An endocrinology discussion may help if treatment is complex or goals are hard to meet; insulin alone does not require a specialist.",
            "Specializes in hormone conditions, including complex diabetes management.",
            "Ask your diabetes clinician whether a specialist consultation would add value to your current care.",
            ADA_CARE,
        ))
    if answers["stroke_dx"] == "Yes":
        add(_card(
            "Neurologist",
            "You reported a history of stroke. Your current team can determine whether neurologic follow-up is appropriate.",
            "Evaluates nervous-system conditions and longer-term effects of stroke.",
            "Review any ongoing or new neurological symptoms with your clinician. New stroke-like symptoms require emergency care.",
            ADA_CARE,
        ))

    # A foot/joint symptom may merit examination, but not an automatic referral.
    joint_symptoms = answers["joint_symptom_screen"] == "Yes" and any(
        answers[key] == "Yes"
        for key in ("right_ankle_symptoms", "left_ankle_symptoms",
                    "right_toe_symptoms", "left_toe_symptoms")
    )
    if joint_symptoms:
        add(_card(
            "Podiatrist",
            "You reported ankle or toe joint symptoms. A clinician can examine your feet and decide whether specialized foot care is appropriate.",
            "Assesses foot and ankle concerns and preventive foot care.",
            "Ask for a foot examination, particularly if pain or skin changes continue.",
            ADA_FOOT,
        ))

    # Strong, self-reported problems control discussion priority. Exploratory
    # centroid agreement never moves an item above a more actionable concern.
    def priority(card):
        name = card["specialist"]
        if name == "Primary care provider":
            return 0
        if name == "Podiatrist" and answers["slow_foot_sore"] == "Yes":
            return 1
        if (name == "Eye care professional" and answers["vision_severe"] == "Yes") or (
            name == "Nephrologist" and answers["kidney_dx"] == "Yes"
        ):
            return 2
        if name == "Neurologist" and answers["stroke_dx"] == "Yes":
            return 3
        if name == "Physical therapist":
            return 5
        if name == "Audiologist" or (
            name == "Dentist" and (
                answers["toothloss"] in {"1-5", "6+_not_all", "all"} or
                answers["dental_recency"] in {"2-<5_years", "5+_years", "never"}
            )
        ) or (name == "Podiatrist" and joint_symptoms):
            return 3
        return 4

    labels = {
        0: "Care coordination",
        1: "Contact a clinician promptly",
        2: "Discuss reported health concern",
        3: "Discuss follow-up",
        4: "Preventive or optional care discussion",
        5: "Mobility and balance follow-up",
    }
    # Stable sort deliberately does not use the cluster index, age-at-diagnosis,
    # demographic attributes, or unconstrained similarity distance.
    plan.sort(key=priority)
    by_code = {row["code"]: row for row in report}
    for card in plan:
        tier = priority(card)
        card["discussion_level"] = labels[tier]
        model_code = SPECIALIST_MODELS.get(card["specialist"])
        if model_code is None:
            continue
        row = by_code.get(model_code)
        if row and row["cluster_id"] is not None:
            card["model_context"] = {
                "cluster_id": row["cluster_id"],
                "specialist_model": row["specialist"],
                "matched_factors": row.get("pattern_matches", []),
                "model_version": row["model_version"],
            }
    return plan
