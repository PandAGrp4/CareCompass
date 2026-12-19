"""Prepare specialist inputs from validated answers. No clustering or ranking."""

from fractions import Fraction

from input_contract import load_contract
from validation import JOINT_FIELDS

CONTRACT = load_contract()
FIELDS = CONTRACT["fields"]
BALANCE_FIELDS = ("balance_vertigo", "balance_blurred_vision", "balance_unsteady", "balance_lightheaded")
DAYS = {"day": 1, "week": 7, "month": 30}
# The training panels include adults with reported diabetes across subtypes.
# Do not automatically include unrelated conditions added to the catalog later.
DIABETES_CONDITIONS = {
    "diabetes", "type 1 diabetes", "type 2 diabetes", "diabetic kidney disease",
}


def _band(field, value):
    if value is None:
        return None
    for band in FIELDS[field]["bands"]:
        upper = band["upper_exclusive"]
        if value >= band["lower_inclusive"] and (upper is None or value < upper):
            return band["value"]
    raise ValueError(f"Unsupported value for {field}")


def _daily(answers, names):
    # Exact fractions avoid misclassifying e.g. 1/week + 6/week at the cutoff.
    total = sum(Fraction(answers[name + "_frequency"]) / DAYS[answers[name + "_period"]]
                for name in names)
    return int(total >= 1)


def derive_measurements(intake, survey):
    """Convert a validated intake snapshot and survey into the 21 codebook fields."""
    age = intake["age_at_intake"]
    duration = age - intake["age_at_diagnosis"]
    bmi = intake["bmi"] if intake["currently_pregnant"] is False else None
    values = {
        "age_band": _band("age_band", age),
        "duration_band": _band("duration_band", duration),
        "bmi_cat": _band("bmi_cat", bmi),
        "sex": intake["sex_at_birth"].lower(),
        "fruit_daily": _daily(survey, ("fruit", "fruit_juice")),
        "veg_daily": _daily(survey, ("leafy_salads", "fried_potatoes", "other_potatoes", "other_vegetables")),
        "balance12": int(any(survey[key] == "Yes" for key in BALANCE_FIELDS)),
        "footjoint30": int(survey["joint_symptom_screen"] == "Yes" and
                           any(survey[key] == "Yes" for key in JOINT_FIELDS)),
    }
    for key, field in FIELDS.items():
        if key in values:
            continue
        answer = survey["hearing_status" if key == "hearing_any" else key]
        if field["encoding"] == "binary":
            answer = field["aliases"].get(answer.lower(), answer)
            answer = field["codes"][answer.capitalize()]
        values[key] = answer
    return values


def _encode(field, value):
    kind = field["encoding"]
    if kind == "binary":
        return {field["output_column"]: value}
    if kind == "ordinal":
        return {field["output_column"]: field["codes"][value]}
    if kind == "one_hot":
        return {item["output_column"]: int(item["value"] == value) for item in field["categories"]}
    if kind == "ordered_steps":
        special = field["special_response"]
        is_special = value == special["value"]
        columns = {special["output_column"]: int(is_special)}
        if not is_special:
            rank = next(item["rank"] for item in field["ordered_categories"] if item["value"] == value)
        for step in field["step_columns"]:
            columns[step["output_column"]] = (
                special["step_fill_value"] if is_special else int(rank >= step["minimum_rank"])
            )
        return columns
    raise ValueError(f"Unknown encoding: {kind}")


def prepare_inputs(intake, survey):
    """Return per-specialist ordered numbers and scaled vectors, or explicit exclusions."""
    prepared, skipped = {}, {}
    result = {"version": CONTRACT["version"], "prepared": prepared, "skipped": skipped}
    # Keep older sessions and other diagnoses on the existing rule-based path.
    if intake["medical_condition"].strip().casefold() not in DIABETES_CONDITIONS:
        reason = "unsupported_condition"
    elif any(intake.get(key) is None for key in ("age_at_intake", "age_at_diagnosis", "currently_pregnant")):
        reason = "incomplete_intake"
    else:
        reason = None
    if reason:
        skipped.update(dict.fromkeys(CONTRACT["specialists"], reason))
        return result

    values = derive_measurements(intake, survey)
    for code, spec in CONTRACT["specialists"].items():
        if "bmi_cat" in spec["input_fields"] and values["bmi_cat"] is None:
            skipped[code] = "pregnancy_bmi_excluded" if intake["currently_pregnant"] else "missing_bmi"
            continue
        columns = {}
        for key in spec["input_fields"]:
            columns.update(_encode(spec["encoding_fields"][key], values[key]))
        order = spec["feature_order"]
        encoded = [columns[name] for name in order]
        scaled = [x * scale for x, scale in zip(encoded, spec["scaling_multipliers"], strict=True)]
        prepared[code] = {"feature_order": order, "encoded": encoded, "scaled": scaled}
    return result
