"""Test generated controller code in the Python simulator."""

import json
import sys
import traceback
from pathlib import Path
from typing import Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent


def run_controller_simulation(controller_code: str, 
                             initial_soc: Optional[list[float]] = None,
                             max_iterations: int = 100,
                             max_current_amps: float = 3.0) -> dict:
    """
    Test a generated controller function in simulation.
    
    Args:
        controller_code: Python function code (must define balance_controller())
        initial_soc: Initial state of charge [0.0, 1.0] for each cell
        max_iterations: Max simulation steps
        max_current_amps: Max current per cell (A)
    
    Returns:
        dict with metrics: balance_time_s, final_spread, mean_soc_drop, etc.
    """
    
    if initial_soc is None:
        initial_soc = [0.90, 0.78, 0.86, 0.81]  # Typical initial imbalance
    
    if len(initial_soc) != 4:
        return {
            "status": "error",
            "error": f"Expected 4 cells, got {len(initial_soc)}",
            "balance_time_s": None,
            "final_spread": None
        }
    
    # Validate SOC bounds
    for i, soc in enumerate(initial_soc):
        if not (0.0 <= soc <= 1.0):
            return {
                "status": "error",
                "error": f"Cell {i} SOC {soc} out of bounds [0.0, 1.0]",
                "balance_time_s": None,
                "final_spread": None
            }
    
    # Try to execute the controller code
    try:
        # Create namespace for executing controller code
        namespace = {}
        exec(controller_code, namespace)
        
        # Get the balance_controller function
        if "balance_controller" not in namespace:
            return {
                "status": "error",
                "error": "Controller code must define balance_controller() function",
                "balance_time_s": None,
                "final_spread": None
            }
        
        controller_func = namespace["balance_controller"]
        
    except SyntaxError as e:
        return {
            "status": "error",
            "error": f"Syntax error in controller code: {str(e)}",
            "balance_time_s": None,
            "final_spread": None,
            "traceback": traceback.format_exc()
        }
    except Exception as e:
        return {
            "status": "error",
            "error": f"Failed to load controller: {str(e)}",
            "balance_time_s": None,
            "final_spread": None,
            "traceback": traceback.format_exc()
        }
    
    # Simulate balancing loop
    soc = initial_soc.copy()
    balance_time_s = None
    convergence_threshold = 0.025  # 2.5% spread = balanced
    dt = 0.001  # 1 ms time step
    
    metrics = {
        "initial_soc": initial_soc,
        "max_current_amps": max_current_amps,
        "max_iterations": max_iterations,
        "iterations_completed": 0,
        "final_soc": None,
        "final_spread": None,
        "balance_time_s": None,
        "mean_soc_drop": 0.0,
        "peak_current": 0.0,
        "current_violations": 0,
        "status": "success",
        "error": None
    }
    
    total_charge_moved = 0.0  # For energy loss calculation
    
    for iteration in range(max_iterations):
        # Calculate mean SOC
        mean_soc = sum(soc) / len(soc)
        current_spread = max(soc) - min(soc)
        
        # Call controller to get discharge currents
        try:
            discharge_currents = controller_func(
                soc=soc.copy(),
                mean_soc=mean_soc,
                max_current=max_current_amps
            )
            
            if not isinstance(discharge_currents, list) or len(discharge_currents) != 4:
                raise ValueError(f"Controller returned {type(discharge_currents)}, expected list of 4 currents")
        
        except Exception as e:
            return {
                "status": "error",
                "error": f"Controller execution failed at iteration {iteration}: {str(e)}",
                "balance_time_s": balance_time_s,
                "final_spread": current_spread,
                "iterations_completed": iteration,
                "traceback": traceback.format_exc()
            }
        
        # Validate currents
        for i, current in enumerate(discharge_currents):
            if not isinstance(current, (int, float)):
                return {
                    "status": "error",
                    "error": f"Cell {i} current must be number, got {type(current)}",
                    "balance_time_s": balance_time_s,
                    "final_spread": current_spread
                }
            
            if current < 0 or current > max_current_amps:
                metrics["current_violations"] += 1
            
            metrics["peak_current"] = max(metrics["peak_current"], abs(current))
        
        # Update SOC based on discharge (simple model: current decreases charging)
        # Faster physics: 3A max current should visibly change SOC in ~1s
        for i, current in enumerate(discharge_currents):
            soc_change = current * dt * 1.0 / max_current_amps  # 1.0 = 100% SOC per second at max current
            soc[i] -= soc_change
            total_charge_moved += current * dt
        
        # Clamp SOC to valid range
        for i in range(len(soc)):
            if soc[i] < 0.0:
                soc[i] = 0.0
            elif soc[i] > 1.0:
                soc[i] = 1.0
        
        metrics["iterations_completed"] = iteration + 1
        
        # Check convergence AFTER update
        final_spread = max(soc) - min(soc)
        if final_spread < convergence_threshold and balance_time_s is None:
            balance_time_s = iteration * dt
            metrics["balance_time_s"] = balance_time_s
        
        # Stop early if fully balanced
        if balance_time_s is not None and iteration > balance_time_s / dt + 10:
            break
    
    # Final metrics
    final_spread = max(soc) - min(soc)
    final_mean_soc = sum(soc) / len(soc)
    initial_mean_soc = sum(initial_soc) / len(initial_soc)
    
    metrics["final_soc"] = soc
    metrics["final_spread"] = final_spread
    metrics["mean_soc_drop"] = initial_mean_soc - final_mean_soc
    
    # Set balance time if not already set
    if metrics["balance_time_s"] is None:
        metrics["balance_time_s"] = None  # Didn't converge
        metrics["status"] = "incomplete"
    
    return metrics


def test_controller_vs_baseline(controller_code: str, baseline_name: str = "rule") -> dict:
    """
    Compare controller against a baseline (rule, nnls, etc).
    
    Returns:
        dict comparing metrics
    """
    
    # Test the generated controller
    test_result = run_controller_simulation(controller_code)
    
    if test_result["status"] == "error":
        return {
            "status": "error",
            "error": test_result["error"],
            "controller_result": test_result,
            "baseline_result": None,
            "comparison": None
        }
    
    # Try to load baseline result
    baseline_file = ROOT / "eval" / "baseline_comparison_0500" / f"{baseline_name}.json"
    baseline_result = None
    
    if baseline_file.exists():
        try:
            with open(baseline_file) as f:
                baseline_data = json.load(f)
                baseline_result = baseline_data.get("metrics", {})
        except:
            pass
    
    # Create comparison
    comparison = {
        "controller_balance_time": test_result.get("balance_time_s"),
        "controller_spread": test_result.get("final_spread"),
        "controller_soc_drop": test_result.get("mean_soc_drop"),
    }
    
    if baseline_result:
        comparison["baseline_balance_time"] = baseline_result.get("balance_time_s")
        comparison["baseline_spread"] = baseline_result.get("final_spread")
        comparison["baseline_soc_drop"] = baseline_result.get("mean_soc_drop")
        
        # Score improvements
        if comparison["controller_balance_time"] and comparison["baseline_balance_time"]:
            speed_ratio = comparison["baseline_balance_time"] / comparison["controller_balance_time"]
            comparison["speed_improvement"] = f"{speed_ratio:.2f}x"
    
    return {
        "status": "success",
        "controller_result": test_result,
        "baseline_result": baseline_result,
        "comparison": comparison
    }


if __name__ == "__main__":
    # Test with example controller
    example_code = '''def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]:
    """Example proportional controller."""
    output = []
    gain = 300.0
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        current = min(max_current, max(0, gain * soc_error))
        output.append(current)
    return output'''
    
    result = run_controller_simulation(example_code)
    print(json.dumps(result, indent=2, default=str))
