"""Random search baseline for battery balancing controller optimization."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

from optimizer.loop import EVALUATOR_FILE, MODEL_FILE, _close_engine, _write_record
from optimizer.openrouter import validate_candidate


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    """Run random search over controller parameters.
    
    Randomly samples gain and max_current parameters, evaluates each in Simulink,
    and records results. Useful as a baseline to compare against LLM and Bayesian 
    optimization methods.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop-time", type=float, required=True,
                        help="Simulation stop time in seconds (0 < stop_time <= 0.5)")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="Directory for results (must not exist)")
    parser.add_argument("--num-trials", type=int, default=10,
                        help="Number of random parameter samples (default: 10)")
    parser.add_argument("--seed", type=int, help="Random seed for reproducibility")
    parser.add_argument("--soc", nargs=4, type=float, 
                        help="Four initial SOC fractions (default: random)")
    parser.add_argument("--split", choices=("design", "held-out"), default="design",
                        help="Which scenario set to use")
    parser.add_argument("--selection", type=Path,
                        help="Frozen design selection for held-out evaluation")
    
    args = parser.parse_args(argv)
    
    if not math.isfinite(args.stop_time) or not 0 < args.stop_time <= 0.5:
        parser.error("Stop time must be greater than 0 and at most 0.5 seconds.")
    if args.num_trials < 1:
        parser.error("Number of trials must be at least 1.")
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
    
    if args.seed is not None:
        random.seed(args.seed)
    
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
    manifest = {
        "status": "starting",
        "method": "random_search",
        "stop_time_s": args.stop_time,
        "num_trials": args.num_trials,
        "seed": args.seed,
        "simulink_model_sha256": _hash(MODEL_FILE),
        "evaluator_sha256": _hash(EVALUATOR_FILE),
        "initial_soc": args.soc or [random.uniform(0.7, 0.95) for _ in range(4)],
        "split": args.split,
        "selection_sha256": selection_hash,
        "trials": [],
    }
    _write_record(manifest_path, manifest, create=True)
    
    engine = None
    try:
        engine = matlab.engine.start_matlab()
        engine.addpath(str(MODEL_FILE.parent), nargout=0)
        
        manifest["status"] = "running"
        _write_record(manifest_path, manifest)
        
        # Parameter ranges (same as in LLM design)
        gain_min, gain_max = 1.0, 1000.0
        cap_min, cap_max = 0.1, 10.0
        
        for trial_idx in range(args.num_trials):
            # Random sampling
            gain = random.uniform(gain_min, gain_max)
            cap = random.uniform(cap_min, cap_max)
            
            candidate = {
                "gain_amps_per_soc": gain,
                "max_current_amps": cap,
            }
            
            # Validate candidate
            try:
                candidate = validate_candidate(candidate)
            except ValueError as e:
                record = {
                    "trial": trial_idx + 1,
                    "candidate": candidate,
                    "status": "rejected",
                    "reason": str(e),
                }
                manifest["trials"].append(record)
                _write_record(args.output_dir / f"trial_{trial_idx + 1:03d}.json", record)
                continue
            
            # Run simulation
            record_path = args.output_dir / f"trial_{trial_idx + 1:03d}.json"
            record = {
                "trial": trial_idx + 1,
                "candidate": candidate,
                "status": "simulating",
            }
            _write_record(record_path, record)
            
            try:
                # Prepare MATLAB call
                result = engine.csi_evaluate_candidate(
                    MODEL_FILE.stem,
                    candidate["gain_amps_per_soc"],
                    candidate["max_current_amps"],
                    args.stop_time,
                    manifest["initial_soc"],
                    nargout=1,
                )
                
                metrics = dict(result)
                record["status"] = "completed"
                record["metrics"] = metrics
                
            except Exception as e:
                record["status"] = "error"
                record["error"] = str(e)
            
            _write_record(record_path, record)
            manifest["trials"].append({
                "trial": trial_idx + 1,
                "status": record["status"],
                "file": str(record_path.name),
            })
            _write_record(manifest_path, manifest)
        
        manifest["status"] = "completed"
        _write_record(manifest_path, manifest)
        return 0
        
    finally:
        if engine is not None:
            _close_engine(engine)


if __name__ == "__main__":
    sys.exit(main())
