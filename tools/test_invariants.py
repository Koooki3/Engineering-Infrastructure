"""Bounded invariant checks, protocol models, counterexamples, and real-impl controls.

Explicit verification layers (do NOT conflate across layers):
  - L1 Spec Formula Enumeration: checks internal consistency of abstract admission/scope
    formulas (I01-I05, I06 formula, I14 formula). Does NOT prove runtime or LLM compliance.
  - L2 Finite-State Protocol Model (BFS): explores bounded state machines with crash
    interleavings and negative controls (I15 worktree archive, I16 deploy recovery, I17
    two-writer append_evidence). Holds only under stated atomicity/locking assumptions.
  - Math / Protocol Counterexamples: explicit witnesses for known non-invariants (I07 ABA,
    48-bit hash suffix pigeonhole non-injectivity, I11 double-read snapshot drift).
  - L3 Real Implementation Checks: invokes actual EI modules (`ewk.py`, `store.py`) to
    verify implementation-level enforcement and negative controls (F27 `.pyc`, I06 `ewk check`).
"""

from collections import deque
import contextlib
from dataclasses import dataclass, replace
import io
from itertools import product
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "engineering-workflow-kit" / "engineering-workflow" / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "adaptive-skills-kit" / "adaptive-skills" / "tools"))

import ewk
import lifecycle
import store


class InspectionInvariants(unittest.TestCase):
    def test_declared_text_cannot_silently_become_binary(self):
        for ext in ewk.TEXT_EXTS:
            name = "sample" + ext
            for blob in (b"\xff", b"x\0", b"\xfe\xff", b"\xff\xfe", b"\0\0\xfe\xff", b"\xff\xfe\0\0", b"ok\n"):
                errors = ewk.guard_findings({name}, [], [], "", lambda _: blob)
                self.assertEqual(bool(errors), blob != b"ok\n", (ext, blob))

    def test_git_records_consume_rename_source_as_data(self):
        header = b"# branch.oid (initial)\0# branch.head new\0"
        rows = (b"? untracked\0", b"1 M file\0", b"2 R dest\0# stash 9\0", b"2 R dest\x002 file\0")
        for size in range(6):
            for seq in product(rows, repeat=size):
                self.assertEqual(lifecycle.parse_status(header + b"".join(seq)), (None, "new", 0, size))
        for truncated in (b"", header + b"2 R dest\0"):
            with self.assertRaises(ValueError):
                lifecycle.parse_status(truncated)

    def test_reset_is_consumed_once(self):
        statements = {"r": "$global:LASTEXITCODE = 0\n", "c": "& $exe\n",
                      "n": "echo ok # $LASTEXITCODE = 0\n"}
        for size in range(7):
            for trace in product(statements, repeat=size):
                code = "".join(statements[op] for op in trace)
                segments = "".join(trace).split("c")[:-1]
                self.assertEqual(ewk._missing_reset(code), any("r" not in s for s in segments), trace)


def bfs(initial, edges):
    queue = deque([initial])
    traces = {initial: ()}
    while queue:
        state = queue.popleft()
        for label, nxt in edges(state):
            if nxt not in traces:
                traces[nxt] = traces[state] + (label,)
                queue.append(nxt)
    return traces


class AuthorizationAndScopeInvariantTests(unittest.TestCase):
    """[L1 Spec Formula Enumeration] Internal consistency of I01-I05 (6,400 + 98 + 64 states).

    Source mapping: None (specification-level policy matrix; no runtime policy engine in EI
    enforces these route letters). Does NOT prove agent/LLM adherence at runtime.
    """

    OPS = {
        "A": ("global",), "B": (), "C": ("local", "deploy"), "D": (),
        "E": ("local", "remote", "deploy"), "F": ("local", "remote", "deploy"),
        "G": ("clean",), "H": ("local", "remote", "deploy", "clean", "global"),
        "I": (), "J": (),
    }

    def allowed(self, route, action, auth, owns, ready, pending, paused, safe, policy):
        return action in self.OPS[route] and all((auth, owns, ready, not pending, not paused, safe, policy))

    def test_authorization_and_route_monotonicity(self):
        count = 0
        for route, action, bits in product(
            self.OPS, ("local", "remote", "deploy", "clean", "global"), product((False, True), repeat=7)
        ):
            auth, owns, ready, pending, paused, safe, policy = bits
            ans = self.allowed(route, action, *bits)
            if ans:
                self.assertTrue(auth and owns and ready and not pending and not paused and safe and policy)
                self.assertNotIn(route, "BDIJ")
                if route == "G":
                    self.assertEqual(action, "clean")
            count += 1
        self.assertEqual(count, 6400)
        # Negative control: ignoring authorization admits unauthorized remote/global mutations.
        self.assertTrue("global" in self.OPS["A"] and not self.allowed("A", "global", False, True, True, False, False, True, True))

    def test_disjoint_write_ownership_and_pause_absorption(self):
        ownership_cases = 0
        for a, b, held in product(range(1, 8), range(1, 8), (False, True)):
            grant = not held or not (a & b)
            self.assertFalse(held and grant and (a & b))
            ownership_cases += 1
        self.assertEqual(ownership_cases, 98)

        pause_cases = 0
        for paused, pending, auth, verified, req in product(
            (False, True), (False, True), (False, True), (False, True),
            ("pause", "continue", "recover", "write"),
        ):
            after_pause = True if req == "pause" else (False if req == "continue" and auth else paused)
            after_pending = pending and not (req == "recover" and auth and verified)
            write = req == "write" and auth and not paused and not pending
            self.assertFalse(write and (paused or pending or not auth))
            if req == "pause":
                self.assertTrue(after_pause and not write)
            if pending and not after_pending:
                self.assertTrue(auth and verified and req == "recover")
            pause_cases += 1
        self.assertEqual(pause_cases, 64)


@dataclass(frozen=True)
class AppendWriter:
    phase: str = "idle"  # idle | read | locked | checked | written | done | failed
    seen: tuple = ()


@dataclass(frozen=True)
class AppendState:
    committed: tuple = ()
    tmp_owner: int = -1  # -1 = absent, 0/1 = writer id holding exclusive .tmp
    tmp_payload: tuple = ()
    writers: tuple = (AppendWriter(), AppendWriter())


def append_edges(state, *, recheck=True):
    """Two-writer interleaving model of ewk.py:append_evidence with crashes."""
    for wid in (0, 1):
        w = state.writers[wid]
        rec = f"r{wid}"

        def upd(new_w, **kw):
            ws = list(state.writers)
            ws[wid] = new_w
            return replace(state, writers=tuple(ws), **kw)

        if w.phase == "idle":
            yield f"w{wid}:read", upd(AppendWriter("read", state.committed))
        elif w.phase == "read":
            if state.tmp_owner == -1:
                yield f"w{wid}:create_tmp", upd(AppendWriter("locked", w.seen), tmp_owner=wid, tmp_payload=())
            else:
                yield f"w{wid}:tmp_exists_fail", upd(AppendWriter("failed", w.seen))
        elif w.phase == "locked":
            if recheck and state.committed != w.seen:
                yield f"w{wid}:recheck_fail_unlink", upd(AppendWriter("failed", w.seen), tmp_owner=-1, tmp_payload=())
            else:
                yield f"w{wid}:check_ok", upd(AppendWriter("checked", w.seen))
            yield f"w{wid}:crash_locked", upd(AppendWriter("failed", w.seen))  # stale .tmp remains
        elif w.phase == "checked":
            yield f"w{wid}:write_tmp", upd(AppendWriter("written", w.seen), tmp_payload=w.seen + (rec,))
            yield f"w{wid}:crash_partial_write", upd(AppendWriter("failed", w.seen), tmp_payload=("PARTIAL",))
        elif w.phase == "written":
            yield f"w{wid}:atomic_replace", upd(AppendWriter("done", w.seen), committed=state.tmp_payload,
                                                tmp_owner=-1, tmp_payload=())
            yield f"w{wid}:crash_before_replace", upd(AppendWriter("failed", w.seen))


class EvidenceAcceptanceAndAppendModelTests(unittest.TestCase):
    """[L1 Formula + L2 BFS] I06 acceptance formula (6,912 states) and I17 append_evidence BFS.

    Source mapping: `ewk.py:cmd_check` (L3 tested in RealImplementationInvariantTests) and
    `ewk.py:append_evidence` (two-writer BFS assumes atomic `os.replace` and exclusive O_CREAT|O_EXCL `.tmp`).
    Failure boundary: external direct edits bypassing `append_evidence`, file aliases, power loss.
    """

    def test_acceptance_never_passes_on_empty_stale_untrusted_or_non_pass(self):
        statuses = ("PASS", "FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE", "PENDING")
        count = 0
        for mask, outcomes, fresh, trusted in product(
            product((0, 1), repeat=3), product(statuses, repeat=3), (False, True), (False, True)
        ):
            required = [i for i, v in enumerate(mask) if v]
            ok = bool(required) and fresh and trusted and all(outcomes[i] == "PASS" for i in required)
            if ok:
                self.assertTrue(required and fresh and trusted)
                self.assertTrue(all(outcomes[i] == "PASS" for i in required))
            count += 1
        self.assertEqual(count, 6912)

    def test_append_evidence_preserves_prefix_monotonicity_under_concurrency_and_crashes(self):
        traces = bfs(AppendState(), lambda s: append_edges(s, recheck=True))
        self.assertGreater(len(traces), 20)
        for state, trace in traces.items():
            # Every committed sequence has only valid records (never PARTIAL) and no lost completed writers.
            self.assertNotIn("PARTIAL", state.committed, trace)
            for wid, w in enumerate(state.writers):
                if w.phase == "done":
                    self.assertIn(f"r{wid}", state.committed, f"Lost committed record r{wid}: {trace}")
            # Transition-level prefix monotonicity: any successor preserves committed as a prefix.
            for label, nxt in append_edges(state, recheck=True):
                self.assertEqual(nxt.committed[:len(state.committed)], state.committed,
                                 f"Prefix violated at {label} via {trace}")

    def test_append_evidence_negative_control_without_recheck_loses_committed_record(self):
        traces = bfs(AppendState(), lambda s: append_edges(s, recheck=False))
        lost = [
            (s, t) for s, t in traces.items()
            if any(w.phase == "done" and f"r{i}" not in s.committed for i, w in enumerate(s.writers))
        ]
        self.assertTrue(lost, "Expected counterexample trace losing a committed record when recheck is dropped")


@dataclass(frozen=True)
class CleanupState:
    phase: str = "READY"         # READY | ARCHIVING | ARCHIVED | BLOCKED
    archive_ref: bool = False
    commit_reachable: bool = True
    dir_exists: bool = True
    git_registered: bool = True
    clean: bool = True
    private_ref_matches: bool = True


def cleanup_edges(state, *, check_reachable=True):
    """Finite-state model of lifecycle.py worktree archival/cleanup with crashes."""
    if state.phase == "READY":
        if not (state.clean and state.private_ref_matches):
            yield "refuse_unclean_or_foreign", replace(state, phase="BLOCKED")
            return
        if not state.archive_ref:
            yield "create_archive_ref", replace(state, archive_ref=True)
            return
        if check_reachable and not state.commit_reachable:
            yield "refuse_unreachable_archive", replace(state, phase="BLOCKED")
            return
        yield "mark_archiving", replace(state, phase="ARCHIVING")
    elif state.phase == "ARCHIVING":
        if state.dir_exists and state.git_registered:
            if not (state.clean and state.private_ref_matches):
                yield "block_drifted_before_remove", replace(state, phase="BLOCKED")
                return
            yield "remove_worktree_atomic", replace(state, dir_exists=False, git_registered=False)
            yield "crash_half_removed_dir_gone", replace(state, dir_exists=False, git_registered=True)
        elif state.dir_exists != state.git_registered:
            # Inconsistent Git registration vs directory must block and retain records.
            yield "block_inconsistent_state", replace(state, phase="BLOCKED")
        else:
            if check_reachable and not (state.archive_ref and state.commit_reachable):
                yield "block_missing_archive", replace(state, phase="BLOCKED")
                return
            yield "mark_archived", replace(state, phase="ARCHIVED")


class WorktreeCleanupAndArchiveModelTests(unittest.TestCase):
    """[L1 Formula + L2 BFS] I14 cleanup admissibility (256 states) and I15 archive recovery BFS.

    Source mapping: `lifecycle.py` worktree archival/cleanup (`test_project_lifecycle.py` covers L3).
    Assumptions: locked EI writer, no external mutation after release; Git half-removal blocks cleanly.
    """

    def test_cleanup_admissibility_requires_all_eight_guards(self):
        count = 0
        for bits in product((False, True), repeat=8):
            owner, auth, active, ref, unknown, drift, recoverable, archive = bits
            ok = owner and auth and not (active or ref or unknown or drift) and recoverable and archive
            if ok:
                self.assertTrue(owner and auth and recoverable and archive)
                self.assertFalse(active or ref or unknown or drift)
            count += 1
        self.assertEqual(count, 256)

    def test_worktree_archive_bfs_never_archives_dirty_foreign_inconsistent_or_unreachable(self):
        for clean, matches, reachable in product((False, True), repeat=3):
            init = CleanupState(clean=clean, private_ref_matches=matches, commit_reachable=reachable)
            traces = bfs(init, lambda s: cleanup_edges(s, check_reachable=True))
            for state, trace in traces.items():
                if state.phase == "ARCHIVED":
                    self.assertTrue(state.archive_ref and state.commit_reachable, trace)
                    self.assertTrue(state.clean and state.private_ref_matches, trace)
                    self.assertFalse(state.dir_exists or state.git_registered, trace)
                if not (clean and matches):
                    self.assertTrue(state.dir_exists and state.git_registered, trace)

    def test_worktree_archive_negative_control_without_reachability_allows_dangling_archive(self):
        init = CleanupState(clean=True, private_ref_matches=True, commit_reachable=False)
        traces = bfs(init, lambda s: cleanup_edges(s, check_reachable=False))
        dangling = [s for s in traces if s.phase == "ARCHIVED" and not s.commit_reachable]
        self.assertTrue(dangling, "Negative control must reach ARCHIVED with unreachable commit when check is skipped")


@dataclass(frozen=True)
class DeployRecoveryState:
    pending_journal: bool = True
    stable_matches_target: bool = False
    archive_ok: bool = True
    contract_ok: bool = True
    snapshot_ok: bool = True
    probe_matches: bool = False
    phase: str = "PUBLISHING"  # PUBLISHING | RECOVERED | BLOCKED


def deploy_recovery_edges(state, *, check_probe=True):
    """Finite-state model of lifecycle.py published deployment recovery (93460a4 / I16)."""
    if state.phase != "PUBLISHING":
        return
    if not state.stable_matches_target:
        yield "publish_stable_receipt", replace(state, stable_matches_target=True)
        # Crash before stable.json update: recovery must restore prior release, never declare published complete.
        yield "crash_before_publish_blocks_fast_complete", replace(state, phase="BLOCKED")
        return
    # Crash after stable.json update: fast completion allowed iff archive, contract, snapshot, and live probe all match.
    if state.archive_ok and state.contract_ok and state.snapshot_ok and (state.probe_matches or not check_probe):
        yield "clear_journal_verified", replace(state, pending_journal=False, phase="RECOVERED")
    else:
        yield "refuse_unverified_recovery", replace(state, phase="BLOCKED")


class DeploymentPublicationRecoveryModelTests(unittest.TestCase):
    """[L2 BFS] Verify I16: published deployment recovery clears journal iff runtime & snapshot verified.

    Source mapping: `lifecycle.py` deployment recovery (`test_project_lifecycle.py` covers L3).
    Assumptions: locked writer, atomic receipt replacement; power loss/media corruption out of scope.
    """

    def test_recovery_clears_journal_only_when_stable_archive_contract_snapshot_and_probe_match(self):
        for archive_ok, contract_ok, snapshot_ok, probe_ok in product((False, True), repeat=4):
            init = DeployRecoveryState(archive_ok=archive_ok, contract_ok=contract_ok,
                                       snapshot_ok=snapshot_ok, probe_matches=probe_ok)
            traces = bfs(init, lambda s: deploy_recovery_edges(s, check_probe=True))
            for state, trace in traces.items():
                if not state.pending_journal:
                    self.assertTrue(state.stable_matches_target and state.archive_ok
                                    and state.contract_ok and state.snapshot_ok and state.probe_matches, trace)

    def test_recovery_negative_control_without_probe_admits_stale_runtime(self):
        init = DeployRecoveryState(probe_matches=False)
        traces = bfs(init, lambda s: deploy_recovery_edges(s, check_probe=False))
        stale_cleared = [s for s in traces if not s.pending_journal and not s.probe_matches]
        self.assertTrue(stale_cleared, "Negative control must clear pending journal on stale runtime when probe is omitted")


class ExplicitCounterexampleTests(unittest.TestCase):
    """[Math / Protocol Counterexamples] Explicit witnesses for known non-invariants (I07, I11)."""

    def test_aba_endpoint_equality_and_48bit_hash_pigeonhole_counterexamples(self):
        # I07: Endpoint observation cannot distinguish A->B->A from A->A->A.
        self.assertEqual(("A", "B", "A")[::2], ("A", "A", "A")[::2])
        # I07: 12-hex-char (48-bit) dirty suffix cannot be injective on 7-byte (56-bit) payloads.
        self.assertGreater(2 ** 56, 2 ** 48)

    def test_double_read_snapshot_drift_counterexample(self):
        # I11: Planning from read_1 (A) while binding preimage signature from read_2 (B)
        # lets a subsequent commit overwrite B even though B was never parsed into the plan.
        disk = {"content": "A"}
        planned_from = disk["content"]
        # External edit occurs between read_1 and read_2:
        disk["content"] = "B"
        expected_sig = disk["content"]  # buggy second read binds B instead of A
        # Commit checks current == expected_sig (B == B -> True!) and overwrites B with plan derived from A.
        self.assertEqual(disk["content"], expected_sig)
        self.assertNotEqual(planned_from, disk["content"])


class RealImplementationInvariantTests(unittest.TestCase):
    """[L3 Real Implementation Checks] Direct execution of production EI modules with negative controls.

    Source mapping:
      - `ewk.py:cmd_check` (I06: real evidence acceptance rejects empty, non-PASS, bad exit_code, stale state)
      - `store.py:signature` / `store.py:files` / `store.py:_ignored_entry` (F27: exact filter equivalence)
    """

    def test_real_ewk_check_rejects_empty_non_pass_bad_exit_code_and_stale_records(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ev = root / "evidence.json"

            def run_check(records, *, require="t1"):
                ev.write_text(json.dumps({"records": records}), encoding="utf-8")
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    return ewk.main(["check", "--evidence", str(ev), "--repo", str(root),
                                     "--require", require, "--allow-unbound"])

            # Valid unbound PASS succeeds (positive control).
            valid = {"id": "t1", "cmd": ["python", "-V"], "exit_code": 0, "status": "PASS", "state": None}
            self.assertEqual(run_check([valid]), 0)
            # Every selector must name a PASS, even between consecutive delimiters.
            for length in range(1, 4):
                for ids in product(("t1", "missing", "", " "), repeat=length):
                    result = run_check([valid], require=",".join(ids))
                    self.assertEqual(result == 0, set(ids) == {"t1"}, ids)
            # Empty records must fail.
            self.assertNotEqual(run_check([]), 0)
            # Every non-PASS status must fail even if exit_code == 0.
            for bad_status in ("FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE", "PENDING"):
                with self.subTest(bad_status=bad_status):
                    self.assertNotEqual(run_check([{**valid, "status": bad_status}]), 0)
            # Malformed exit_code (bool/str/non-zero) with PASS status must fail.
            for bad_code in (1, True, "0", None):
                with self.subTest(bad_code=bad_code):
                    self.assertNotEqual(run_check([{**valid, "exit_code": bad_code}]), 0)
            # Stale state mismatch (non-null state in non-git dir where current state is None) must fail.
            self.assertNotEqual(run_check([{**valid, "state": "deadbeef+000000000000"}]), 0)

    def test_real_store_streaming_filter_matches_files_and_catches_endswith_bug(self):
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            (tree / ".pyc").write_bytes(b"dotfile-a")
            (tree / "mod.pyc").write_bytes(b"bytecode")
            # Negative control: naive name.endswith('.pyc') disagrees with Path.suffix == '.pyc' on '.pyc'.
            self.assertTrue(".pyc".endswith(".pyc"))
            self.assertEqual(Path(".pyc").suffix, "")
            self.assertFalse(store._ignored_entry(tree / ".pyc"))
            self.assertTrue(store._ignored_entry(tree / "mod.pyc"))
            # Real implementation equivalence across mutation of '.pyc'.
            sig1 = store.signature(tree)
            self.assertEqual(sig1, ["tree", store.fingerprint(store.files(tree))])
            (tree / ".pyc").write_bytes(b"dotfile-b")
            sig2 = store.signature(tree)
            self.assertEqual(sig2, ["tree", store.fingerprint(store.files(tree))])
            self.assertNotEqual(sig1, sig2)


if __name__ == "__main__":
    unittest.main()
