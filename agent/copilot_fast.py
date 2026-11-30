"""Fast BMS Copilot reasoning layer - uses existing results + LLM chat."""

import json
import os
from pathlib import Path
from typing import Optional

try:
    import anthropic
except ImportError:
    anthropic = None

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval"


def _get_fallback_controller_code(trial_number: int) -> str:
    """Return example controller code when LLM API is unavailable."""
    if trial_number == 1:
        return '''def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]:
    """
    Proportional balancing controller (Trial 1).
    Discharges cells above mean to balance SOC.
    """
    output = []
    gain = 300.0  # A per unit SOC error
    
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        current = min(max_current, max(0, gain * soc_error))
        output.append(current)
    
    return output'''
    
    elif trial_number == 2:
        return '''def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]:
    """
    Exponential proportional controller (Trial 2).
    Uses exponential weighting for faster convergence.
    """
    output = []
    gain = 350.0
    
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        exp_weight = 1.0 + abs(soc_error) * 2.0
        current = min(max_current, max(0, gain * soc_error * exp_weight))
        output.append(current)
    
    return output'''
    
    elif trial_number == 3:
        return '''def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]:
    """
    Adaptive gain controller (Trial 3).
    Dynamically adjusts gain based on overall spread.
    """
    output = []
    soc_range = max(soc) - min(soc)
    base_gain = 300.0
    adaptive_gain = base_gain * (1.0 + 2.0 * soc_range)
    
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        current = min(max_current, max(0, adaptive_gain * soc_error))
        output.append(current)
    
    return output'''
    
    else:
        # Trial 4+: Aggressive with hysteresis
        gain = 400.0 + (trial_number - 1) * 10
        return f'''def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]:
    """
    Aggressive balancing controller (Trial {trial_number}).
    High gain for rapid convergence with selective discharge.
    """
    output = []
    gain = {gain:.1f}
    threshold = 0.02  # Only discharge if error > 2%
    
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        if soc_error > threshold:  # Above mean by significant amount
            current = min(max_current, max(0, gain * soc_error))
        else:
            current = 0
        output.append(current)
    
    return output'''


def load_all_results() -> dict:
    """Load all experiment results for context."""
    results_summary = {
        "rule_based": None,
        "nnls": None,
        "llm_tuned": [],
        "baselines": [],
    }
    
    # Load rule and NNLS baselines
    for name in ["rule", "nnls"]:
        rule_path = RESULTS / "baseline_comparison_0500" / f"{name}.json"
        if rule_path.exists():
            with open(rule_path) as f:
                data = json.load(f)
                if name == "rule":
                    results_summary["rule_based"] = data.get("metrics", {})
                else:
                    results_summary["nnls"] = data.get("metrics", {})
    
    # Load LLM candidates
    for cand_dir in RESULTS.glob("design*/"):
        cand_file = cand_dir / "candidate.json"
        if cand_file.exists():
            with open(cand_file) as f:
                data = json.load(f)
                results_summary["llm_tuned"].append({
                    "name": cand_dir.name,
                    "metrics": data.get("metrics", {}),
                    "parameters": data.get("candidate", {})
                })
    
    return results_summary


def copilot_answer(query: str) -> str:
    """
    Use Claude to answer questions about battery balancing using real data.
    Falls back to rule-based answers if Claude is unavailable.
    """
    
    results = load_all_results()
    
    # Build context from real results
    context = f"""
You are the BMS Copilot, an expert on battery cell balancing controllers.

REAL EXPERIMENTAL RESULTS:
{json.dumps(results, indent=2)}

BASELINE COMPARISON:
- Rule-based controller: Final spread {results.get('rule_based', {}).get('final_spread', '?')}, Balance time {results.get('rule_based', {}).get('balance_time_s', '?')}s
- NNLS optimal controller: Final spread {results.get('nnls', {}).get('final_spread', '?')}, Balance time {results.get('nnls', {}).get('balance_time_s', '?')}s
- LLM-tuned designs: {len(results.get('llm_tuned', []))} candidates tested

Answer the user's question using ONLY the data above. Do not make up numbers.
If data is missing, say so. Be concise (2-3 sentences max).
"""
    
    # Try Claude first
    if anthropic:
        try:
            client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
            message = client.messages.create(
                model="claude-instant-1.3",
                max_tokens=256,
                messages=[
                    {
                        "role": "user",
                        "content": f"{context}\n\nUser question: {query}"
                    }
                ]
            )
            return message.content[0].text
        except Exception as e:
            # Fallback if Claude fails
            return f"[Claude error: {str(e)}. See raw results above.]"
    
    # Fallback: Rule-based Q&A from data
    query_lower = query.lower()
    
    if "why" in query_lower and "rule" in query_lower and "finish" in query_lower:
        rule_time = results.get("rule_based", {}).get("balance_time_s")
        if rule_time is None:
            return f"The rule-based controller never reached 1% spread within the timeout. Likely due to on/off switching oscillation around the threshold."
        return f"Rule-based reached 1% spread in {rule_time}s"
    
    if "best" in query_lower or "better" in query_lower:
        if results.get("llm_tuned"):
            best = min(results["llm_tuned"], 
                      key=lambda x: x["metrics"].get("final_spread", float("inf")))
            return f"Best LLM design: {best['name']} with gain={best['parameters'].get('gain_amps_per_soc')} A/SOC, spread={best['metrics'].get('final_spread', '?')}"
        return "No LLM designs available yet."
    
    if "energy" in query_lower or "loss" in query_lower:
        nnls_drop = results.get("nnls", {}).get("mean_soc_drop", "?")
        rule_drop = results.get("rule_based", {}).get("mean_soc_drop", "?")
        return f"NNLS energy loss: {nnls_drop}, Rule-based: {rule_drop}"
    
    if "how" in query_lower or "speed" in query_lower:
        nnls_time = results.get("nnls", {}).get("balance_time_s", "?")
        rule_time = results.get("rule_based", {}).get("balance_time_s", "?")
        return f"NNLS balances in {nnls_time}s, Rule-based: {rule_time}s"
    
    # Generic: show comparison
    return "Here are the baselines: Rule-based never finishes (oscillation problem). NNLS is optimal but slow. LLM tuning explores trade-offs."


def demo_code_generation() -> str:
    """Generate a sample LLM-designed controller code (for demo purposes)."""
    
    sample_code = '''
def balance_controller(soc: list[float], mean_soc: float, 
                      max_current: float) -> list[float]:
    """
    LLM-designed proportional balancing controller.
    Cells above mean discharge proportionally to their excess.
    """
    gain = 300  # A per unit SOC (tuned by LLM)
    currents = []
    
    for cell_soc in soc:
        soc_error = cell_soc - mean_soc
        if soc_error > 0:  # Above mean: discharge
            requested = gain * soc_error
            current = min(requested, max_current)  # Cap at max
        else:  # Below mean: no action (charge via main circuit)
            current = 0
        currents.append(current)
    
    return currents
'''
    return sample_code


def generate_controller_code_v2(trial_number: int, 
                               previous_results: Optional[dict] = None,
                               strategy: str = "improve") -> str:
    """
    Generate controller code using Claude API (with fallback to examples).
    
    Args:
        trial_number: Iteration number (1, 2, 3, ...)
        previous_results: Results from last iteration to improve on
        strategy: "improve" (adjust params), "explore" (try new algorithm)
    
    Returns:
        Python code string defining balance_controller()
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    
    if api_key and anthropic is not None:
        # Try to use real LLM
        try:
            client = anthropic.Anthropic(api_key=api_key)
            
            # Build prompt based on iteration
            if trial_number == 1:
                prompt = """You are a battery balancing controller designer using LLM.

Design a Python function to balance 4 battery cells.

Constraints:
- Function signature: def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]
- Input soc: State of charge [0.0, 1.0] for each cell
- Input mean_soc: Average SOC across all cells
- Input max_current: Maximum safe current per cell (A)
- Output: Discharge current for each cell (0 to max_current)

Strategy:
- Cells above mean should discharge proportionally
- Cells below mean should not discharge
- Total current should be minimized while balancing
- Use realistic gain values (200-400 A/unit SOC)

Return ONLY the Python code, no explanation. The function must be named balance_controller."""
            else:
                # Use previous results to guide improvement
                prev_time = previous_results.get('balance_time_s', 1.0) if previous_results else 1.0
                prev_spread = previous_results.get('final_spread', 0.1) if previous_results else 0.1
                
                if strategy == "improve":
                    if prev_time > 0.5:
                        strategy_text = "Balance is too slow. Increase gain parameter to discharge faster."
                    elif prev_spread > 0.02:
                        strategy_text = "Spread is high. Use more aggressive proportional control."
                    else:
                        strategy_text = "Current approach is good. Fine-tune gain for small improvements."
                else:
                    strategy_text = "Try a different algorithm: exponential weighting based on SOC error."
                
                prompt = f"""Previous iteration #{trial_number - 1} results:
- Balance time: {prev_time:.3f}s
- Final spread: {prev_spread:.4f}

{strategy_text}

Design improved Python function to balance 4 battery cells.

Constraints:
- Function signature: def balance_controller(soc: list[float], mean_soc: float, max_current: float) -> list[float]
- Input soc: State of charge [0.0, 1.0] for each cell
- Input mean_soc: Average SOC across all cells
- Input max_current: Maximum safe current per cell (A)
- Output: Discharge current for each cell (0 to max_current)

Return ONLY the Python code, no explanation. The function must be named balance_controller."""
            
            # Call Claude
            message = client.messages.create(
                model="claude-instant-1.3",
                max_tokens=1024,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            generated_code = message.content[0].text.strip()
            
            # Clean up response (remove markdown if present)
            if '```python' in generated_code:
                generated_code = generated_code.split('```python')[1].split('```')[0]
            elif '```' in generated_code:
                generated_code = generated_code.split('```')[1].split('```')[0]
            
            return generated_code.strip()
        
        except Exception as e:
            # LLM failed, use fallback
            print(f"[WARNING] LLM API failed ({type(e).__name__})")
            print(f"[INFO] Using fallback example controller for Trial {trial_number}")
            return _get_fallback_controller_code(trial_number)
    
    else:
        # No API key, use fallback immediately
        print(f"[INFO] ANTHROPIC_API_KEY not set. Using fallback example controller for Trial {trial_number}")
        return _get_fallback_controller_code(trial_number)


def test_generated_code(controller_code: str, trial_number: int = 1) -> dict:
    """
    Test generated controller code and return metrics.
    
    Args:
        controller_code: Python function code (must define balance_controller())
        trial_number: Iteration number (for logging)
    
    Returns:
        dict with test results (balance_time_s, final_spread, etc.)
    """
    # Import test module
    from agent.test_controller import run_controller_simulation
    
    result = run_controller_simulation(controller_code)
    
    # Add trial number for tracking
    result["trial_number"] = trial_number
    
    return result


def run_code_mode_iteration(trial_number: int, 
                           previous_results: Optional[dict] = None) -> dict:
    """
    Full code mode iteration: generate → test → return metrics.
    
    This is the main loop for the production system.
    
    Args:
        trial_number: Iteration number (1, 2, 3, ...)
        previous_results: Results from previous iteration (for improvement)
    
    Returns:
        dict with:
        - controller_code: Generated code
        - test_results: Simulation results
        - improvement: Score vs previous
    """
    
    # Step 1: Generate code
    print(f"\n[Trial {trial_number}] Generating controller code...")
    code = generate_controller_code_v2(trial_number, previous_results)
    
    # Step 2: Test code
    print(f"[Trial {trial_number}] Testing in simulator...")
    test_result = test_generated_code(code, trial_number)
    
    # Step 3: Score and compare
    result = {
        "trial_number": trial_number,
        "controller_code": code,
        "test_results": test_result,
        "improvement": None
    }
    
    if previous_results and test_result.get("status") == "success":
        # Calculate improvement score
        prev_time = previous_results.get("test_results", {}).get("balance_time_s")
        curr_time = test_result.get("balance_time_s")
        
        prev_spread = previous_results.get("test_results", {}).get("final_spread")
        curr_spread = test_result.get("final_spread")
        
        improvements = []
        
        if prev_time and curr_time:
            speed_improvement = (prev_time - curr_time) / prev_time
            improvements.append(f"Speed: {speed_improvement*100:+.1f}%")
        
        if prev_spread and curr_spread:
            spread_improvement = (prev_spread - curr_spread) / prev_spread
            improvements.append(f"Spread: {spread_improvement*100:+.1f}%")
        
        result["improvement"] = " | ".join(improvements) if improvements else "No change"
    
    # Print summary
    if test_result.get("status") == "success":
        print(f"[Trial {trial_number}] SUCCESS")
        print(f"  Balance time: {test_result.get('balance_time_s', 'N/A'):.3f}s")
        print(f"  Final spread: {test_result.get('final_spread', 'N/A'):.4f}")
        if result["improvement"]:
            print(f"  Improvement: {result['improvement']}")
    else:
        print(f"[Trial {trial_number}] ERROR: {test_result.get('error', 'Unknown')}")
    
    return result

