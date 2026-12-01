"""Request bounded controller parameters from an OpenRouter free model."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from optimizer.contracts import (
    INSTRUCTIONS,
    MAX_OUTPUT_TOKENS,
    ResponseError,
    reject_json_constant,
    validate_candidate,
    validate_history,
)
from optimizer import control_design


MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
URL = "https://openrouter.ai/api/v1/responses"
def request_candidate(
    api_key: str, history: list[dict[str, Any]], *, design: bool = False,
    reference: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not api_key or any(ord(char) < 33 or ord(char) > 126 for char in api_key):
        raise ValueError("OPENROUTER_API_KEY is missing or has invalid characters.")
    if reference is not None and not design:
        raise ValueError("A reference constraint requires design mode.")
    history = validate_history(history)
    payload = {
        "model": MODEL,
        "instructions": control_design.design_instructions(reference) if design else INSTRUCTIONS,
        "input": json.dumps({"previous_results": history}, allow_nan=False),
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(payload, allow_nan=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read(1_000_001)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"OpenRouter request failed with HTTP {error.code}.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"OpenRouter request failed: {type(error).__name__}.") from error
    if len(raw) > 1_000_000:
        raise ValueError("OpenRouter response exceeds the size limit.")
    try:
        data = json.loads(raw, parse_constant=reject_json_constant)
    except (ValueError, UnicodeDecodeError) as error:
        raise ResponseError("OpenRouter returned invalid JSON.", raw.decode("utf-8", errors="replace")) from error
    if not isinstance(data, dict):
        raise ResponseError("OpenRouter response must be an object.", data)
    if data.get("status") != "completed":
        details = data.get("incomplete_details")
        if isinstance(details, dict) and details.get("reason") == "max_output_tokens":
            raise ResponseError("OpenRouter used the output token limit before completing its answer.", data)
        raise ResponseError("OpenRouter response is missing or incomplete.", data)
    actual_model = data.get("model")
    output = data.get("output")
    if not isinstance(actual_model, str) or not actual_model or not isinstance(output, list):
        raise ResponseError("OpenRouter response is missing model or output.", data)
    texts = []
    for item in output:
        if isinstance(item, dict) and item.get("type") == "message":
            content = item.get("content")
            if not isinstance(content, list):
                raise ResponseError("OpenRouter message has invalid content.", data)
            for part in content:
                if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    texts.append(part["text"])
    if len(texts) != 1:
        raise ResponseError("OpenRouter response must contain one text answer.", data)
    try:
        decoded = json.loads(texts[0])
        candidate = control_design.validate_design(decoded, reference=reference) if design else validate_candidate(decoded)
    except (ValueError, TypeError) as error:
        raise ResponseError(f"Invalid candidate: {error}", data) from error
    metadata = {
        "requested_model": MODEL,
        "actual_model": actual_model,
        "usage": data.get("usage"),
        "response": data,
    }
    return candidate, metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, help="JSON file of previous numeric simulation results")
    parser.add_argument("--output", type=Path, required=True, help="New JSON record to write; existing files are not overwritten")
    args = parser.parse_args(argv)
    record: dict[str, Any] = {
        "requested_model": MODEL,
        "instructions": INSTRUCTIONS,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }
    try:
        history = validate_history(json.loads(args.history.read_text(encoding="utf-8"))) if args.history else []
        record["history"] = history
        key = os.environ.get("OPENROUTER_API_KEY", "")
        with args.output.open("x", encoding="utf-8") as output:
            record["status"] = "started"
            json.dump(record, output, indent=2, allow_nan=False)
            output.write("\n")
            output.flush()
            try:
                candidate, metadata = request_candidate(key, history)
                record.update({"status": "success", "candidate": candidate, **metadata})
            except ResponseError as error:
                record.update({"status": "failed", "error": str(error), "response": error.response})
            except (ValueError, RuntimeError) as error:
                record.update({"status": "failed", "error": str(error)})
            output.seek(0)
            output.truncate()
            json.dump(record, output, indent=2, allow_nan=False)
            output.write("\n")
        if record["status"] == "failed":
            print(f"Request failed: {record['error']}", file=sys.stderr)
            return 1
        print(json.dumps({
            "candidate": candidate,
            "actual_model": metadata["actual_model"],
            "usage": metadata["usage"],
        }, indent=2))
        return 0
    except (OSError, ValueError) as error:
        print(f"Cannot prepare or save request: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
