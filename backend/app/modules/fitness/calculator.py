"""Pure BMR/TDEE and macro target calculations."""

from __future__ import annotations

from typing import Any

ACTIVITY_MULTIPLIERS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}

GOAL_DELTAS = {
    "cut": -450,
    "maintain": 0,
    "bulk": 350,
}


def compute_nutrition_targets(profile: dict[str, Any]) -> dict[str, float | str]:
    """Compute Mifflin-St Jeor BMR, TDEE, required calories, and macro targets."""
    weight = float(profile.get("weight_kg") or 72.0)
    height = float(profile.get("height_cm") or 175.0)
    age = int(profile.get("age") or 28)
    sex = str(profile.get("sex") or "male").lower()

    sex_offset = 5.0 if sex == "male" else (-161.0 if sex == "female" else -78.0)
    bmr = (10.0 * weight) + (6.25 * height) - (5.0 * age) + sex_offset

    activity = str(profile.get("activity_level") or "moderate").lower()
    multiplier = ACTIVITY_MULTIPLIERS.get(activity, 1.55)
    tdee = bmr * multiplier

    goal = str(profile.get("fitness_goal") or "maintain").lower()
    custom_delta = int(profile.get("target_delta_kcal") or 0)
    delta = custom_delta if custom_delta != 0 else GOAL_DELTAS.get(goal, 0)

    required_calories = max(1200.0, round(tdee + delta, 1))
    # Macro split: ~1.8g protein/kg, 25% kcal from fat, remainder carbs
    protein_g = round(weight * 1.8, 1)
    fat_g = round((required_calories * 0.25) / 9.0, 1)
    carbs_g = round(max(0.0, (required_calories - (protein_g * 4.0) - (fat_g * 9.0)) / 4.0), 1)

    return {
        "bmr": round(bmr, 1),
        "tdee": round(tdee, 1),
        "goal": goal,
        "delta_kcal": delta,
        "required_calories": required_calories,
        "protein_target_g": protein_g,
        "fat_target_g": fat_g,
        "carbs_target_g": carbs_g,
    }
