import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from main import analyze

ROOT = pathlib.Path(__file__).parent
DEMO = json.loads((ROOT / "demo.json").read_text())


class Tests(unittest.TestCase):
    def sample(self):
        return {"attempts": [copy.deepcopy(DEMO["attempts"][0])]}

    def test_demo(self):
        output = analyze(DEMO)
        self.assertEqual(output["status"], "HOLD")
        self.assertEqual(output["ready"], 1)
        self.assertEqual([r["status"] for r in output["attempts"]],
                         ["READY", "OVER_BUDGET", "NO_SUCCESSFUL_PROBE", "MISSING_ACTIVE"])
        self.assertEqual([r["request_to_first_success_ms"] for r in output["attempts"]],
                         [120, 300, None, None])
        self.assertEqual(output["attempts"][2]["excluded_observations"], 1)

    def test_budget_boundary_and_ready(self):
        data = self.sample()
        data["attempts"][0]["budget_ms"] = 120
        self.assertEqual(analyze(data)["status"], "READY")
        data["attempts"][0]["budget_ms"] = 119
        self.assertEqual(analyze(data)["attempts"][0]["status"], "OVER_BUDGET")

    def test_out_of_order(self):
        a = self.sample()
        a["attempts"][0]["observations"].reverse()
        self.assertEqual(analyze(a)["status"], "READY")

    def test_probe_before_active(self):
        a = self.sample()
        a["attempts"][0]["observations"][1]["started_ms"] = 1049
        self.assertEqual(analyze(a)["attempts"][0]["status"], "NO_SUCCESSFUL_PROBE")

    def test_wrong_vm(self):
        a = self.sample()
        a["attempts"][0]["observations"][1]["vm_id"] = "other"
        self.assertEqual(analyze(a)["attempts"][0]["excluded_observations"], 1)
        self.assertEqual(analyze(a)["status"], "HOLD")

    def test_probe_outside_window(self):
        a = self.sample()
        a["attempts"][0]["observed_until_ms"] = 1119
        self.assertEqual(analyze(a)["status"], "HOLD")

    def test_duplicate(self):
        a = self.sample()
        a["attempts"][0]["observations"] *= 2
        self.assertEqual(analyze(a)["attempts"][0]["duplicate_observations"], 2)
        self.assertEqual(analyze(a)["status"], "READY")

    def test_conflict(self):
        a = self.sample()
        contradictory = dict(a["attempts"][0]["observations"][1], exit_code=1)
        a["attempts"][0]["observations"].append(contradictory)
        self.assertEqual(analyze(a)["attempts"][0]["status"], "CONFLICTING_PROBE")

    def test_invalid(self):
        for val in (True, -1, "100", 3.5):
            a = self.sample()
            a["attempts"][0]["budget_ms"] = val
            with self.assertRaises(ValueError):
                analyze(a)

    def test_duplicate_wake(self):
        a = self.sample()
        a["attempts"] *= 2
        with self.assertRaises(ValueError):
            analyze(a)

    def cli(self, data):
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "test.json"
            p.write_text(data)
            return subprocess.run([sys.executable, str(ROOT / "main.py"), str(p)],
                                  capture_output=True, text=True)

    def test_cli_valid(self):
        self.assertEqual(self.cli(json.dumps(self.sample())).returncode, 0)
        self.assertEqual(self.cli(json.dumps(DEMO)).returncode, 1)

    def test_cli_invalid(self):
        for raw in ("{", '{"a":1,"a":2}', "[" * 2500 + "]" * 2500):
            result = self.cli(raw)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
