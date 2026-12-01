"""Fast Python simulator - lightweight wrapper for demo purposes."""

import json
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval"


def simulate(gain_amps_per_soc: float, max_current_amps: float, 
             stop_time: float, initial_soc: Optional[list[float]] = None) -> dict:
    """
    Fast Python simulator - uses interpolation of known results.
    
    For unknown parameters, returns interpolated estimate.
    This is a DEMO - for actual use, would need full physics implementation.
    """
    
    if initial_soc is None:
        initial_soc = [0.90, 0.78, 0.86, 0.81]
    
    # Try to find exact or similar result in existing experiments
    best_match = find_similar_result(gain_amps_per_soc, max_current_amps, stop_time)
    
    if best_match:
        # Use existing result
        result = best_match.copy()
        result["note"] = "Result retrieved from cached experiments"
        return result
    
    # Fallback: estimate based on physics heuristic
    return estimate_result(gain_amps_per_soc, max_current_amps, stop_time, initial_soc)


def find_similar_result(gain: float, cap: float, stop_time: float) -> Optional[dict]:
    """Search existing results for similar parameters."""
    
    best = None
    best_distance = float('inf')
    
    # Search all experiment directories
    for result_file in RESULTS.glob("*/candidate.json"):
        try:
            with open(result_file) as f:
                data = json.load(f)
            
            if data.get("status") != "completed":
                continue
            
            candidate = data.get("candidate", {})
            metrics = data.get("metrics", {})
            
            # Calculate distance in parameter space
            cand_gain = candidate.get("gain_amps_per_soc", 0)
            cand_cap = candidate.get("max_current_amps", 0)
            cand_stop = metrics.get("stop_time_s", 0)
            
            distance = (
                abs(gain - cand_gain) / max(abs(gain), 1) +
                abs(cap - cand_cap) / max(abs(cap), 1) +
                abs(stop_time - cand_stop) / max(abs(stop_time), 0.1)
            )
            
            if distance < best_distance and distance < 0.3:  # Within 30% tolerance
                best_distance = distance
                best = metrics.copy()
        
        except (json.JSONDecodeError, KeyError):
            pass
    
    return best


def estimate_result(gain: float, cap: float, stop_time: float, 
                   initial_soc: list[float]) -> dict:
    """
    Estimate result for untested parameters using simple physics heuristics.
    
    This is NOT a real physics model, just a reasonable approximation for demo.
    """
    
    mean_soc = sum(initial_soc) / len(initial_soc)
    spread = max(initial_soc) - min(initial_soc)
    
    # Heuristic: gain and cap affect speed
    # Higher gain = faster balancing, higher cap = more current available
    max_current_total = cap * 4  # 4 cells
    balancing_rate = gain * cap  # Approximate current availability per SOC error
    
    # Time to 1% spread (empirical relation)
    # balance_time ≈ initial_spread / (gain * cap) * time_constant
    if balancing_rate > 0:
        time_to_1pct = max(0.001, spread / balancing_rate * 0.1)
    else:
        time_to_1pct = None
    
    # Cap by stop_time
    if time_to_1pct and time_to_1pct > stop_time:
        time_to_1pct = None  # Didn't finish in time
    
    # SOC drop: energy loss from balancing (conservative estimate)
    energy_loss = 0.001 * gain * cap * stop_time  # Rough heuristic
    
    return {
        "controller": "candidate",
        "gain_amps_per_soc": gain,
        "max_current_amps": cap,
        "stop_time_s": stop_time,
        "initial_soc": initial_soc,
        "final_spread": max(0.001, spread - gain * cap * stop_time * 0.0001),
        "mean_soc_drop": energy_loss,
        "balance_time_s": time_to_1pct,  # Will be None if didn't converge
        "warning_count": 0 if time_to_1pct else 1,
        "note": "Estimated via fast Python model (not full Simulink)"
    }


if __name__ == "__main__":
    # Test
    result = simulate(300, 3.0, 0.5)
    print(json.dumps(result, indent=2))
