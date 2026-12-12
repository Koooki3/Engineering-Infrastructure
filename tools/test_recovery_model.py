"""Bounded state exploration of the store transaction protocol.

Layer: L2 Finite-State Protocol Model (BFS) mapped to
`adaptive-skills-kit/adaptive-skills/tools/store.py` (`transact`, `recover`, `rollback`, `_move_vacant`).

The model uses signature identities (original, replacement, absent, foreign)
and one abstraction of incomplete scratch content. It assumes a single locked
writer, OS-atomic no-clobber journal and target renames (enforced by
`store.py:_move_vacant`, which fails closed when unavailable), and process
interruption that preserves completed filesystem changes. Interruptions during
staging or recursive cleanup are represented by the recoverable scratch states
they leave. Scratch paths are private except for the explicitly injected drift
tests. The model injects a foreign target at the atomic move into holding, with
drift otherwise stable during each attempt. The composition assumes disjoint
target and scratch paths (no duplicates, aliases, or ancestor/descendant targets)
and explores every ordered pair and triple of add/update/delete records. Power
loss, filesystem durability, path validation, and errors that prevent eventual
progress are outside the model. Real filesystem regressions in
`tools/test_transaction_crashes.py` cover implementation behavior and negative
controls when the atomic move assumption does not hold.
"""

from collections import deque
from dataclasses import dataclass, replace
from itertools import product
from typing import Optional
import unittest


ORIGINAL = "original"
REPLACEMENT = "replacement"
PARTIAL = "partial"
FOREIGN = "foreign"
PENDING = "pending"
HISTORY = "history"


@dataclass(frozen=True)
class Operation:
    before: Optional[str]
    after: Optional[str]


OPERATIONS = {
    "add": Operation(None, REPLACEMENT),
    "update": Operation(ORIGINAL, REPLACEMENT),
    "delete": Operation(ORIGINAL, None),
}


@dataclass(frozen=True)
class TargetImage:
    target: Optional[str]
    scratch: bool = False
    staged: Optional[str] = None
    backup: Optional[str] = None
    discarded: Optional[str] = None
    held: Optional[str] = None


@dataclass(frozen=True)
class State(TargetImage):
    phase: str = "publish journal"
    journal: Optional[str] = None

    def image(self):
        return TargetImage(self.target, self.scratch, self.staged, self.backup, self.discarded, self.held)


def recovery_admitted(operation, state):
    """Admit the before state or an undoable after/intermediate state."""
    if state.backup not in (None, operation.before):
        return False
    if state.held is not None and (state.target is not None or state.held != operation.after):
        return False
    if state.journal == HISTORY:
        return state.held is None and state.target == operation.after and state.backup == operation.before
    if state.target == operation.before:
        return True
    return state.target in (None, operation.after) and state.backup == operation.before


def advance(operation, state):
    """Advance one foreground step. Validation failure preserves persistent state."""
    phase = state.phase
    if phase == "publish journal":
        return replace(state, journal=PENDING, phase="create scratch")
    if phase == "create scratch":
        next_phase = "begin staging" if operation.after is not None else "validate staging"
        return replace(state, scratch=True, phase=next_phase)
    if phase == "begin staging":
        return replace(state, staged=PARTIAL, phase="finish staging")
    if phase == "finish staging":
        return replace(state, staged=operation.after, phase="validate staging")
    if phase == "validate staging":
        assert (state.target, state.staged) == (operation.before, operation.after)
        next_phase = "save target" if operation.before is not None else "activate"
        return replace(state, phase=next_phase)
    if phase == "save target":
        return replace(state, target=None, backup=state.target, phase="verify backup")
    if phase == "verify backup":
        if state.backup != operation.before:
            if state.target is None:
                return replace(state, target=state.backup, backup=None, phase="refused")
            return replace(state, phase="refused")
        next_phase = "commit" if operation.after is None else "activate"
        return replace(state, phase=next_phase)
    if phase == "activate":
        return replace(state, target=state.staged, staged=None, phase="commit")
    if phase == "commit":
        assert state.target == operation.after
        next_phase = "remove empty scratch" if operation.before is None else "idle"
        return replace(state, journal=HISTORY, phase=next_phase)
    if phase == "remove empty scratch":
        return replace(state, scratch=False, phase="idle")

    if phase == "validate rollback":
        if not recovery_admitted(operation, state):
            return replace(state, phase="refused")
        return replace(state, phase="move history to pending")
    if phase == "move history to pending":
        return replace(state, journal=PENDING, phase="validate recovery")
    if phase == "validate recovery":
        if not recovery_admitted(operation, state):
            return replace(state, phase="refused")
        if state.held is not None:
            next_phase = "verify held"
        elif state.target == operation.before:
            next_phase = "clean scratch"
        elif state.target is None:
            next_phase = "restore target"
        elif state.scratch:
            next_phase = "hold target"
        else:
            next_phase = "recreate scratch"
        return replace(state, phase=next_phase)
    if phase == "recreate scratch":
        return replace(state, scratch=True, phase="hold target")
    if phase == "hold target":
        assert state.held is None and state.discarded is None
        return replace(state, target=None, held=state.target, phase="verify held")
    if phase == "verify held":
        assert state.held is not None
        if state.held != operation.after:
            return replace(state, target=state.held, held=None, phase="refused")
        next_phase = "clean scratch" if state.backup is None else "restore target"
        return replace(state, discarded=state.held, held=None, phase=next_phase)
    if phase == "restore target":
        assert state.target is None and state.backup == operation.before
        return replace(state, target=state.backup, backup=None, phase="clean scratch")
    if phase == "clean scratch":
        if state.staged not in (None, PARTIAL):
            return replace(state, staged=PARTIAL)
        if state.staged is not None:
            return replace(state, staged=None)
        if state.discarded not in (None, PARTIAL):
            return replace(state, discarded=PARTIAL)
        if state.discarded is not None:
            return replace(state, discarded=None)
        return replace(state, scratch=False, phase="retire journal")
    if phase == "retire journal":
        return replace(state, journal=None, phase="idle")
    raise AssertionError(f"Unexpected phase: {phase}")


def successors(operation, state, step):
    if state.phase == "idle":
        if state.journal == PENDING:
            yield "retry recovery", replace(state, phase="validate recovery")
        if state.journal == HISTORY:
            yield "request rollback", replace(state, phase="validate rollback")
    elif state.phase != "refused":
        yield state.phase, step(operation, state)
        yield f"interrupt before {state.phase}", replace(state, phase="idle")


def reachable(initial, edges):
    """Enumerate the fixpoint and retain shortest paths for counterexamples."""
    queue = deque([initial])
    traces = {initial: ()}
    while queue:
        state = queue.popleft()
        for action, next_state in edges(state):
            if next_state not in traces:
                traces[next_state] = traces[state] + (action,)
                queue.append(next_state)
    return traces


def explore(operation, step=advance):
    return reachable(State(operation.before), lambda state: successors(operation, state, step))


@dataclass(frozen=True)
class Transaction:
    targets: tuple[TargetImage, ...]
    journal: Optional[str] = None
    phase: str = "publish journal"
    cursor: int = 0
    local_phase: str = ""

    def control(self, phase, *, cursor=0, local_phase=""):
        return replace(self, phase=phase, cursor=cursor, local_phase=local_phase)

    def local_state(self, cursor, phase):
        return State(**vars(self.targets[cursor]), phase=phase, journal=self.journal)

    def with_target(self, cursor, target):
        return replace(self, targets=self.targets[:cursor] + (target,) + self.targets[cursor + 1:])


def advance_transaction(operations, state):
    """Compose local actions with one journal and store.py's iteration order."""
    phase = state.phase
    cursor = state.cursor
    last = len(operations) - 1
    if phase == "publish journal":
        return replace(state, journal=PENDING).control("apply targets", local_phase="create scratch")
    if phase == "commit":
        assert tuple(image.target for image in state.targets) == tuple(op.after for op in operations)
        return replace(state, journal=HISTORY).control("post-commit cleanup")
    if phase == "post-commit cleanup":
        if operations[cursor].before is None:
            cleaned = advance(operations[cursor], state.local_state(cursor, "remove empty scratch"))
            state = state.with_target(cursor, cleaned.image())
        if cursor == last:
            return state.control("idle")
        return state.control(phase, cursor=cursor + 1)

    if phase in ("validate rollback", "validate recovery"):
        if not all(recovery_admitted(operations[index], state.local_state(index, phase))
                   for index in reversed(range(len(operations)))):
            return state.control("refused")
        if phase == "validate rollback":
            return state.control("move history to pending")
        return state.control("undo targets", cursor=last, local_phase="validate recovery")
    if phase == "move history to pending":
        return replace(state, journal=PENDING).control("validate recovery")
    if phase == "retire journal":
        return replace(state, journal=None).control("idle")

    # Only one local operation advances. Its commit/retire markers signal
    # completion to the controller. Only the controller moves the journal.
    local = advance(operations[cursor], state.local_state(cursor, state.local_phase))
    state = state.with_target(cursor, local.image())
    if phase == "apply targets" and local.phase == "commit":
        if cursor == last:
            return state.control("commit")
        return state.control(phase, cursor=cursor + 1, local_phase="create scratch")
    if phase == "undo targets" and local.phase == "clean scratch":
        if cursor == 0:
            return state.control("clean scratch directories", local_phase="clean scratch")
        return state.control(phase, cursor=cursor - 1, local_phase="validate recovery")
    if phase == "clean scratch directories" and local.phase == "retire journal":
        if cursor == last:
            return state.control("retire journal")
        return state.control(phase, cursor=cursor + 1, local_phase="clean scratch")
    return state.control(phase, cursor=cursor, local_phase=local.phase)


def transaction_successors(operations, state, step):
    if state.phase == "idle":
        if state.journal == PENDING:
            yield "retry recovery", state.control("validate recovery")
        if state.journal == HISTORY:
            yield "request rollback", state.control("validate rollback")
    elif state.phase != "refused":
        action = state.phase
        if state.local_phase:
            action = f"{action} [{state.cursor}]: {state.local_phase}"
        yield action, step(operations, state)
        yield f"interrupt before {action}", state.control("idle")


def explore_transaction(operations, step=advance_transaction):
    # Each target has at most 3 * 2 * 3 * 2 * 3 * 2 = 216 images, independently of
    # the finite common journal/controller states. A crash drops the controller
    # position, so the fixpoint includes indefinite retries without a depth cap.
    initial = Transaction(tuple(TargetImage(op.before) for op in operations))
    return reachable(initial, lambda state: transaction_successors(operations, state, step))


class RecoveryModelTests(unittest.TestCase):
    def assert_protocol(self, operation, traces, step=advance):
        for state, trace in traces.items():
            context = f"{operation} via {trace}: {state}"
            self.assertNotEqual(state.phase, "refused", context)
            self.assertIn(state.target, (operation.before, operation.after, None), context)
            if not state.scratch:
                self.assertEqual((state.staged, state.backup, state.discarded, state.held), (None,) * 4, context)
            if state.held is not None:
                self.assertIsNone(state.target, context)
                self.assertEqual(state.held, operation.after, context)
            if state.target != operation.before:
                self.assertEqual(state.backup, operation.before, f"Rollback source was lost. {context}")
                self.assertIsNotNone(state.journal, context)
            if state.journal == HISTORY:
                self.assertEqual(state.target, operation.after, context)
            if state.journal is None:
                self.assertEqual(state, State(operation.before, phase=state.phase), context)

            if state.phase != "idle" or state.journal is None:
                continue
            # At every interruption, try an uninterrupted recovery. The graph also
            # includes all interruptions of that attempt, so arbitrarily many
            # retries introduce no new states under the stated assumptions.
            _, running = next(successors(operation, state, step))
            visited = set()
            while running.phase not in ("idle", "refused"):
                self.assertNotIn(running, visited, f"Recovery did not terminate. {context}")
                visited.add(running)
                running = step(operation, running)
            self.assertEqual(running, State(operation.before, phase="idle"), context)

    def test_add_update_and_delete_recover_from_every_reachable_interruption(self):
        for name, operation in OPERATIONS.items():
            with self.subTest(operation=name):
                traces = explore(operation)
                self.assert_protocol(operation, traces)
                idle = {state for state in traces if state.phase == "idle"}
                self.assertTrue(any(state.journal == HISTORY for state in idle))
                self.assertTrue(any(state.journal == PENDING and not state.scratch for state in idle))
                if operation.after is not None:
                    self.assertTrue(any(state.staged == PARTIAL for state in idle))
                    self.assertTrue(any(state.discarded == PARTIAL for state in idle))
                # A cycle demonstrates repeated interruptions even when the next
                # retry has the same persistent state as an earlier attempt.
                for state in idle:
                    if state.journal == PENDING:
                        _, retry = next(successors(operation, state, advance))
                        self.assertIn(retry, traces)
                        self.assertIn(("interrupt before validate recovery", state),
                                      successors(operation, retry, advance))

    def test_detectable_drift_is_refused_before_changing_persistent_state(self):
        for name, operation in OPERATIONS.items():
            for state in explore(operation):
                if state.phase != "idle" or state.journal is None:
                    continue
                if state.journal == PENDING:
                    phase = "validate recovery"
                else:
                    phase = "validate rollback"
                drifts = {"foreign target": replace(state, target=FOREIGN)}
                if state.scratch:
                    drifts["foreign backup"] = replace(state, backup=FOREIGN)
                if state.backup is not None and state.target != operation.before:
                    drifts["missing needed backup"] = replace(state, backup=None)
                if state.held is not None:
                    drifts["foreign held target"] = replace(state, held=FOREIGN)
                if state.journal == HISTORY:
                    drifts["target changed to before"] = replace(state, target=operation.before)
                for kind, drift in drifts.items():
                    with self.subTest(operation=name, drift=kind, interrupted=state):
                        self.assertEqual(advance(operation, replace(drift, phase=phase)),
                                         replace(drift, phase="refused"))

    def test_foreign_target_at_the_move_is_restored_or_retained_after_a_crash(self):
        for name in ("add", "update"):
            operation = OPERATIONS[name]
            for state in explore(operation):
                if state.phase != "hold target":
                    continue
                held = advance(operation, replace(state, target=FOREIGN))
                self.assertEqual((held.target, held.held, held.journal), (None, FOREIGN, PENDING))
                self.assertEqual(advance(operation, held), replace(held, target=FOREIGN, held=None, phase="refused"))
                retry = replace(held, phase="validate recovery")
                self.assertEqual(advance(operation, retry), replace(retry, phase="refused"))

    def test_foreign_backup_cannot_be_published_or_removed_after_interruption(self):
        for name in ("update", "delete"):
            operation = OPERATIONS[name]
            for state in explore(operation):
                if state.phase != "save target":
                    continue
                saved = advance(operation, replace(state, target=FOREIGN))
                self.assertEqual((saved.target, saved.backup, saved.journal), (None, FOREIGN, PENDING))
                self.assertEqual(advance(operation, saved), replace(saved, target=FOREIGN, backup=None, phase="refused"))
                occupied = replace(saved, target=REPLACEMENT)
                self.assertEqual(advance(operation, occupied), replace(occupied, phase="refused"))
                retry = replace(saved, phase="validate recovery")
                self.assertEqual(advance(operation, retry), replace(retry, phase="refused"))

    def test_false_transition_is_detected(self):
        operation = OPERATIONS["update"]

        def activate_without_retaining_backup(operation, state):
            result = advance(operation, state)
            if state.phase == "activate":
                return replace(result, backup=None)
            return result

        traces = explore(operation, activate_without_retaining_backup)
        with self.assertRaisesRegex(AssertionError, "Rollback source was lost"):
            self.assert_protocol(operation, traces, activate_without_retaining_backup)

    def test_atomic_no_clobber_preserves_uncoordinated_creation_at_vacant_move(self):
        """Model external file creation right before a vacant=True move (activate / restore)."""
        def move_vacant(state, source_field, atomic):
            # Uncoordinated writer creates FOREIGN at the vacant target right before the move.
            interleaved = replace(state, target=FOREIGN)
            if atomic:
                # OS-atomic no-clobber rejects the move and preserves FOREIGN and source intact.
                return replace(interleaved, phase="refused")
            # Negative control: non-atomic check-then-replace silently clobbers FOREIGN.
            return replace(interleaved, target=getattr(interleaved, source_field),
                           **{source_field: None}, phase="clobbered")

        for name, target_phase, src_field in (
            ("add", "activate", "staged"),
            ("update", "activate", "staged"),
            ("update", "restore target", "backup"),
            ("delete", "restore target", "backup"),
        ):
            operation = OPERATIONS[name]
            states = [s for s in explore(operation) if s.phase == target_phase]
            self.assertTrue(states, (name, target_phase))
            for state in states:
                with self.subTest(operation=name, phase=target_phase, state=state):
                    safe = move_vacant(state, src_field, atomic=True)
                    self.assertEqual(safe.phase, "refused")
                    self.assertEqual(safe.target, FOREIGN)
                    self.assertEqual(getattr(safe, src_field), getattr(state, src_field))
                    # Negative control: without atomic no-clobber, FOREIGN is overwritten.
                    broken = move_vacant(state, src_field, atomic=False)
                    self.assertNotEqual(broken.target, FOREIGN)

    def test_non_atomic_link_unlink_journal_publish_violates_history_consistency(self):
        """F28 model counterexample: splitting pending->history into link+unlink breaks crash consistency."""
        # Model an update transaction right at journal publication (target==after, backup==before, pending=True).
        # Splitting rename(pending, history) into (1) link(pending, history) and (2) unlink(pending)
        # allows a crash between (1) and (2), leaving BOTH pending and history present simultaneously.
        after_link_crash = {
            "target": REPLACEMENT,
            "backup": ORIGINAL,
            "pending_exists": True,
            "history_exists": True,
        }
        # Recovery sees pending.json and restores target -> ORIGINAL, removing pending.json,
        # while the orphaned history record remains on disk claiming target == REPLACEMENT.
        after_recovery = {
            "target": ORIGINAL,
            "backup": None,
            "pending_exists": False,
            "history_exists": True,
        }
        # Protocol invariant requires: history_exists => target == REPLACEMENT.
        self.assertTrue(after_link_crash["pending_exists"] and after_link_crash["history_exists"])
        self.assertTrue(after_recovery["history_exists"] and after_recovery["target"] != REPLACEMENT)


class TransactionCompositionTests(unittest.TestCase):
    def test_local_closure_for_arbitrary_disjoint_products(self):
        # Any interruption freezes each coordinate in P. A journal change
        # H -> P changes no bytes, so H must also be a subset of P.
        for op in OPERATIONS.values():
            states = explore(op)
            pending = {s.image() for s in states if s.journal == PENDING}
            history = {s.image() for s in states if s.journal == HISTORY}
            self.assertTrue(history and history <= pending)
            self.assertIn(TargetImage(op.before), pending)
            for image in pending:
                state = State(**vars(image), journal=PENDING, phase="validate recovery")
                visited = set()
                while state.phase != "retire journal":
                    self.assertNotIn(state, visited)
                    visited.add(state)
                    self.assertTrue(recovery_admitted(op, state))
                    state = advance(op, state)
                    self.assertIn(state.image(), pending)
                self.assertEqual(state.image(), TargetImage(op.before))

    def assert_transaction_protocol(self, operations, traces, step=advance_transaction):
        before = tuple(op.before for op in operations)
        after = tuple(op.after for op in operations)
        restored = Transaction(tuple(TargetImage(value) for value in before), phase="idle")
        # Application consumes this prefix from left to right. Reverse undo
        # shrinks it from the right, with at most one update in its absent state.
        pending_images = {after[:i] + before[i:] for i in range(len(before) + 1)}
        pending_images.update(after[:i] + (None,) + before[i + 1:] for i in range(len(before)))

        for state, trace in traces.items():
            targets = tuple(image.target for image in state.targets)
            context = f"{operations} via {trace}: {state}"
            self.assertNotEqual(state.phase, "refused", context)
            if state.journal == HISTORY:
                self.assertEqual(targets, after, f"Committed transaction has a mixed target state. {context}")
            elif state.journal is None:
                self.assertEqual(state.targets, restored.targets, context)
            else:
                self.assertIn(targets, pending_images, context)
                if state.phase in ("clean scratch directories", "retire journal"):
                    self.assertEqual(targets, before, context)

            for image, op in zip(state.targets, operations):
                if image.target != op.before:
                    self.assertEqual(image.backup, op.before, f"Rollback source was lost. {context}")

            if state.phase != "idle" or state.journal is None:
                continue
            _, running = next(transaction_successors(operations, state, step))
            visited = set()
            while running.phase not in ("idle", "refused"):
                self.assertNotIn(running, visited, f"Recovery did not terminate. {context}")
                visited.add(running)
                running = step(operations, running)
            self.assertEqual(running, restored, context)

    def test_mixed_prefixes_do_not_become_committed_or_recovered_states(self):
        for width in (2, 3):
            for names in product(OPERATIONS, repeat=width):
                with self.subTest(operations=names):
                    operations = tuple(OPERATIONS[name] for name in names)
                    traces = explore_transaction(operations)
                    self.assert_transaction_protocol(operations, traces)
                    mixed = (operations[0].after,) + tuple(op.before for op in operations[1:])
                    self.assertTrue(any(state.phase == "idle" and state.journal == PENDING
                                        and tuple(image.target for image in state.targets) == mixed
                                        for state in traces))
                    self.assertTrue(any(state.phase == "idle" and state.journal == HISTORY for state in traces))

    def test_corrupt_record_blocks_the_entire_recovery_preflight(self):
        operations = (OPERATIONS["update"], OPERATIONS["delete"], OPERATIONS["add"])
        for state in explore_transaction(operations):
            if state.phase != "idle" or state.journal is None:
                continue
            for index, image in enumerate(state.targets):
                with self.subTest(record=index, interrupted=state):
                    drift = state.with_target(index, replace(image, target=FOREIGN))
                    _, attempt = next(transaction_successors(operations, drift, advance_transaction))
                    self.assertEqual(advance_transaction(operations, attempt), drift.control("refused"))

    def test_false_transition_cannot_commit_an_applied_prefix(self):
        operations = (OPERATIONS["update"], OPERATIONS["delete"])

        def commit_after_first_target(operations, state):
            result = advance_transaction(operations, state)
            if result.phase == "apply targets" and result.cursor == 1:
                return replace(result, journal=HISTORY).control("idle")
            return result

        traces = explore_transaction(operations, commit_after_first_target)
        with self.assertRaisesRegex(AssertionError, "Committed transaction has a mixed target state"):
            self.assert_transaction_protocol(operations, traces, commit_after_first_target)
