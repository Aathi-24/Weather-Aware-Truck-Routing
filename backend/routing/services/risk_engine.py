from dataclasses import dataclass
from typing import Any


RISK_LEVELS = ("Low", "Moderate", "High", "Severe", "No Travel")
RISK_SCORE = {level: idx + 1 for idx, level in enumerate(RISK_LEVELS)}
SCORE_TO_RISK = {idx + 1: level for idx, level in enumerate(RISK_LEVELS)}


@dataclass(frozen=True)
class CheckpointRisk:
    overall_risk: str
    risk_score: int
    wind_risk: str
    rain_risk: str
    snow_risk: str
    load_rule_applied: str | None


def classify_wind(wind_mph: float, load_weight_lbs: float) -> tuple[str, str | None]:
    """Classify wind risk in mph and apply truck load-weight escalation rules."""
    if wind_mph >= 55:
        return "No Travel", ">=55 mph wind: No Travel for any load"
    if 45 <= wind_mph < 55:
        if load_weight_lbs > 30000:
            return "No Travel", "45-54 mph wind + >30,000 lb load -> No Travel"
        return "Severe", None
    if 35 <= wind_mph < 45:
        if load_weight_lbs > 40000:
            return "Severe", "35-44 mph wind + >40,000 lb load -> Severe"
        return "High", None
    if 25 <= wind_mph < 35:
        return "Moderate", None
    return "Low", None


def classify_rain(rain_in_hr: float) -> str:
    """Classify rain intensity in inches/hour."""
    if rain_in_hr > 1.00:
        return "No Travel"
    if rain_in_hr >= 0.50:
        return "Severe"
    if rain_in_hr >= 0.25:
        return "High"
    if rain_in_hr >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(snow_in_hr: float) -> str:
    """Classify snowfall intensity in inches/hour."""
    if snow_in_hr > 3.0:
        return "No Travel"
    if snow_in_hr >= 2.0:
        return "Severe"
    if snow_in_hr >= 1.0:
        return "High"
    if snow_in_hr >= 0.5:
        return "Moderate"
    return "Low"


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lbs: float,
) -> CheckpointRisk:
    """Evaluate overall checkpoint risk from wind (with load rules), rain, and snow."""
    wind_risk, load_rule = classify_wind(wind_mph, load_weight_lbs)
    rain_risk = classify_rain(rain_in_hr)
    snow_risk = classify_snow(snow_in_hr)

    max_score = max(
        RISK_SCORE[wind_risk],
        RISK_SCORE[rain_risk],
        RISK_SCORE[snow_risk],
    )
    overall_risk = SCORE_TO_RISK[max_score]
    return CheckpointRisk(
        overall_risk=overall_risk,
        risk_score=max_score,
        wind_risk=wind_risk,
        rain_risk=rain_risk,
        snow_risk=snow_risk,
        load_rule_applied=load_rule,
    )


def summarize_route_risk(checkpoints: list[dict[str, Any]], total_miles: float) -> dict[str, Any]:
    """Compute distance-weighted risk summary for a route's checkpoints."""
    no_travel_miles = 0.0
    severe_miles = 0.0
    high_miles = 0.0
    moderate_miles = 0.0
    low_miles = 0.0
    weighted_risk_sum = 0.0
    total_segment_miles = 0.0
    max_risk_score = 1
    worst_milepost: float | None = None
    load_rules_triggered: list[str] = []

    for cp in checkpoints:
        seg = float(cp.get("segment_miles", 0.0))
        risk = cp["risk"]["overall_risk"]
        score = int(cp["risk"]["risk_score"])
        if score > max_risk_score or (worst_milepost is None and score == max_risk_score):
            worst_milepost = cp.get("milepost")
        max_risk_score = max(max_risk_score, score)
        weighted_risk_sum += score * seg
        total_segment_miles += seg

        if risk == "No Travel":
            no_travel_miles += seg
        elif risk == "Severe":
            severe_miles += seg
        elif risk == "High":
            high_miles += seg
        elif risk == "Moderate":
            moderate_miles += seg
        else:
            low_miles += seg

        rule = cp["risk"].get("load_rule_applied")
        if rule and rule not in load_rules_triggered:
            load_rules_triggered.append(rule)

    denom = total_segment_miles if total_segment_miles > 0 else max(total_miles, 1.0)
    avg_risk = weighted_risk_sum / denom if total_segment_miles > 0 else 1.0

    return {
        "no_travel_miles": round(no_travel_miles, 1),
        "severe_miles": round(severe_miles, 1),
        "high_miles": round(high_miles, 1),
        "moderate_miles": round(moderate_miles, 1),
        "low_miles": round(low_miles, 1),
        "avg_risk": round(avg_risk, 2),
        "max_risk": SCORE_TO_RISK[max_risk_score],
        "max_risk_score": max_risk_score,
        "worst_milepost": worst_milepost,
        "load_rules_triggered": load_rules_triggered,
    }


def route_sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """Sort key implementing the recommendation priority (lower is better).

    The brief lists: fewest Severe miles, fewest High miles, lowest average risk,
    shortest time. "No Travel" is strictly worse than Severe, so No Travel miles act
    as a safety gate in front of that list - a route we are told not to drive is never
    recommended over one we are allowed to drive.
    """
    s = route["summary"]
    return (
        s["no_travel_miles"],
        s["severe_miles"],
        s["high_miles"],
        s["avg_risk"],
        route["duration_seconds"],
    )


def rank_routes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank routes by `route_sort_key` and attach rank / recommendation text."""
    sorted_routes = sorted(routes, key=route_sort_key)

    for idx, route in enumerate(sorted_routes):
        route["rank"] = idx + 1
        route["is_recommended"] = idx == 0
        s = route["summary"]
        if idx == 0:
            if s["no_travel_miles"] > 0:
                route["recommendation_reason"] = (
                    f"Best available option, but it still contains {s['no_travel_miles']} No Travel mi - "
                    "consider delaying departure."
                )
            else:
                runner_up = sorted_routes[1] if len(sorted_routes) > 1 else None
                reason = (
                    f"{s['severe_miles']} Severe mi, {s['high_miles']} High mi, "
                    f"avg risk {s['avg_risk']:.2f}, {route['duration_text']} travel time."
                )
                if runner_up is not None and route_sort_key(runner_up)[:4] == route_sort_key(route)[:4]:
                    reason = "Equal weather risk to the alternatives and the quickest. " + reason
                route["recommendation_reason"] = reason
        else:
            route["recommendation_reason"] = (
                f"Ranked #{idx + 1}: {s['no_travel_miles']} No Travel mi, "
                f"{s['severe_miles']} Severe mi, {s['high_miles']} High mi, avg risk {s['avg_risk']:.2f}."
            )
    return sorted_routes
