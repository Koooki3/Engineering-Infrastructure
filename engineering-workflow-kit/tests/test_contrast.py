"""Exercise the optional contrast review through real subprocesses."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "engineering-workflow"


class ContrastTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name) / "trial"
        subprocess.run([sys.executable, "-B", str(SKILL / "examples/contrast_demo.py"),
                        str(self.directory)], check=True, capture_output=True)
        self.plan = self.directory / "plan.json"
        self.results = self.directory / "results.json"

    def run_review(self):
        return subprocess.run([sys.executable, "-B", str(SKILL / "scripts/contrast.py"),
                               str(self.plan), str(self.results)], capture_output=True,
                              text=True, encoding="utf-8")

    def change_arm(self, arm, **values):
        data = json.loads(self.results.read_text(encoding="utf-8"))
        data["arms"][arm].update(values)
        self.results.write_text(json.dumps(data), encoding="utf-8")

    def test_real_optimizer_contrast(self):
        result = self.run_review()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["verdict"], "SUPPORTED_IN_THIS_CONTRAST")
        self.assertEqual(report["updates"]["candidate"], 4)

    def test_noop_drift_and_unequal_work_are_invalid(self):
        self.change_arm("noop", end=15)
        self.assertEqual(self.run_review().returncode, 2)
        self.change_arm("noop", end=16)
        self.change_arm("candidate", updates=1)
        self.assertEqual(self.run_review().returncode, 2)

    def test_information_or_objective_mismatch_is_invalid(self):
        self.change_arm("ablation", protocol="different target access")
        self.assertEqual(self.run_review().returncode, 2)
        self.change_arm("ablation", protocol=json.loads(self.plan.read_text(encoding="utf-8"))["protocol"],
                        start=15)
        self.assertEqual(self.run_review().returncode, 2)

    def test_no_gain_and_contradiction(self):
        self.change_arm("candidate", end=16)
        self.assertEqual(json.loads(self.run_review().stdout)["verdict"], "CONTRADICTED")
        baseline = json.loads(self.results.read_text(encoding="utf-8"))["arms"]["baseline"]["end"]
        self.change_arm("candidate", end=baseline)
        self.assertEqual(json.loads(self.run_review().stdout)["verdict"], "INCONCLUSIVE")

    def test_changed_plan_is_invalid(self):
        self.plan.write_text(self.plan.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertEqual(self.run_review().returncode, 2)

    def test_duplicate_keys_are_invalid(self):
        raw = self.results.read_text(encoding="utf-8")
        self.results.write_text('{"arms": {},' + raw.lstrip()[1:], encoding="utf-8")
        result = self.run_review()
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate JSON key", result.stdout)
        raw = self.plan.read_text(encoding="utf-8")
        self.plan.write_text('{"direction": "max",' + raw.lstrip()[1:], encoding="utf-8")
        self.assertIn("duplicate JSON key", self.run_review().stdout)

    def test_update_counts_must_be_integers(self):
        for invalid in (True, 4.0, -1):
            self.change_arm("candidate", updates=invalid)
            self.assertEqual(self.run_review().returncode, 2)

    def test_numbers_outside_finite_range_are_invalid(self):
        self.change_arm("candidate", end=10 ** 400)
        self.assertEqual(self.run_review().returncode, 2)
        data = json.loads(self.results.read_text(encoding="utf-8"))
        for arm in data["arms"].values():
            arm.update(start=-1e308, end=-1e308)
        data["arms"]["candidate"]["end"] = 1e308
        self.results.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.run_review().returncode, 2)

    def test_decimal_threshold_and_large_integer_boundaries(self):
        for baseline, candidate, margin, expected in (
                (0.3, 0.4, 0.1, "INCONCLUSIVE"),
                (2 ** 53, 2 ** 53 + 1, 0.5, "SUPPORTED_IN_THIS_CONTRAST")):
            plan = json.loads(self.plan.read_text(encoding="utf-8"))
            plan.update(direction="max", margin=margin)
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            data = json.loads(self.results.read_text(encoding="utf-8"))
            data["plan_sha256"] = hashlib.sha256(self.plan.read_bytes()).hexdigest()
            for arm in data["arms"].values():
                arm.update(start=0, end=baseline)
            data["arms"]["noop"]["end"] = 0
            data["arms"]["candidate"]["end"] = candidate
            self.results.write_text(json.dumps(data), encoding="utf-8")
            result = self.run_review()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["verdict"], expected)

    def test_research_route(self):
        result = subprocess.run([sys.executable, "-B", str(SKILL / "scripts/ewk.py"),
                                 "route", "--task-type", "research"],
                                check=True, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("research-engineering", json.loads(result.stdout)["recommended_methods"])
