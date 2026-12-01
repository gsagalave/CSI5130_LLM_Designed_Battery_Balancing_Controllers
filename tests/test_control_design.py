import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from optimizer.control_design import render_matlab, validate_design
from optimizer.design_loop import _load_saved_design
from optimizer.gemini import request_candidate as request_gemini
from optimizer.openrouter import request_candidate as request_openrouter


DESIGN = {
    "expression": ["soc", "mean", "sub", "gain", "mul"],
    "gain_amps_per_soc": 50,
    "max_current_amps": 2.5,
    "explanation": "Balance cells above the mean.",
}


class ControlDesignTests(unittest.TestCase):
    def test_renders_different_valid_control_laws(self):
        mean_law = render_matlab(DESIGN)
        minimum_law = render_matlab({
            **DESIGN,
            "expression": ["soc", "minimum", "sub", "gain", "mul"],
        })
        self.assertIn("((SOC(i) - meanSOC) * Controller_Gain)", mean_law)
        self.assertIn("((SOC(i) - minSOC) * Controller_Gain)", minimum_law)
        self.assertIn("I_cmd = zeros(4, 1);", mean_law)
        self.assertIn("min(Controller_Current_Cap, max(0, command))", mean_law)
        self.assertNotEqual(mean_law, minimum_law)

    def test_rejects_invalid_expressions_and_extra_fields(self):
        for expression in (
            [], ["sub"], ["soc", "mean"], ["soc", "eval"], ["1001"],
            ["NaN"], ["1; system('bad')"], ["soc"] * 32,
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                validate_design({**DESIGN, "expression": expression})
        with self.assertRaises(ValueError):
            validate_design({**DESIGN, "code": "invalid"})

    def test_reference_constraint_is_checked(self):
        minimum_law = {**DESIGN, "expression": ["soc", "minimum", "sub", "gain", "mul"]}
        self.assertEqual(validate_design(minimum_law, reference="minimum")["expression"],
                         minimum_law["expression"])
        with self.assertRaises(ValueError):
            validate_design(DESIGN, reference="minimum")
        with self.assertRaises(ValueError):
            validate_design({**DESIGN, "expression": ["minimum", "mean", "sub"]},
                            reference="minimum")

    def test_both_providers_accept_structured_design(self):
        gemini_response = {
            "modelVersion": "gemini-test",
            "candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(DESIGN)}]},
            }],
        }
        openrouter_response = {
            "status": "completed",
            "model": "openrouter-test",
            "output": [{
                "type": "message",
                "content": [{"type": "output_text", "text": json.dumps(DESIGN)}],
            }],
        }
        for provider, response, module in (
            (request_gemini, gemini_response, "optimizer.gemini"),
            (request_openrouter, openrouter_response, "optimizer.openrouter"),
        ):
            with self.subTest(module=module), patch(
                f"{module}.urllib.request.urlopen",
                return_value=io.BytesIO(json.dumps(response).encode()),
            ) as send:
                design, metadata = provider("test-key", [], design=True)
                self.assertEqual(design["expression"], DESIGN["expression"])
                self.assertTrue(metadata["actual_model"])
                payload = json.loads(send.call_args.args[0].data)
                self.assertIn("postfix", json.dumps(payload))

    def test_replay_validates_and_tracks_saved_proposal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "round.json"
            path.write_text(json.dumps({
                "status": "completed", "actual_model": "model", "candidate": DESIGN,
            }), encoding="utf-8")
            design, metadata = _load_saved_design(path, "mean")
            self.assertEqual(design["expression"], DESIGN["expression"])
            self.assertEqual(metadata["actual_model"], "model")
            self.assertEqual(len(metadata["source_design_sha256"]), 64)
            with self.assertRaises(ValueError):
                _load_saved_design(path, "minimum")
            path.write_text(json.dumps({"status": "failed", "candidate": DESIGN}), encoding="utf-8")
            with self.assertRaises(ValueError):
                _load_saved_design(path, None)


if __name__ == "__main__":
    unittest.main()
