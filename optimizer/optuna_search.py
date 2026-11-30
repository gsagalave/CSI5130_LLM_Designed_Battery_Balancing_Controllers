"""Bayesian optimization baseline using Optuna for battery balancing controller tuning."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

try:
    import optuna
    from optuna.samplers import TPESampler
except ImportError:
    optuna = None

from optimizer.loop import EVALUATOR_FILE, MODEL_FILE, _close_engine, _write_record
from optimizer.openrouter import validate_candidate


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SimulinkObjective:
    """Optuna objective function that evaluates controller parameters in Simulink."""
    
    def __init__(self, engine: Any, stop_time: float, initial_soc: list[float],
                 output_dir: Path, model_name: str):
        self.engine = engine
        self.stop_time = stop_time
        self.initial_soc = initial_soc
        self.output_dir = output_dir
        self.model_name = model_name
        self.trial_count = 0
    
    def __call__(self, trial: optuna.trial.Trial) -> float:
        """Evaluate a trial and return the objective (minimize balancing time)."""
        self.trial_count += 1
        
        # Suggest parameters
        gain = trial.suggest_float("gain_amps_per_soc", 1.0, 1000.0, log=True)
        cap = trial.suggest_float("max_current_amps", 0.1, 10.0, log=True)
        
        candidate = {
            "gain_amps_per_soc": gain,
            "max_current_amps": cap,
        }
        
        # Validate
        try:
            candidate = validate_candidate(candidate)
        except ValueError as e:
            trial.report(float('inf'), step=0)
            return float('inf')
        
        # Run simulation
        record_path = self.output_dir / f"trial_{self.trial_count:03d}.json"
        record = {
            "trial": self.trial_count,
            "candidate": candidate,
            "status": "simulating",
        }
        _write_record(record_path, record)
        
        try:
            result = self.engine.csi_evaluate_candidate(
                self.model_name,
                candidate["gain_amps_per_soc"],
                candidate["max_current_amps"],
                self.stop_time,
                self.initial_soc,
                nargout=1,
            )
            
            metrics = dict(result)
            record["status"] = "completed"
            record["metrics"] = metrics
            
            # Objective: minimize balancing time (first 1% SOC spread crossing)
            # If balancing didn't finish, penalize heavily
            balance_time = metrics.get("balance_time_s")
            if balance_time is None or not math.isfinite(balance_time):
                objective_value = self.stop_time * 2  # Penalty
            else:
                # Prefer faster balancing, but also consider energy loss
                energy_loss = metrics.get("energy_loss_J", 0)
                if not math.isfinite(energy_loss):
                    energy_loss = 0
                
                # Weighted objective: 80% balancing time, 20% energy loss
                normalized_time = balance_time / self.stop_time
                normalized_energy = energy_loss / 10000.0  # Approximate scale
                objective_value = 0.8 * normalized_time + 0.2 * normalized_energy
            
        except Exception as e:
            record["status"] = "error"
            record["error"] = str(e)
            objective_value = float('inf')
        
        _write_record(record_path, record)
        trial.report(objective_value, step=0)
        return objective_value


def main(argv: list[str] | None = None) -> int:
    """Run Bayesian optimization (Optuna TPE sampler) over controller parameters.
    
    Uses Optuna's Tree-structured Parzen Estimator (TPE) to efficiently search
    the parameter space. Useful as a classical optimization baseline.
    """
    if optuna is None:
        print("Optuna is not installed. Install with: pip install optuna",
              file=sys.stderr)
        return 1
    
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop-time", type=float, required=True,
                        help="Simulation stop time in seconds (0 < stop_time <= 0.5)")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="Directory for results (must not exist)")
    parser.add_argument("--num-trials", type=int, default=20,
                        help="Number of optimization trials (default: 20)")
    parser.add_argument("--soc", nargs=4, type=float,
                        help="Four initial SOC fractions (default: [0.90, 0.78, 0.86, 0.81])")
    parser.add_argument("--split", choices=("design", "held-out"), default="design",
                        help="Which scenario set to use")
    parser.add_argument("--selection", type=Path,
                        help="Frozen design selection for held-out evaluation")
    
    args = parser.parse_args(argv)
    
    if not math.isfinite(args.stop_time) or not 0 < args.stop_time <= 0.5:
        parser.error("Stop time must be greater than 0 and at most 0.5 seconds.")
    if args.num_trials < 2:
        parser.error("Number of trials must be at least 2.")
    if args.soc is not None and any(not math.isfinite(value) or not 0 < value <= 1 
                                     for value in args.soc):
        parser.error("Each initial SOC must be greater than 0 and at most 1.")
    if args.split == "held-out" and args.selection is None:
        parser.error("Held-out evaluation requires a frozen design selection.")
    
    try:
        import matlab.engine
    except ImportError:
        print("MATLAB Engine for Python is not installed; see the README.",
              file=sys.stderr)
        return 1
    
    try:
        args.output_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"Output directory already exists: {args.output_dir}")
    
    # Load frozen selection if provided
    selection_hash = None
    if args.selection is not None:
        with args.selection.open(encoding="utf-8") as file:
            selection = json.load(file)
        selection_hash = _hash(args.selection)
        if (selection["simulink_model_sha256"] != _hash(MODEL_FILE)
                or selection["evaluator_sha256"] != _hash(EVALUATOR_FILE)):
            raise ValueError("Frozen selection does not match current model/evaluator.")
    
    # Create manifest
    manifest_path = args.output_dir / "manifest.json"
    initial_soc = args.soc or [0.90, 0.78, 0.86, 0.81]
    manifest = {
        "status": "starting",
        "method": "bayesian_optimization",
        "optimizer": "optuna_tpe",
        "stop_time_s": args.stop_time,
        "num_trials": args.num_trials,
        "simulink_model_sha256": _hash(MODEL_FILE),
        "evaluator_sha256": _hash(EVALUATOR_FILE),
        "initial_soc": initial_soc,
        "split": args.split,
        "selection_sha256": selection_hash,
        "best_trial": None,
        "best_value": None,
        "trials": [],
    }
    _write_record(manifest_path, manifest, create=True)
    
    engine = None
    try:
        engine = matlab.engine.start_matlab()
        engine.addpath(str(MODEL_FILE.parent), nargout=0)
        
        manifest["status"] = "running"
        _write_record(manifest_path, manifest)
        
        # Create Optuna study with TPE sampler
        sampler = TPESampler(seed=None)  # No seed for variability
        study = optuna.create_study(
            direction="minimize",
            sampler=sampler,
            study_name="battery_balancing",
        )
        
        # Create objective function
        objective = SimulinkObjective(
            engine=engine,
            stop_time=args.stop_time,
            initial_soc=initial_soc,
            output_dir=args.output_dir,
            model_name=MODEL_FILE.stem,
        )
        
        # Optimize
        study.optimize(objective, n_trials=args.num_trials, show_progress_bar=True)
        
        # Record results
        best_trial = study.best_trial
        manifest["best_trial"] = best_trial.number
        manifest["best_value"] = best_trial.value
        manifest["best_params"] = best_trial.params
        
        # Store trial history
        for trial in study.trials:
            manifest["trials"].append({
                "trial": trial.number,
                "value": trial.value,
                "params": trial.params,
                "state": trial.state.name,
            })
        
        manifest["status"] = "completed"
        _write_record(manifest_path, manifest)
        
        # Print summary
        print(f"\nBayesian Optimization Complete")
        print(f"Best trial: #{best_trial.number}")
        print(f"Best value: {best_trial.value:.6f}")
        print(f"Best parameters: {best_trial.params}")
        
        return 0
        
    finally:
        if engine is not None:
            _close_engine(engine)


if __name__ == "__main__":
    sys.exit(main())
