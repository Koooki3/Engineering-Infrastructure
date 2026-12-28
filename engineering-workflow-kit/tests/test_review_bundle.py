"""Exercise review directory verification against real files and processes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "engineering-workflow/scripts/review_bundle.py"


class ReviewBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "review"
        self.root.mkdir()
        self.file = self.root / "proof" / "result.txt"
        self.file.parent.mkdir()
        self.file.write_bytes(b"reviewed")
        self.manifest = self.base / "manifest.json"
        self.files = {"proof/result.txt": hashlib.sha256(b"reviewed").hexdigest()}
        self.write_manifest()

    def write_manifest(self):
        self.manifest.write_text(json.dumps({"files": self.files}), encoding="utf-8")

    def run_check(self, root=None, manifest=None):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--root",
                               str(root or self.root), "--manifest", str(manifest or self.manifest)],
                              capture_output=True, text=True, encoding="utf-8", timeout=15)

    def test_exact_match(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS: 1 files", result.stdout)

    def test_missing_and_drift(self):
        self.file.write_bytes(b"changed")
        self.assertIn("SHA256 mismatch", self.run_check().stderr)
        self.file.unlink()
        self.assertIn("missing files", self.run_check().stderr)

    def test_extra_and_hidden(self):
        extra = self.root / "extra.txt"
        extra.write_text("extra", encoding="utf-8")
        self.assertIn("unexpected file", self.run_check().stderr)
        extra.unlink()
        (self.root / ".hidden").write_text("hidden", encoding="utf-8")
        self.assertNotEqual(self.run_check().returncode, 0)

    def test_invalid_paths_and_hashes(self):
        for name in ("../outside", "/absolute", "a\\\\b", ".hidden", "C:/outside", "NUL.txt"):
            with self.subTest(name=name):
                self.files = {name: "a" * 64}
                self.write_manifest()
                self.assertNotEqual(self.run_check().returncode, 0)
        self.files = {"proof/result.txt": "not-a-hash"}
        self.write_manifest()
        self.assertIn("invalid SHA256", self.run_check().stderr)

    def test_duplicate_keys_and_portable_aliases(self):
        self.manifest.write_text('{"files":{"a":"' + "a" * 64 +
                                 '","a":"' + "a" * 64 + '"}}', encoding="utf-8")
        self.assertIn("duplicate JSON key", self.run_check().stderr)
        self.files = {"A.txt": "a" * 64, "a.txt": "a" * 64}
        self.write_manifest()
        self.assertIn("duplicate portable path", self.run_check().stderr)

    def test_manifest_inside_root(self):
        inside = self.root / "manifest.json"
        inside.write_bytes(self.manifest.read_bytes())
        self.assertIn("outside", self.run_check(manifest=inside).stderr)

    def test_link_rejected(self):
        link = self.root / "link"
        try:
            link.symlink_to(self.file)
        except OSError as exc:
            self.skipTest(f"symlink unavailable: {exc}")
        self.assertIn("link or reparse", self.run_check().stderr)

    def test_hard_link_rejected(self):
        link = self.root / "link.txt"
        try:
            os.link(self.file, link)
        except OSError as exc:
            self.skipTest(f"hard link unavailable: {exc}")
        self.files["link.txt"] = self.files["proof/result.txt"]
        self.write_manifest()
        self.assertIn("hard link", self.run_check().stderr)


if __name__ == "__main__":
    unittest.main()
