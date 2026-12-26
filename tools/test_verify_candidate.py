"""Committed-object verifier controls, using only isolated local Git fixtures."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from verify_candidate import read_blobs


CONTROLLER = Path(__file__).resolve().with_name("verify_candidate.py")
CHECKER = "engineering-workflow-kit/engineering-workflow/scripts/ewk.py"


class TrustedCandidate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="ei trusted fixture ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.bare = self.root / "objects.git"
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", str(self.bare))
        self.write(".ewk.json", '{"protected_paths":["frozen/"]}\n')
        self.write("frozen/result.json", '{"original":true}\n')
        self.write(CHECKER, "# Original guard fixture\n")
        self.base = self.commit("trusted base")

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.source), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
            check=True, capture_output=True, timeout=30,
        ).stdout.decode().strip()

    def write(self, path, content):
        path = self.source / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message, "--allow-empty")
        self.git("push", "-q", str(self.bare), "HEAD:refs/heads/fixture")
        return self.git("rev-parse", "HEAD")

    def verify(self, candidate, status, base=None, review=None, repo=None):
        command = [sys.executable, "-I", "-B", str(CONTROLLER), "--repo", str(repo or self.bare),
                   "--base", self.base if base is None else base, "--candidate", candidate]
        if review:
            command.extend(["--review", str(review)])
        result = subprocess.run(command, capture_output=True, check=False, timeout=45)
        self.assertEqual(result.returncode, {"PASS": 0, "FAIL": 1}.get(status, 2),
                         result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], status)
        return report

    def test_committed_changes_use_baseline_policy_and_exact_objects(self):
        self.write("notes.md", "ordinary update\n")
        clean = self.commit("ordinary change")
        self.verify(clean, "PASS")
        self.write(".ewk.json", '{"protected_paths":[]}\n')
        self.write(CHECKER, "# Candidate proposes replacing the guard\n")
        self.write("receipt.json", '{"status":"PASS","scope":"committed guardrails"}\n')
        (self.source / "frozen/result.json").unlink()
        guarded = self.commit("candidate touches a frozen asset")
        report = self.verify(guarded, "FAIL")
        self.assertIn("frozen/", report["findings"][0][0])
        self.assertIn(CHECKER, report["controls"])
        self.verify(clean, "PASS")  # later branch movement cannot move the pinned candidate

    def test_control_review_is_bound_to_candidate_policy_and_content(self):
        self.write(".ewk.json", '{"protected_paths":["frozen/","new-scope/"]}\n')
        candidate = self.commit("extend protection")
        report = self.verify(candidate, "REVIEW_REQUIRED")
        self.assertEqual(set(report["controls"]), {".ewk.json"})
        manifest = {key: report[key] for key in ("base", "candidate", "policy_sha256",
                                               "controller_sha256", "guard_sha256", "controls")}
        review = self.root / "maintainer-review.json"
        review.write_text(json.dumps(manifest), encoding="utf-8")
        self.verify(candidate, "PASS", review=review)
        review.write_text(json.dumps({**manifest, "policy_sha256": "0" * 64}), encoding="utf-8")
        self.verify(candidate, "REVIEW_REQUIRED", review=review)
        review.write_text(json.dumps(manifest), encoding="utf-8")
        self.write(CHECKER, "# Changed guard needs its own review\n")
        self.verify(self.commit("change guard"), "REVIEW_REQUIRED", review=review)

    def test_unavailable_and_unrelated_bases_are_blocked(self):
        candidate = self.commit("candidate")
        for base in ("", "HEAD", "0" * 40, "a" * 40):
            with self.subTest(base=base):
                self.verify(candidate, "BLOCKED", base=base)
        self.verify(candidate, "BLOCKED", repo=self.source)
        self.git("switch", "--orphan", "unrelated")
        self.git("commit", "-qm", "unrelated", "--allow-empty")
        self.git("push", "-q", str(self.bare), "HEAD:refs/heads/unrelated")
        self.verify(candidate, "BLOCKED", base=self.git("rev-parse", "HEAD"))

    def test_runtime_and_distribution_changes_require_review(self):
        paths = (
            "tools/setup.py",
            "engineering-workflow-kit/engineering-workflow/scripts/lifecycle.py",
            "adaptive-skills-kit/adaptive-skills/tools/global_setup.py",
            "adaptive-skills-kit/adaptive-skills/tools/store.py",
            "adaptive-skills-kit/skills-lock.json",
            "adaptive-skills-kit/skills-registry.json",
        )
        for path in paths:
            self.write(path, "{}\n" if path.endswith(".json") else "# Review fixture\n")
        candidate = self.commit("update runtime and distribution controls")
        report = self.verify(candidate, "REVIEW_REQUIRED")
        self.assertEqual(set(report["controls"]), set(paths))
        self.assertFalse(report["findings"])

    def test_batch_preserves_binary_blob_bytes_and_deleted_controls(self):
        data = b"\x00blob bytes\r\nnext line\xff"
        paths = ("engineering-workflow-kit/tests/fixture A.bin", "engineering-workflow-kit/tests/fixture B.bin")
        for name in paths:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        empty = "engineering-workflow-kit/tests/empty.bin"
        (self.source / empty).touch()
        (self.source / CHECKER).unlink()
        report = self.verify(self.commit("binary and removed control fixtures"), "REVIEW_REQUIRED")
        expected = dict.fromkeys(paths, hashlib.sha256(data).hexdigest())
        self.assertEqual(report["controls"], {**expected, empty: hashlib.sha256(b"").hexdigest(), CHECKER: None})

    def test_incomplete_batch_response_is_rejected(self):
        oid = b"a" * 40
        for output in (oid + b" missing\n", oid + b" blob 4\nabc", oid + b" blob 1\na\nextra"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                read_blobs(lambda *args, **kwargs: output, [oid])

    def test_instruction_budget_and_ps1_hygiene_from_trusted_policy(self):
        self.write(".ewk.json", '{"protected_paths":["frozen/"],"max_instruction_bytes":64}\n')
        self.write("AGENTS.md", "lean rules\n")
        budget_base = self.commit("enable instruction budget")
        self.write("AGENTS.md", "x" * 100 + "\n")
        bloated = self.commit("bloat root instructions")
        report = self.verify(bloated, "FAIL", base=budget_base)
        self.assertTrue(any("max_instruction_bytes=64" in item[0] for item in report["findings"]))
        self.write("AGENTS.md", "lean rules\n")
        self.write("check.ps1", "$ErrorActionPreference = 'Stop'\n& $tool arg\nexit $LASTEXITCODE\n")
        bad_ps1 = self.commit("add unsafe ps1")
        report_ps1 = self.verify(bad_ps1, "FAIL", base=budget_base)
        self.assertTrue(any("ErrorActionPreference='Stop'" in item[0] for item in report_ps1["findings"]))
        self.assertTrue(any("resetting $global:LASTEXITCODE = 0" in item[0] for item in report_ps1["findings"]))

    def test_text_contract_on_exact_git_blobs(self):
        self.git("config", "core.autocrlf", "false")
        self.write(".gitattributes", "* -text\n")
        base = self.commit("keep fixture bytes unchanged")
        invalid = {"note.tex": b"a\0b", "ref.bib": b"\x80", "proof.lean": "x".encode("utf-32"),
                   "data.json": b"\0\0\xfe\xff", "run.sh": b"true\r\n", "old.sh": b"true\r"}
        for path, content in invalid.items():
            (self.source / path).write_bytes(content)
        (self.source / "asset.bin").write_bytes(b"\0\xff")
        report = self.verify(self.commit("invalid text"), "FAIL", base=base)
        self.assertEqual({message.split()[0] for message, _ in report["findings"]}, set(invalid))
        for path in invalid:
            (self.source / path).write_bytes("α\n".encode())
        self.verify(self.commit("valid UTF-8 and LF"), "PASS", base=base)

    def test_strict_instruction_inventory_and_code_bom_from_trusted_policy(self):
        self.write(".ewk.json",
                   '{"protected_paths":["frozen/"],"max_instruction_bytes":64,'
                   '"instruction_files":["AGENTS.md"],"strict_instruction_inventory":true}\n')
        self.write("AGENTS.md", "lean rules\n")
        strict_base = self.commit("enable strict instruction inventory")
        (self.source / "AGENTS.md").unlink()
        missing = self.verify(self.commit("missing instructions"), "FAIL", base=strict_base)
        self.assertTrue(any("AGENTS.md" in row[0] for row in missing["findings"]))
        self.write("AGENTS.md", "lean rules\n")
        self.write("nested/CLAUDE.md", "unreviewed rules\n")
        (self.source / "bom.py").write_bytes(b"\xef\xbb\xbfprint('hi')\n")
        cand = self.commit("add unreviewed instruction and bom")
        report = self.verify(cand, "FAIL", base=strict_base)
        self.assertTrue(any("nested/CLAUDE.md" in item[0] for item in report["findings"]))
        self.assertTrue(any("UTF-8 BOM" in item[0] for item in report["findings"]))
