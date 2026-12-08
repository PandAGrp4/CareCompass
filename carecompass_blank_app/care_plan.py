"""Build a care discussion plan from validated, self-reported survey answers."""


def build_care_plan(answers):
    # The list is a discussion order: coordination, reported functional or
    # medical concerns, then hearing and dental follow-up. It does not score urgency.
    plan = [{
        "specialist": "Primary care provider",
        "why": "Start here to review your health history, medications, and survey answers together.",
        "role": "Provides general medical care and coordinates care across specialties.",
        "next_step": "Bring your medication list and recent test results. Ask which visits are appropriate for you.",
    }]

    if answers["vision_severe"] == "Yes":
        plan.append({
            "specialist": "Eye care professional",
            "why": "You reported serious difficulty seeing.",
            "role": "An optometrist or ophthalmologist can check your vision and examine your eye health.",
            "next_step": "Ask about a comprehensive eye exam. Seek immediate medical care for sudden vision loss.",
            "source": "https://www.nei.nih.gov/eye-health-information/healthy-vision/finding-eye-doctor",
        })

    if answers["slow_foot_sore"] == "Yes":
        plan.append({
            "specialist": "Podiatrist",
            "why": "You reported a foot sore or irritation that took more than four weeks to heal.",
            "role": "Examines the feet and helps with wound care, pressure relief, footwear, and prevention.",
            "next_step": "Ask about a foot exam and a prevention plan. If a sore is open now, contact a clinician promptly.",
            "source": "https://www.ihs.gov/diabetes/clinician-resources/soc/foot-care1/",
        })

    if answers["kidney_dx"] == "Yes":
        plan.append({
            "specialist": "Nephrologist",
            "why": "You reported a history of kidney disease.",
            "role": "Reviews kidney function and helps manage kidney-related problems.",
            "next_step": "Ask your primary care provider to review your recent blood and urine results and discuss whether to refer you.",
            "source": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        })

    mobility_reasons = []
    if answers["walking_serious"] == "Yes":
        mobility_reasons.append("serious difficulty walking or climbing stairs")
    if answers["walk_quartermile"] in {"somewhat", "very", "cannot"}:
        mobility_reasons.append("difficulty walking a quarter mile")
    if answers["balance_unsteady"] == "Yes":
        mobility_reasons.append("feeling unsteady")
    if mobility_reasons:
        plan.append({
            "specialist": "Physical therapist",
            "why": f"You reported {', '.join(mobility_reasons)}.",
            "role": "Evaluates movement, walking, and balance and can help you work toward mobility goals.",
            "next_step": "Discuss the cause of your symptoms and whether a physical therapy assessment would help.",
            "source": "https://www.choosept.com/guide/physical-therapy-guide-gait-dysfunctions",
        })

    if answers["hearing_status"] in {"A little trouble", "Moderate trouble", "A lot of trouble", "Deaf"}:
        plan.append({
            "specialist": "Audiologist",
            "why": "You reported hearing difficulty or deafness.",
            "role": "Tests hearing and can help identify hearing support or communication options.",
            "next_step": "Consider a hearing assessment. Seek immediate medical care if the hearing loss was sudden.",
            "source": "https://www.nidcd.nih.gov/health/who-can-i-turn-help-my-hearing-loss",
        })

    tooth_loss = answers["toothloss"] in {"1-5", "6+_not_all", "all"}
    dental_gap = answers["dental_recency"] in {"2-<5_years", "5+_years", "never"}
    if tooth_loss or dental_gap:
        reasons = []
        if tooth_loss:
            reasons.append("tooth loss")
        if dental_gap:
            reasons.append("no dental visit in the past two years")
        plan.append({
            "specialist": "Dentist",
            "why": f"You reported {' and '.join(reasons)}.",
            "role": "Examines your teeth and gums and can discuss preventive care and options for missing teeth.",
            "next_step": "Ask about an oral health exam and a checkup schedule that fits your needs.",
            "source": "https://www.mouthhealthy.org/dental-care/questions-about-going-to-the-dentist",
        })

    return plan
