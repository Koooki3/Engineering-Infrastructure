"""Exercise real transaction recovery and writer exclusion on a local filesystem."""

import errno
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "adaptive-skills-kit" / "adaptive-skills" / "tools"
sys.path.insert(0, str(SOURCE))

import store


CRASH_EXIT = 71
WRITER_BUSY_EXIT = 72
NAMES = ("add", "update", "delete")
BEFORE = (None, {"original.txt": b"original tree"}, b"original file\r\n")
AFTER = (b"added file\n", {"changed.txt": b"changed tree", "nested/new.txt": b"new leaf"}, None)
APPLY_STEPS = ("pending published", "add activated", "update saved", "update activated",
               "delete saved", "history published")
ROLLBACK_STEPS = ("history moved to pending", "delete restored", "update held", "update discarded",
                  "update restored", "add held", "add discarded")


def changes(base):
    return [(base / name, store.signature(base / name), data) for name, data in zip(NAMES, AFTER)]


def rename_label(source, destination, root):
    if destination == root / "pending.json":
        if source.parent == root / "history":
            return "history moved to pending"
        return "pending published"
    if destination.parent == root / "history":
        return "history published"
    if destination.name == "old":
        return f"{source.name} saved"
    if destination.name == "holding":
        return f"{source.name} held"
    if destination.name == "discarded":
        return f"{NAMES[int(destination.parent.name.rsplit('-', 1)[1])]} discarded"
    if source.name == "old":
        return f"{destination.name} restored"
    return f"{destination.name} activated"


def crash_worker(base, operation, stop_after):
    root = base / "state"
    rename = store.replace
    stage = store.stage
    completed = 0

    def rename_then_maybe_exit(source, destination, **kwargs):
        nonlocal completed
        if operation == "foreign rollback" and destination.name == "holding":
            (source / "user-draft.txt").write_bytes(b"Independent draft.\n")
        rename(source, destination, **kwargs)
        completed += 1
        print(rename_label(Path(source), Path(destination), root), flush=True)
        if stop_after == completed:
            os._exit(CRASH_EXIT)

    def write_partial_tree_then_exit(path, payload):
        if isinstance(payload, dict):
            stage(path, {"changed.txt": payload["changed.txt"]})
            print("partial update staged", flush=True)
            os._exit(CRASH_EXIT)
        stage(path, payload)

    with store.locked(root), patch.object(store, "replace", rename_then_maybe_exit):
        if operation == "apply":
            store.transact(root, changes(base))
        elif operation == "stage":
            with patch.object(store, "stage", write_partial_tree_then_exit):
                store.transact(root, changes(base))
        elif operation in {"rollback", "foreign rollback"}:
            journal, = (root / "history").glob("*.json")
            store.rollback(root, journal)
        elif operation == "recover":
            store.recover(root / "pending.json")
        else:
            raise AssertionError(f"Unknown worker operation {operation}")


def try_writer(base):
    try:
        with store.locked(base / "state"):
            print("writer acquired")
    except OSError as exc:
        if exc.errno not in {errno.EACCES, errno.EAGAIN}:
            raise
        return WRITER_BUSY_EXIT
    return 0


class TransactionCrashTests(unittest.TestCase):
    def fixture(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        base = Path(workspace.name).resolve()
        store.stage(base / "update", BEFORE[1])
        store.stage(base / "delete", BEFORE[2])
        return base

    def run_crash(self, base, operation, expected_steps, *, stop_after=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(base), operation, str(stop_after)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, CRASH_EXIT, result.stderr or result.stdout)
        self.assertEqual(result.stdout.splitlines(), list(expected_steps))

    def assert_images(self, base, images):
        for name, image in zip(NAMES, images):
            path = base / name
            if isinstance(image, dict):
                self.assertTrue(path.is_dir(), name)
                actual = {item.relative_to(path).as_posix(): item.read_bytes()
                          for item in path.rglob("*") if item.is_file()}
                self.assertEqual(actual, image, name)
            elif image is None:
                self.assertFalse(os.path.lexists(path), name)
            else:
                self.assertEqual(path.read_bytes(), image, name)

    def assert_restored(self, base):
        self.assert_images(base, BEFORE)
        self.assertFalse((base / "state/pending.json").exists())
        self.assertEqual(list((base / "state/history").glob("*.json")), [])
        self.assertEqual(list(base.glob(".ei-*")), [])

    def recover_pending(self, base):
        root = base / "state"
        with store.locked(root):
            store.recover(root / "pending.json")
        self.assert_restored(base)

    def test_crash_after_each_apply_rename(self):
        for stop_after, step in enumerate(APPLY_STEPS, start=1):
            with self.subTest(step=step):
                base = self.fixture()
                self.run_crash(base, "apply", APPLY_STEPS[:stop_after], stop_after=stop_after)
                root = base / "state"
                if step == "history published":
                    self.assertFalse((root / "pending.json").exists())
                    self.assert_images(base, AFTER)
                    with store.locked(root):
                        history = list((root / "history").glob("*.json"))
                        self.assertEqual(len(history), 1)
                        store.rollback(root, history[0])
                    self.assert_restored(base)
                else:
                    self.assertTrue((root / "pending.json").is_file())
                    self.assertEqual(list((root / "history").glob("*.json")), [])
                    self.recover_pending(base)

    def test_crash_while_staging_a_tree_after_prior_activation(self):
        base = self.fixture()
        self.run_crash(base, "stage", (*APPLY_STEPS[:2], "partial update staged"))
        self.assert_images(base, (AFTER[0], BEFORE[1], BEFORE[2]))
        partial_tree, = base.glob(".ei-*-1/new")
        self.assertEqual([item.name for item in partial_tree.iterdir()], ["changed.txt"])
        self.recover_pending(base)

    def test_crash_after_each_rollback_rename(self):
        for stop_after, step in enumerate(ROLLBACK_STEPS, start=1):
            with self.subTest(step=step):
                base = self.fixture()
                root = base / "state"
                with store.locked(root):
                    store.transact(root, changes(base))
                self.run_crash(base, "rollback", ROLLBACK_STEPS[:stop_after], stop_after=stop_after)
                if step == "update discarded":
                    self.assert_images(base, (AFTER[0], None, BEFORE[2]))
                    self.run_crash(base, "recover", ("update restored",), stop_after=1)
                self.recover_pending(base)

    def test_writer_lock_excludes_a_separate_process(self):
        base = self.fixture()
        worker = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), str(base), "lock"]
        with store.locked(base / "state"):
            blocked = subprocess.run(worker, capture_output=True, text=True, timeout=15)
            self.assertEqual(blocked.returncode, WRITER_BUSY_EXIT, blocked.stderr)
            self.assertEqual(blocked.stdout, "")
        acquired = subprocess.run(worker, capture_output=True, text=True, timeout=15)
        self.assertEqual(acquired.returncode, 0, acquired.stderr)
        self.assertEqual(acquired.stdout.strip(), "writer acquired")

    def test_rollback_preserves_edits_after_validation_or_at_move(self):
        for boundary in ("validation", "move"):
            with self.subTest(boundary=boundary):
                base = self.fixture()
                root = base / "state"
                target = base / "rules.md"
                target.write_bytes(b"Original rules.\n")
                deployed = b"Installed rules.\n"
                edited = b"Concurrent edit.\n"
                validate, rename = store.validate_recovery, store.replace

                def edit_after_validation(path, check_all=False):
                    records = validate(path, check_all)
                    if boundary == "validation" and not check_all:
                        store.atomic(target, edited)
                    return records

                def edit_before_move(source, destination, **kwargs):
                    if boundary == "move" and source == target:
                        store.atomic(target, edited)
                    rename(source, destination, **kwargs)

                with store.locked(root):
                    txn = store.transact(root, [(target, store.signature(target), deployed)])
                    with patch.object(store, "validate_recovery", edit_after_validation), \
                            patch.object(store, "replace", edit_before_move):
                        with self.assertRaisesRegex(ValueError, "Rollback refused because target drifted"):
                            store.rollback(root, root / "history" / f"{txn}.json")
                    self.assertEqual(target.read_bytes(), edited)
                    self.assertTrue((root / "pending.json").is_file())
                    with self.assertRaisesRegex(ValueError, "Rollback refused because target drifted"):
                        store.recover(root / "pending.json")
                    target.write_bytes(deployed)
                    store.recover(root / "pending.json")
                self.assertEqual(target.read_bytes(), b"Original rules.\n")
                self.assertFalse((root / "pending.json").exists())
                self.assertEqual(list(base.glob(".ei-*")), [])

    def test_apply_refuses_a_concurrent_edit_moved_to_backup(self):
        for occupied in (False, True):
            with self.subTest(destination_recreated=occupied):
                base = self.fixture()
                root, target = base / "state", base / "rules.md"
                original, edited, recreated = b"Original.\n", b"Concurrent edit.\n", b"Another edit.\n"
                target.write_bytes(original)
                rename = store.replace

                def edit_at_backup(source, destination, **kwargs):
                    if source == target and destination.name == "old":
                        store.atomic(target, edited)
                        rename(source, destination, **kwargs)
                        if occupied:
                            target.write_bytes(recreated)
                        return
                    rename(source, destination, **kwargs)

                with store.locked(root), patch.object(store, "replace", edit_at_backup):
                    with self.assertRaisesRegex(ValueError, "drift"):
                        store.transact(root, [(target, store.signature(target), b"Replacement.\n")])
                self.assertEqual(target.read_bytes(), recreated if occupied else edited)
                self.assertFalse(list((root / "history").glob("*.json")))
                pending = root / "pending.json"
                self.assertTrue(pending.is_file())
                if occupied:
                    record, = store.read_journal(pending)
                    self.assertEqual((Path(record["scratch"]) / "old").read_bytes(), edited)

    def test_interrupted_rollback_retains_an_unverified_held_edit(self):
        base = self.fixture()
        root = base / "state"
        with store.locked(root):
            store.transact(root, changes(base))
        self.run_crash(base, "foreign rollback", ROLLBACK_STEPS[:3], stop_after=3)
        held, = base.glob(".ei-*-1/holding/user-draft.txt")
        pending = root / "pending.json"
        with store.locked(root):
            with self.assertRaisesRegex(ValueError, "Rollback refused because target drifted"):
                store.recover(pending)
        self.assertEqual(held.read_bytes(), b"Independent draft.\n")
        self.assertEqual(store.signature(held.parent.parent / "old"), store.describe(BEFORE[1]))
        self.assertTrue(pending.is_file())

    def test_rollback_restores_targets_but_leaves_new_empty_parent(self):
        base = self.fixture()
        root = base / "state"
        parent = base / "previously-missing"
        target = parent / "leaf.txt"
        self.assertFalse(parent.exists())
        with store.locked(root):
            txn = store.transact(root, [(target, None, b"added")])
            self.assertEqual(target.read_bytes(), b"added")
            store.rollback(root, root / "history" / f"{txn}.json")
        self.assertTrue(parent.is_dir())
        self.assertEqual(list(parent.iterdir()), [])

    def test_vacant_replace_refuses_to_clobber_existing_file_and_directory(self):
        base = self.fixture()
        src_file, dst_file = base / "staged.txt", base / "occupied.txt"
        src_file.write_bytes(b"candidate")
        dst_file.write_bytes(b"external edit")
        with self.assertRaisesRegex(ValueError, "appeared unexpectedly"):
            store.replace(src_file, dst_file, vacant=True)
        self.assertEqual(dst_file.read_bytes(), b"external edit")
        self.assertEqual(src_file.read_bytes(), b"candidate")

        src_dir, dst_dir = base / "staged-dir", base / "occupied-dir"
        src_dir.mkdir()
        dst_dir.mkdir()
        (src_dir / "a.txt").write_bytes(b"candidate")
        (dst_dir / "a.txt").write_bytes(b"external dir")
        with self.assertRaisesRegex(ValueError, "appeared unexpectedly"):
            store.replace(src_dir, dst_dir, vacant=True)
        self.assertEqual((dst_dir / "a.txt").read_bytes(), b"external dir")
        self.assertEqual((src_dir / "a.txt").read_bytes(), b"candidate")

    def test_scratch_must_be_private_and_outside_every_target(self):
        base = self.fixture()
        root, target = base / "state", base / "new"
        scratch = base / (".ei-" + "1" * 32 + "-0")
        scratch.mkdir()
        note = scratch / "note"
        note.write_bytes(b"retain")
        with store.locked(root), patch.object(store.uuid, "uuid4") as uid:
            uid.return_value.hex = "1" * 32
            with self.assertRaisesRegex(ValueError, "overlap"):
                store.transact(root, [(target, None, b"new"), (note, store.signature(note), b"retain")])
            with self.assertRaisesRegex(ValueError, "scratch"):
                store.transact(root, [(target, None, b"new")])
            self.assertEqual(note.read_bytes(), b"retain")
            journal = root / "pending.json"
            self.assertFalse(journal.exists())
            records = [{"dest": str(target), "scratch": str(scratch), "before": None,
                        "after": store.describe(b"new")},
                       {"dest": str(note), "scratch": str(scratch / (scratch.name[:-1] + "1")),
                        "before": store.signature(note), "after": None}]
            store.atomic(journal, store.encode(records))
            with self.assertRaisesRegex(ValueError, "overlap"):
                store.validate_recovery(journal)
            self.assertEqual(note.read_bytes(), b"retain")
            self.assertEqual(store.read_json(journal), records)

    def test_occupied_scratch_file_or_dangling_link_is_preserved(self):
        base = self.fixture()
        root, scratch = base / "state", base / (".ei-" + "2" * 32 + "-0")
        with store.locked(root), patch.object(store.uuid, "uuid4") as uid:
            uid.return_value.hex = "2" * 32
            scratch.write_bytes(b"retain")
            for linked in (False, True):
                if linked:
                    if os.name == "nt":
                        break  # Windows symlink creation can require elevated privileges.
                    scratch.unlink()
                    scratch.symlink_to("missing")
                with self.assertRaisesRegex(ValueError, "scratch"):
                    store.transact(root, [(base / "new", None, b"new")])
                self.assertFalse((root / "pending.json").exists())
                self.assertEqual(os.readlink(scratch) if linked else scratch.read_bytes(),
                                 "missing" if linked else b"retain")

    def test_reserved_paths_are_never_payloads(self):
        root = self.fixture() / "state"
        with store.locked(root):
            for name in ("writer.lock", "pending.json", "history/saved.json"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "overlap"):
                    store.transact(root, [(root / name, None, b"data")])

    def test_history_identity_and_store_are_bound_before_rollback(self):
        base = self.fixture()
        root = base / "state"
        with store.locked(root):
            txn = store.transact(root, [(base / "new", None, b"new")])
            journal = root / "history" / (txn + ".json")
            copy = journal.with_name("other.json")
            copy.write_bytes(journal.read_bytes())
            with self.assertRaisesRegex(ValueError, "history path"):
                store.rollback(root, copy)
            with self.assertRaisesRegex(ValueError, "different store"):
                store.rollback(base, journal)
            self.assertEqual((base / "new").read_bytes(), b"new")
            store.rollback(root, journal)
            self.assertFalse((base / "new").exists())

    def test_admission_matches_model_on_disk(self):
        from test_recovery_model import OPERATIONS, State, PENDING, HISTORY, recovery_admitted
        from itertools import product

        base = self.fixture()
        dest, scratch = base / "dest", base / (".ei-" + "1" * 32 + "-0")
        scratch.mkdir()
        journal = base / "pending.json"
        values = (None, "original", "replacement", "foreign")
        signatures = {v: store.describe(v.encode() if v else None) for v in values}
        for target, backup, held in product(values, repeat=3):
            for path, value in zip((dest, scratch / "old", scratch / "holding"), (target, backup, held)):
                if value is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(value.encode())
            for op in OPERATIONS.values():
                journal.write_bytes(store.encode([dict(dest=str(dest), scratch=str(scratch),
                                                       before=signatures[op.before], after=signatures[op.after])]))
                for kind in (PENDING, HISTORY):
                    image = State(target, backup=backup, held=held, journal=kind, scratch=True)
                    try:
                        store.validate_recovery(journal, check_all=kind == HISTORY)
                    except ValueError:
                        admitted = False
                    else:
                        admitted = True
                    self.assertEqual(admitted, recovery_admitted(op, image), (op, image))

    def test_uncoordinated_creation_before_activation_is_not_clobbered(self):
        base = self.fixture()
        root, target = base / "state", base / "new-target.txt"
        move_vacant = store._move_vacant

        def create_external_then_move(source, destination):
            if Path(destination) == target:
                target.write_bytes(b"external edit")
            return move_vacant(source, destination)

        with store.locked(root), patch.object(store, "_move_vacant", create_external_then_move):
            with self.assertRaisesRegex(ValueError, "appeared unexpectedly|drift"):
                store.transact(root, [(target, None, b"candidate")])
        self.assertEqual(target.read_bytes(), b"external edit")
        self.assertFalse(list((root / "history").glob("*.json")))

    def test_vacant_replace_fails_closed_when_atomic_primitive_unavailable(self):
        """F26/F28: Refuse silent fallback to os.link+unlink or lexists+os.replace."""
        cases = (
            ("missing_primitive", False, None, "unavailable"),
            ("renameat2_EINVAL", lambda *_: -1, errno.EINVAL, "unsupported"),
            ("renameat2_ENOSYS", lambda *_: -1, errno.ENOSYS, "unsupported"),
            ("renameat2_EOPNOTSUPP", lambda *_: -1, errno.EOPNOTSUPP, "unsupported"),
        )
        for label, fake_fn, err_code, pattern in cases:
            for is_dir in (False, True):
                with self.subTest(case=label, is_dir=is_dir):
                    base = self.fixture()
                    src = base / ("src_dir" if is_dir else "src_file")
                    dst = base / ("dst_dir" if is_dir else "dst_file")
                    if is_dir:
                        src.mkdir()
                        (src / "item.txt").write_bytes(b"payload")
                    else:
                        src.write_bytes(b"payload")
                    with patch.object(store.os, "name", "posix"), \
                            patch.object(store, "_linux_renameat2", return_value=fake_fn), \
                            patch.object(store.ctypes, "get_errno", return_value=err_code or 0), \
                            patch.object(store.os, "link", side_effect=AssertionError("os.link must not be called")), \
                            patch.object(store.os, "replace", side_effect=AssertionError("os.replace must not be called")):
                        with self.assertRaisesRegex(OSError, pattern):
                            store.replace(src, dst, vacant=True)
                    self.assertTrue(src.exists())
                    self.assertFalse(os.path.lexists(dst))

    def test_journal_publish_failure_on_unsupported_atomic_move_rolls_back_cleanly(self):
        """F28: Failing journal publish (pending -> history) restores all targets and leaves no history."""
        base = self.fixture()
        root = base / "state"
        real_move = store._move_vacant

        def fail_on_history_publish(source, destination):
            if Path(destination).parent == root / "history":
                raise OSError(errno.EINVAL, "Atomic no-clobber move unsupported on journal fs")
            return real_move(source, destination)

        with store.locked(root), patch.object(store, "_move_vacant", side_effect=fail_on_history_publish):
            with self.assertRaisesRegex(OSError, "unsupported"):
                store.transact(root, changes(base))
        self.assert_restored(base)

    def test_vacant_replace_preserves_empty_dir_unlike_check_then_replace(self):
        """F26 real-FS negative control: empty dir created after lexists is preserved by vacant move."""
        base = self.fixture()
        src, dst = base / "staged_dir", base / "target_dir"
        src.mkdir()
        (src / "new.txt").write_bytes(b"candidate")
        dst.mkdir()
        with self.assertRaisesRegex(ValueError, "appeared unexpectedly"):
            store.replace(src, dst, vacant=True)
        self.assertTrue(dst.is_dir())
        self.assertEqual(list(dst.iterdir()), [])
        self.assertTrue((src / "new.txt").is_file())

        # Negative control on POSIX (os.replace overwrites an empty dir on POSIX; Windows raises PermissionError).
        if os.name != "nt":
            neg_src, neg_dst = base / "neg_src", base / "neg_dst"
            neg_src.mkdir()
            (neg_src / "new.txt").write_bytes(b"candidate")
            self.assertFalse(os.path.lexists(neg_dst))
            neg_dst.mkdir()  # external empty dir created between lexists() and os.replace()
            os.replace(neg_src, neg_dst)
            self.assertEqual((neg_dst / "new.txt").read_bytes(), b"candidate")

    def test_streaming_signature_matches_files_fingerprint_including_dot_pyc(self):
        """F27: signature(tree) must equal ['tree', fingerprint(files(tree))] including literal '.pyc'."""
        base = self.fixture()
        tree = base / "tree"
        (tree / "nested" / "empty").mkdir(parents=True)
        (tree / "__pycache__").mkdir()
        (tree / "script.py").write_bytes(b"print(1)\n")
        (tree / "cache.pyc").write_bytes(b"ignored bytecode")
        (tree / "nested" / "module.pyc").write_bytes(b"ignored nested bytecode")
        (tree / "__pycache__" / "script.cpython-313.pyc").write_bytes(b"ignored pycache")
        (tree / ".env.pyc").write_bytes(b"ignored dotfile with .pyc suffix")
        (tree / ".hidden").write_bytes(b"included hidden file")
        (tree / ".pyc").write_bytes(b"version-1")
        (tree / "nested" / ".pyc").write_bytes(b"nested-v1")

        expected_v1 = ["tree", store.fingerprint(store.files(tree))]
        actual_v1 = store.signature(tree)
        self.assertEqual(actual_v1, expected_v1)
        self.assertIn(".pyc", store.files(tree))
        self.assertIn("nested/.pyc", store.files(tree))
        self.assertNotIn("cache.pyc", store.files(tree))
        self.assertNotIn(".env.pyc", store.files(tree))

        # Mutating literal '.pyc' must change both files/fingerprint and streaming signature.
        (tree / ".pyc").write_bytes(b"version-2")
        expected_v2 = ["tree", store.fingerprint(store.files(tree))]
        actual_v2 = store.signature(tree)
        self.assertEqual(actual_v2, expected_v2)
        self.assertNotEqual(actual_v1, actual_v2)

        # Mutating ignored bytecode must change neither.
        (tree / "cache.pyc").write_bytes(b"changed bytecode")
        (tree / ".env.pyc").write_bytes(b"changed dotfile bytecode")
        self.assertEqual(store.signature(tree), actual_v2)


if __name__ == "__main__":
    base = Path(sys.argv[1])
    if sys.argv[2] == "lock":
        sys.exit(try_writer(base))
    crash_worker(base, sys.argv[2], int(sys.argv[3]))
