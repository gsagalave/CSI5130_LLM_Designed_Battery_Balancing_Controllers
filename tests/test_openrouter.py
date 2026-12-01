import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from optimizer.openrouter import main, request_candidate, validate_candidate, validate_history


class OpenRouterTests(unittest.TestCase):
    def test_free_model_request_and_response(self):
        response = {
            "status": "completed",
            "model": "example/model:free",
            "usage": {"total_tokens": 42},
            "output": [{
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": json.dumps({
                        "gain_amps_per_soc": 100,
                        "max_current_amps": 5,
                        "explanation": "Reduce the initial command.",
                    }),
                }],
            }],
        }
        with patch("optimizer.openrouter.urllib.request.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as send:
            candidate, metadata = request_candidate("test-key", [])
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "nvidia/nemotron-3-ultra-550b-a55b:free")
        self.assertEqual(payload["max_output_tokens"], 4096)
        self.assertEqual(json.loads(payload["input"]), {"previous_results": []})
        self.assertEqual(candidate["gain_amps_per_soc"], 100)
        self.assertEqual(metadata["actual_model"], "example/model:free")
        self.assertEqual(metadata["usage"]["total_tokens"], 42)

    def test_rejects_bad_candidate_values(self):
        valid = {"gain_amps_per_soc": 100, "max_current_amps": 5, "explanation": "reason"}
        for bad in (True, float("nan"), 1001, -1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_candidate({**valid, "gain_amps_per_soc": bad})
        with self.assertRaises(ValueError):
            validate_candidate({**valid, "extra_code": "not allowed"})

    def test_rejects_arbitrary_history(self):
        with self.assertRaises(ValueError):
            validate_history([{"source_code": "not allowed"}])
        history = [{
            "gain_amps_per_soc": 100,
            "max_current_amps": 5,
            "stop_time_s": 0.5,
            "final_spread": 0.02,
            "mean_soc_drop": 0.01,
            "balance_time_s": None,
            "warning_count": 1,
        }]
        self.assertEqual(validate_history(history)[0]["balance_time_s"], None)
        with self.assertRaises(ValueError):
            validate_history([{**history[0], "balance_time_s": 0.6}])

    def test_http_error_is_explicit(self):
        error = urllib.error.HTTPError("https://openrouter.ai", 429, "rate limited", {}, None)
        with patch("optimizer.openrouter.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 429"):
                request_candidate("test-key", [])

    def test_incomplete_or_invalid_model_response_fails(self):
        for response in (
            {"status": "incomplete", "model": "example:free", "output": []},
            {"status": "completed", "model": "example:free", "output": []},
        ):
            with self.subTest(response=response), patch(
                "optimizer.openrouter.urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(response).encode()),
            ), self.assertRaises(ValueError):
                request_candidate("test-key", [])

    def test_token_exhaustion_is_reported(self):
        response = {
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
            "model": "example:free",
            "output": [],
        }
        with patch(
            "optimizer.openrouter.urllib.request.urlopen",
            return_value=io.BytesIO(json.dumps(response).encode()),
        ), self.assertRaisesRegex(ValueError, "output token limit"):
            request_candidate("test-key", [])

    def test_cli_records_invalid_response_and_does_not_overwrite(self):
        response = {"status": "incomplete", "model": "example:free", "output": []}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "attempt.json"
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}), patch(
                "optimizer.openrouter.urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(response).encode()),
            ), patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(main(["--output", str(path)]), 1)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "failed")
            self.assertEqual(saved["response"], response)
            self.assertNotIn("test-key", path.read_text(encoding="utf-8"))
            with patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(main(["--output", str(path)]), 1)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), saved)

    def test_cli_records_success_without_storing_key(self):
        response = {
            "status": "completed",
            "model": "example/model:free",
            "usage": {"total_tokens": 42, "cost": 0},
            "output": [{
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": '{"gain_amps_per_soc":100,"max_current_amps":5,"explanation":"test"}',
                }],
            }],
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "attempt.json"
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}), patch(
                "optimizer.openrouter.urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(response).encode()),
            ), patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(main(["--output", str(path)]), 0)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "success")
            self.assertEqual(saved["response"], response)
            self.assertEqual(saved["candidate"]["max_current_amps"], 5)
            self.assertNotIn("test-key", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
