"""A rollback must preserve independently added empty directories."""

from pathlib import Path
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "adaptive-skills-kit/adaptive-skills/tools"
sys.path.insert(0, str(SOURCE))

import store


class DeploymentDirectoryDriftTests(unittest.TestCase):
    def test_move_restores_tree_on_unrecorded_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target, saved = Path(directory).resolve() / "skill", Path(directory).resolve() / "holding"
            store.stage(target, {"data": b"live"})
            expected = store.signature(target)
            (target / "extra").mkdir()
            with self.assertRaisesRegex(ValueError, "drift"):
                store._move_verified(target, saved, expected, "target changed")
            self.assertTrue((target / "extra").is_dir())
            self.assertFalse(saved.exists())

    def test_rollback_refuses_new_empty_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            state, target = root / "state", root / "skill"
            store.stage(target, {"old.txt": b"old"})
            with store.locked(state):
                transaction = store.transact(state, [(target, store.signature(target), {"new.txt": b"new"})])
                (target / "user-directory").mkdir()
                with self.assertRaisesRegex(ValueError, "drift"):
                    store.rollback(state, state / "history" / f"{transaction}.json")
            self.assertTrue((target / "user-directory").is_dir())
            self.assertEqual((target / "new.txt").read_bytes(), b"new")

    def test_legacy_fingerprint_and_empty_root_remain_compatible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            state, target = root / "state", root / "skill"
            target.mkdir()
            self.assertEqual(store.signature(target, strict_dirs=True), ["tree", store.fingerprint({})])
            (target / "nested").mkdir()
            (target / "nested" / "old.txt").write_bytes(b"old")
            expected = ["tree", store.fingerprint({"nested/old.txt": b"old"})]
            self.assertEqual(store.signature(target, strict_dirs=True), expected)
            (target / "__pycache__").mkdir()
            (target / "__pycache__" / "cache.pyc").write_bytes(b"cache")
            self.assertEqual(store.signature(target, strict_dirs=True), expected)
            with store.locked(state):
                transaction = store.transact(state, [(target, expected, {"new.txt": b"new"})])
                store.rollback(state, state / "history" / f"{transaction}.json")
            self.assertEqual(store.signature(target, strict_dirs=True), expected)

    def test_unchanged_target_with_empty_directory_is_protected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            state, target = root / "state", root / "skill"
            target.mkdir()
            (target / "user-directory").mkdir()
            expected = store.signature(target)
            with store.locked(state), self.assertRaisesRegex(ValueError, "drift"):
                store.transact(state, [(target, expected, {})])
            self.assertTrue((target / "user-directory").is_dir())


if __name__ == "__main__":
    unittest.main()
