import io
import json
import urllib.error
import unittest
from unittest.mock import patch

from optimizer.gemini import MODEL, request_candidate


class GeminiTests(unittest.TestCase):
    def test_sends_schema_constrained_request_and_parses_candidate(self):
        response = {
            "modelVersion": MODEL,
            "usageMetadata": {"totalTokenCount": 34},
            "candidates": [{
                "finishReason": "STOP",
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "gain_amps_per_soc": 100,
                            "max_current_amps": 5,
                            "explanation": "Reduce the initial command.",
                        }),
                    }],
                },
            }],
        }
        with patch(
            "optimizer.gemini.urllib.request.urlopen",
            return_value=io.BytesIO(json.dumps(response).encode()),
        ) as send:
            candidate, metadata = request_candidate("test-key", [])
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        self.assertIn(f"/models/{MODEL}:generateContent", request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertEqual(payload["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(json.loads(payload["contents"][0]["parts"][0]["text"]), {"previous_results": []})
        self.assertEqual(candidate["gain_amps_per_soc"], 100)
        self.assertEqual(metadata["actual_model"], MODEL)
        self.assertEqual(metadata["usage"]["totalTokenCount"], 34)

    def test_rejects_non_candidate_responses(self):
        responses = (
            {"candidates": []},
            {
                "candidates": [{
                    "finishReason": "MAX_TOKENS",
                    "content": {"parts": [{"text": "{}"}]},
                }],
            },
            {
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": '{"gain_amps_per_soc":100}'}]},
                }],
            },
        )
        for response in responses:
            with self.subTest(response=response), patch(
                "optimizer.gemini.urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(response).encode()),
            ), self.assertRaises(ValueError):
                request_candidate("test-key", [])

    def test_http_error_is_explicit(self):
        error = urllib.error.HTTPError("https://generativelanguage.googleapis.com", 429, "rate limited", {}, None)
        with patch("optimizer.gemini.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 429"):
                request_candidate("test-key", [])

    def test_rejects_missing_or_malformed_api_key(self):
        for key in ("", "bad\nkey"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                request_candidate(key, [])


if __name__ == "__main__":
    unittest.main()
