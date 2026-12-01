"""Request one structured control law and evaluate it in a copied Simulink model."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from optimizer import control_design
from optimizer.contracts import MAX_OUTPUT_TOKENS, ResponseError, reject_json_constant
from optimizer.gemini import MODEL as GEMINI_MODEL, request_candidate as request_gemini
from optimizer.loop import EVALUATOR_FILE, MODEL_FILE, _close_engine, _write_record
from optimizer.openrouter import MODEL as OPENROUTER_MODEL, request_candidate as request_openrouter


def _load_saved_design(path: Path, reference: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    source_bytes = path.read_bytes()
    saved = json.loads(source_bytes, parse_constant=reject_json_constant)
    if not isinstance(saved, dict) or saved.get("status") != "completed":
        raise ValueError("Design file must be a completed structured-design round.")
    candidate = control_design.validate_design(saved.get("candidate"), reference=reference)
    metadata = {
        "actual_model": saved.get("actual_model"),
        "source_design_sha256": hashlib.sha256(source_bytes).hexdigest(),
    }
    return candidate, metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--provider", choices=("openrouter", "gemini"))
    source.add_argument("--design-file", type=Path,
                        help="Replay a saved structured-design round JSON without another API call.")
    parser.add_argument("--stop-time", type=float, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--reference", choices=("mean", "minimum"),
                        help="Optionally require a mean- or minimum-SOC reference.")
    parser.add_argument("--confirm-google-billing", action="store_true")
    parser.add_argument("--consent-google-data", action="store_true")
    args = parser.parse_args(argv)
    if not math.isfinite(args.stop_time) or not 0 < args.stop_time <= 0.5:
        parser.error("Stop time must be greater than 0 and at most 0.5 seconds.")
    request = None
    key = ""
    requested_model = "replay"
    if args.provider == "gemini":
        if not args.confirm_google_billing or not args.consent_google_data:
            parser.error("Gemini requires --confirm-google-billing and --consent-google-data.")
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
        request = request_gemini
        requested_model = GEMINI_MODEL
    elif args.provider == "openrouter":
        key = os.environ.get("OPENROUTER_API_KEY", "")
        request = request_openrouter
        requested_model = OPENROUTER_MODEL
    if args.provider and not key:
        print(f"API key for {args.provider} is missing.", file=sys.stderr)
        return 1
    try:
        import matlab.engine
    except ImportError:
        print("MATLAB Engine for Python is not installed; see the README.", file=sys.stderr)
        return 1

    directory = args.output_dir.resolve()
    manifest_path = directory / "manifest.json"
    record_path = directory / "round_001.json"
    engine: Any = None
    try:
        directory.mkdir(parents=True, exist_ok=False)
        source_hash = hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest()
        manifest: dict[str, Any] = {
            "status": "requesting",
            "provider": args.provider or "replay",
            "requested_model": requested_model,
            "stop_time_s": args.stop_time,
            "original_model_sha256": source_hash,
            "evaluator_sha256": hashlib.sha256(EVALUATOR_FILE.read_bytes()).hexdigest(),
        }
        _write_record(manifest_path, manifest, create=True)
        record: dict[str, Any] = {
            "status": "requesting",
            "instructions": (
                "Replay of a previously saved proposal; no API request."
                if args.design_file else control_design.design_instructions(args.reference)
            ),
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "requested_model": requested_model,
        }
        _write_record(record_path, record, create=True)
        try:
            if args.design_file:
                candidate, metadata = _load_saved_design(args.design_file, args.reference)
            else:
                assert request is not None
                candidate, metadata = request(key, [], design=True, reference=args.reference)
            script = control_design.render_matlab(candidate)
            record.update({"status": "preparing", "candidate": candidate, **metadata})
            _write_record(record_path, record)
            script_file = directory / "generated_controller.m"
            script_file.write_text(script, encoding="utf-8")
            model_copy = directory / MODEL_FILE.name
            shutil.copy2(MODEL_FILE, model_copy)
            shutil.copy2(EVALUATOR_FILE, directory / EVALUATOR_FILE.name)
            engine = matlab.engine.start_matlab()
            engine.cd(str(directory), nargout=0)
            engine.addpath(str(MODEL_FILE.parent), nargout=0)
            engine.addpath(str(directory), "-begin", nargout=0)
            engine.csi_prepare_generated_controller(str(model_copy), str(script_file), nargout=0)
            if Path(engine.which("csi_evaluate_candidate")).resolve() != (directory / EVALUATOR_FILE.name):
                raise RuntimeError("MATLAB did not select the copied evaluator.")
            if hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest() != source_hash:
                raise RuntimeError("The original Simulink model changed during preparation.")
            manifest.update({
                "status": "simulating",
                "generated_model_sha256": hashlib.sha256(model_copy.read_bytes()).hexdigest(),
            })
            record["status"] = "simulating"
            _write_record(manifest_path, manifest)
            _write_record(record_path, record)
            output = directory / "round_001.mat"
            result = engine.csi_evaluate_candidate(
                candidate["gain_amps_per_soc"], candidate["max_current_amps"],
                args.stop_time, str(output), nargout=1,
            )
            metrics = json.loads(result)
            if not isinstance(metrics, dict) or not output.is_file():
                raise ValueError("MATLAB evaluator did not return valid results and a simulation file.")
            if (metrics.get("gain_amps_per_soc") != candidate["gain_amps_per_soc"]
                    or metrics.get("max_current_amps") != candidate["max_current_amps"]
                    or metrics.get("stop_time_s") != args.stop_time):
                raise ValueError("MATLAB results do not match the candidate.")
            if hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest() != source_hash:
                raise RuntimeError("The original Simulink model changed during simulation.")
            record.update({"status": "completed", "metrics": metrics, "simulation_file": output.name})
            manifest["status"] = "completed"
            _write_record(record_path, record)
        except (matlab.engine.EngineError, matlab.engine.MatlabExecutionError,
                ValueError, RuntimeError, OSError) as error:
            record.update({"status": "failed", "error": str(error)})
            if isinstance(error, ResponseError):
                record["response"] = error.response
            manifest.update({"status": "failed", "error": str(error)})
            _write_record(record_path, record)
            print(f"Design run failed: {error}", file=sys.stderr)
        finally:
            if engine is not None:
                try:
                    _close_engine(engine)
                except (matlab.engine.EngineError, matlab.engine.MatlabExecutionError,
                        RuntimeError, OSError) as error:
                    manifest.update({"status": "failed", "error": f"MATLAB cleanup failed: {error}"})
                    print(manifest["error"], file=sys.stderr)
        _write_record(manifest_path, manifest)
        if manifest["status"] != "completed":
            return 1
        print(f"Design completed: final SOC spread {record['metrics']['final_spread']:.6g}")
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Design setup failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
