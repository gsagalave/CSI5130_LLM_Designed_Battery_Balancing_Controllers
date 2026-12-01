"""Shared request and response contract for LLM-proposed controller parameters."""

from __future__ import annotations

import math
from typing import Any


MAX_OUTPUT_TOKENS = 4096
INSTRUCTIONS = (
    "Propose parameters for an experimental four-cell balancing controller. "
    "A cell above the mean state of charge requests a current proportional to "
    "its SOC difference; other cells request zero. The requested current is "
    "capped per cell. Gain units are amperes per unit SOC. "
    "Use the supplied previous numerical results if any. Seek a low final "
    "SOC spread and a quick first crossing of 1% spread while reducing mean "
    "SOC drop and avoiding solver warnings. A null crossing means the "
    "threshold was not reached within the given stop time. Mean SOC drop is "
    "only a proxy, not a measured energy loss. "
    "Return only a JSON object with exactly three keys: "
    '"gain_amps_per_soc" (number from 1 to 1000), '
    '"max_current_amps" (number from 0.1 to 10), '
    'and "explanation" (brief string). '
    "The cap applies to requested current, not measured current. "
    "Do not return code."
)
HISTORY_KEYS = {
    "gain_amps_per_soc",
    "max_current_amps",
    "stop_time_s",
    "final_spread",
    "mean_soc_drop",
    "balance_time_s",
    "warning_count",
}


class ResponseError(ValueError):
    def __init__(self, message: str, response: object):
        super().__init__(message)
        self.response = response


def reject_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def _number(value: object, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number.")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.") from error
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return number


def validate_candidate(value: object) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "gain_amps_per_soc",
        "max_current_amps",
        "explanation",
    }:
        raise ValueError("Candidate must have exactly the requested three fields.")
    explanation = value["explanation"]
    if not isinstance(explanation, str) or not explanation.strip() or len(explanation) > 2000:
        raise ValueError("Candidate explanation must be a nonempty string of at most 2000 characters.")
    return {
        "gain_amps_per_soc": _number(value["gain_amps_per_soc"], "gain_amps_per_soc", 1, 1000),
        "max_current_amps": _number(value["max_current_amps"], "max_current_amps", 0.1, 10),
        "explanation": explanation,
    }


def validate_history(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("History must be a list of at most 100 results.")
    result = []
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != HISTORY_KEYS:
            raise ValueError("Each history item must contain exactly the documented numeric fields.")
        warnings = entry["warning_count"]
        if isinstance(warnings, bool) or not isinstance(warnings, int) or warnings < 0:
            raise ValueError("warning_count must be a nonnegative integer.")
        time = entry["balance_time_s"]
        stop_time = _number(entry["stop_time_s"], "stop_time_s", 0, 0.5)
        if stop_time == 0:
            raise ValueError("stop_time_s must be greater than zero.")
        if time is not None:
            time = _number(time, "balance_time_s", 0, stop_time)
        result.append({
            "gain_amps_per_soc": _number(entry["gain_amps_per_soc"], "gain_amps_per_soc", 1, 1000),
            "max_current_amps": _number(entry["max_current_amps"], "max_current_amps", 0.1, 10),
            "stop_time_s": stop_time,
            "final_spread": _number(entry["final_spread"], "final_spread", 0, 1),
            "mean_soc_drop": _number(entry["mean_soc_drop"], "mean_soc_drop", -1, 1),
            "balance_time_s": time,
            "warning_count": warnings,
        })
    return result
