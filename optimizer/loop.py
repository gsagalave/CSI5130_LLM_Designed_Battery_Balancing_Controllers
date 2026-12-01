"""Run a bounded LLM tuning loop against the Simulink model."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Callable
from ctypes import wintypes

from optimizer.contracts import (
    INSTRUCTIONS,
    MAX_OUTPUT_TOKENS,
    ResponseError,
    validate_candidate,
    validate_history,
)
from optimizer.gemini import MODEL as GEMINI_MODEL, request_candidate as request_gemini
from optimizer.openrouter import MODEL as OPENROUTER_MODEL, request_candidate as request_openrouter


ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = ROOT / "simulink" / "Battery_Balancing_CSI5130.slx"
EVALUATOR_FILE = ROOT / "simulink" / "csi_evaluate_candidate.m"


def _write_record(path: Path, record: dict[str, Any], *, create: bool = False) -> None:
    with path.open("x" if create else "w", encoding="utf-8") as file:
        json.dump(record, file, indent=2, allow_nan=False)
        file.write("\n")


def _close_engine(engine: Any) -> None:
    loaded = engine.bdIsLoaded(MODEL_FILE.stem)
    if loaded and engine.get_param(MODEL_FILE.stem, "Dirty") != "off":
        raise RuntimeError("Private MATLAB model has unsaved changes; refusing to discard them.")
    kernel = None
    process = None
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        process = kernel.OpenProcess(0x00100000, False, int(engine.feature("getpid")))
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
    try:
        try:
            if loaded:
                engine.close_system(MODEL_FILE.stem, 0, nargout=0)
        finally:
            engine.quit()
        if kernel is not None:
            result = kernel.WaitForSingleObject(process, 60000)
            if result == 0x102:
                raise RuntimeError("Private MATLAB process did not exit within 60 seconds.")
            if result != 0:
                raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if kernel is not None:
            kernel.CloseHandle(process)


def run_rounds(
    directory: Path,
    rounds: int,
    stop_time: float,
    request: Callable[[list[dict[str, Any]]], tuple[dict[str, Any], dict[str, Any]]],
    evaluate: Callable[[dict[str, Any], float, Path], dict[str, Any]],
    requested_model: str = OPENROUTER_MODEL,
) -> list[dict[str, Any]]:
    if not 1 <= rounds <= 10:
        raise ValueError("Rounds must be between 1 and 10.")
    if not math.isfinite(stop_time) or not 0 < stop_time <= 0.5:
        raise ValueError("Stop time must be greater than 0 and at most 0.5 simulation seconds.")
    history: list[dict[str, Any]] = []
    for index in range(1, rounds + 1):
        record_path = directory / f"round_{index:03d}.json"
        result_path = directory / f"round_{index:03d}.mat"
        record: dict[str, Any] = {
            "round": index,
            "status": "requesting",
            "requested_model": requested_model,
            "instructions": INSTRUCTIONS,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "history": list(history),
            "stop_time_s": stop_time,
        }
        _write_record(record_path, record, create=True)
        try:
            candidate, metadata = request(history)
            candidate = validate_candidate(candidate)
            record.update({"status": "simulating", "candidate": candidate, **metadata})
            _write_record(record_path, record)
            metrics = evaluate(candidate, stop_time, result_path)
            if not isinstance(metrics, dict):
                raise ValueError("MATLAB evaluator returned an invalid result.")
            if not result_path.is_file():
                raise ValueError("MATLAB evaluator did not save its simulation output.")
            if (
                metrics.get("gain_amps_per_soc") != candidate["gain_amps_per_soc"]
                or metrics.get("max_current_amps") != candidate["max_current_amps"]
                or metrics.get("stop_time_s") != stop_time
            ):
                raise ValueError("MATLAB result does not match the requested candidate and stop time.")
            try:
                feedback = validate_history([{
                    "gain_amps_per_soc": candidate["gain_amps_per_soc"],
                    "max_current_amps": candidate["max_current_amps"],
                    "stop_time_s": stop_time,
                    "final_spread": metrics["final_spread"],
                    "mean_soc_drop": metrics["mean_soc_drop"],
                    "balance_time_s": metrics["balance_time_s"],
                    "warning_count": metrics["warning_count"],
                }])[0]
            except KeyError as error:
                raise ValueError(f"MATLAB result is missing {error.args[0]}.") from error
            history.append(feedback)
            record.update({"status": "completed", "metrics": metrics, "simulation_file": result_path.name})
            _write_record(record_path, record)
            print(f"Round {index}: final SOC spread {feedback['final_spread']:.6g}; "
                  f"1% crossing {feedback['balance_time_s']}; warnings {feedback['warning_count']}")
        except ResponseError as error:
            record.update({"status": "failed", "error": str(error), "response": error.response})
            _write_record(record_path, record)
            raise
        except (ValueError, RuntimeError, OSError) as error:
            record.update({"status": "failed", "error": str(error)})
            _write_record(record_path, record)
            raise
    return history


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("openrouter", "gemini"), default="openrouter")
    parser.add_argument("--rounds", type=int, required=True, help="Number of candidates, 1 to 10")
    parser.add_argument("--stop-time", type=float, required=True, help="Simulation seconds, greater than 0 and at most 0.5")
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for all run artifacts")
    parser.add_argument(
        "--confirm-google-billing",
        action="store_true",
        help="Confirm that the Gemini model and API project billing tier are acceptable.",
    )
    parser.add_argument(
        "--consent-google-data",
        action="store_true",
        help="Consent to send the fixed controller description and aggregate metrics to Google.",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.rounds <= 10 or not math.isfinite(args.stop_time) or not 0 < args.stop_time <= 0.5:
        parser.error("Use 1–10 rounds and a stop time greater than 0 and at most 0.5 seconds.")
    if args.provider == "gemini":
        if not args.confirm_google_billing or not args.consent_google_data:
            parser.error("Gemini requires --confirm-google-billing and --consent-google-data.")
        requested_model = GEMINI_MODEL
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
        request = lambda previous: request_gemini(key, previous)
        key_message = "GEMINI_API_KEY or GOOGLE_API_KEY is missing."
    else:
        requested_model = OPENROUTER_MODEL
        key = os.environ.get("OPENROUTER_API_KEY", "")
        request = lambda previous: request_openrouter(key, previous)
        key_message = "OPENROUTER_API_KEY is missing."
    if not key:
        print(key_message, file=sys.stderr)
        return 1
    try:
        import matlab.engine
    except ImportError:
        print("MATLAB Engine for Python is not installed; see the README.", file=sys.stderr)
        return 1
    engine = None
    manifest_path = args.output_dir / "manifest.json"
    try:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        manifest: dict[str, Any] = {
            "status": "starting",
            "provider": args.provider,
            "requested_model": requested_model,
            "rounds": args.rounds,
            "stop_time_s": args.stop_time,
            "simulink_model_sha256": hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest(),
            "evaluator_sha256": hashlib.sha256(EVALUATOR_FILE.read_bytes()).hexdigest(),
        }
        _write_record(manifest_path, manifest)
        try:
            engine = matlab.engine.start_matlab()
            engine.cd(str(args.output_dir.resolve()), nargout=0)
            engine.addpath(str(MODEL_FILE.parent), nargout=0)

            def evaluate(candidate: dict[str, Any], stop_time: float, output: Path) -> dict[str, Any]:
                if hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest() != manifest["simulink_model_sha256"]:
                    raise RuntimeError("The Simulink model changed during the experiment.")
                try:
                    result = engine.csi_evaluate_candidate(
                        candidate["gain_amps_per_soc"], candidate["max_current_amps"],
                        stop_time, str(output.resolve()), nargout=1,
                    )
                except (matlab.engine.EngineError, matlab.engine.MatlabExecutionError) as error:
                    raise RuntimeError(f"MATLAB simulation failed: {error}") from error
                if hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest() != manifest["simulink_model_sha256"]:
                    raise RuntimeError("The Simulink model changed during the simulation.")
                return json.loads(result)

            manifest["status"] = "running"
            _write_record(manifest_path, manifest)
            history = run_rounds(
                args.output_dir, args.rounds, args.stop_time,
                request, evaluate, requested_model,
            )
            manifest.update({"status": "completed", "completed_rounds": len(history)})
        except (matlab.engine.EngineError, matlab.engine.MatlabExecutionError, ValueError, RuntimeError, OSError) as error:
            manifest.update({"status": "failed", "error": str(error)})
            _write_record(manifest_path, manifest)
            print(f"Run failed: {error}", file=sys.stderr)
            return 1
        finally:
            if engine is not None:
                try:
                    _close_engine(engine)
                except (matlab.engine.EngineError, matlab.engine.MatlabExecutionError, RuntimeError, OSError) as error:
                    manifest.update({"status": "failed", "error": f"MATLAB cleanup failed: {error}"})
                    _write_record(manifest_path, manifest)
                    raise RuntimeError(f"MATLAB cleanup failed: {error}") from error
        _write_record(manifest_path, manifest)
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Run setup or cleanup failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
