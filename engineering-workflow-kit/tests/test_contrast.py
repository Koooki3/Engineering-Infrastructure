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

    def enable_audit(self):
        directory = Path(self.temp.name) / "audited"
        subprocess.run([sys.executable, "-B", str(SKILL / "examples/contrast_demo.py"),
                        "--audited", str(directory)], check=True, capture_output=True)
        self.plan, self.results = directory / "plan.json", directory / "results.json"

    def change_plan(self, **values):
        plan = json.loads(self.plan.read_text(encoding="utf-8"))
        plan.update(values)
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        data = json.loads(self.results.read_text(encoding="utf-8"))
        data["plan_sha256"] = hashlib.sha256(self.plan.read_bytes()).hexdigest()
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

    def test_audited_real_optimizer_and_configuration_drift(self):
        self.enable_audit()
        result = self.run_review()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["verdict"], "SUPPORTED_IN_THIS_CONTRAST")
        self.assertEqual(report["execution_differences"]["candidate"], ["momentum"])
        self.assertEqual(report["performance"]["work"]["candidate"], 4)
        self.change_arm("candidate", resolved_config={"momentum": "0", "steps": "4"})
        self.assertEqual(self.run_review().returncode, 2)

    def test_unapproved_configuration_difference_is_invalid(self):
        self.enable_audit()
        audit = json.loads(self.plan.read_text(encoding="utf-8"))["execution_audit"]
        audit["allowed_differences"] = ["steps"]
        self.change_plan(execution_audit=audit)
        self.assertIn("unapproved configuration differences", self.run_review().stdout)

    def test_measurement_resolution_can_make_gain_inconclusive(self):
        self.enable_audit()
        self.change_plan(measurement={"unit": "squared objective", "absolute_error": 10})
        report = json.loads(self.run_review().stdout)
        self.assertEqual(report["verdict"], "INCONCLUSIVE")
        self.assertEqual(report["measurement"]["difference_error_bound"], 20)
        self.change_plan(measurement={"unit": "squared objective", "absolute_error": -1})
        self.assertEqual(self.run_review().returncode, 2)

    def test_work_and_quality_matching_are_distinct(self):
        self.enable_audit()
        self.change_arm("candidate", work=3)
        self.assertEqual(self.run_review().returncode, 2)
        # A synthetic timing record exercises the quality-matched decision deterministically.
        self.change_plan(performance={"basis": "quality", "work_unit": "effective updates",
                                      "quality_target": 1, "quality_tolerance": 0,
                                      "min_speedup": 1.5})
        self.assertEqual(self.run_review().returncode, 2)
        for name, seconds in (("baseline", 2), ("candidate", 1), ("ablation", 2)):
            self.change_arm(name, end=1, elapsed_seconds=seconds)
        result = self.run_review()
        self.assertEqual(result.returncode, 0, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["verdict"], "SUPPORTED_IN_THIS_CONTRAST")
        self.assertNotIn("quality_verdict", report)
        self.assertNotIn("candidate_advantage", report)
        self.change_arm("candidate", elapsed_seconds=4)
        self.assertEqual(json.loads(self.run_review().stdout)["verdict"], "CONTRADICTED")

    def test_quality_target_must_require_progress(self):
        self.enable_audit()
        for target, tolerance in ((16, 0), (15, 1), (20, 0)):
            self.change_plan(performance={"basis": "quality", "work_unit": "updates",
                                          "quality_target": target, "quality_tolerance": tolerance,
                                          "min_speedup": 1.5})
            result = self.run_review()
            self.assertEqual(result.returncode, 2)
            self.assertIn("initial quality already reaches", result.stdout)

    def test_configuration_values_are_strings_even_for_boolean_flags(self):
        self.enable_audit()
        audit = json.loads(self.plan.read_text(encoding="utf-8"))["execution_audit"]
        for value in (True, 1):
            audit["expected"]["candidate"]["momentum"] = value
            self.change_plan(execution_audit=audit)
            self.change_arm("candidate", resolved_config={"momentum": value, "steps": "4"})
            self.assertEqual(self.run_review().returncode, 2)
