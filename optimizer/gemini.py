"""Request bounded controller parameters from the Gemini Developer API."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from optimizer.contracts import (
    INSTRUCTIONS,
    MAX_OUTPUT_TOKENS,
    ResponseError,
    validate_candidate,
    validate_history,
)
from optimizer import control_design


DEFAULT_MODEL = "gemini-3.5-flash-lite"
MODEL = DEFAULT_MODEL
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_RESPONSE_BYTES = 1_000_000
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "gain_amps_per_soc": {"type": "NUMBER"},
        "max_current_amps": {"type": "NUMBER"},
        "explanation": {"type": "STRING"},
    },
    "required": ["gain_amps_per_soc", "max_current_amps", "explanation"],
    "propertyOrdering": ["gain_amps_per_soc", "max_current_amps", "explanation"],
}


def request_candidate(
    api_key: str, history: list[dict[str, Any]], *, design: bool = False,
    reference: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not api_key or any(ord(char) < 33 or ord(char) > 126 for char in api_key):
        raise ValueError("GEMINI_API_KEY or GOOGLE_API_KEY is missing or has invalid characters.")
    if reference is not None and not design:
        raise ValueError("A reference constraint requires design mode.")
    history = validate_history(history)
    payload = {
        "systemInstruction": {"parts": [{"text": control_design.design_instructions(reference) if design else INSTRUCTIONS}]},
        "contents": [{
            "role": "user",
            "parts": [{"text": json.dumps({"previous_results": history}, allow_nan=False)}],
        }],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": control_design.RESPONSE_SCHEMA if design else RESPONSE_SCHEMA,
            "maxOutputTokens": MAX_OUTPUT_TOKENS,
        },
    }
    url = URL.format(model=urllib.parse.quote(MODEL, safe=""))
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, allow_nan=False).encode("utf-8"),
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Gemini request failed with HTTP {error.code}.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeError(f"Gemini request failed: {type(error).__name__}.") from error
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Gemini response exceeds the size limit.")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as error:
        raise ResponseError("Gemini returned invalid JSON.", raw.decode("utf-8", errors="replace")) from error
    if not isinstance(data, dict):
        raise ResponseError("Gemini response must be an object.", data)
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        feedback = data.get("promptFeedback")
        reason = feedback.get("blockReason") if isinstance(feedback, dict) else None
        raise ResponseError(f"Gemini returned no candidate{f' ({reason})' if reason else ''}.", data)
    candidate_response = candidates[0]
    finish_reason = candidate_response.get("finishReason")
    if finish_reason not in (None, "STOP"):
        raise ResponseError(f"Gemini response was not complete ({finish_reason}).", data)
    content = candidate_response.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    texts = [
        part["text"]
        for part in parts or []
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    ]
    if not texts:
        raise ResponseError("Gemini response is missing text.", data)
    try:
        decoded = json.loads("".join(texts))
        candidate = control_design.validate_design(decoded, reference=reference) if design else validate_candidate(decoded)
    except (ValueError, TypeError) as error:
        raise ResponseError(f"Invalid candidate: {error}", data) from error
    actual_model = data.get("modelVersion")
    metadata = {
        "requested_model": MODEL,
        "actual_model": actual_model if isinstance(actual_model, str) else MODEL,
        "usage": data.get("usageMetadata"),
        "response": data,
    }
    return candidate, metadata
