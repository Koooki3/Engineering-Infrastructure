# Changelog

## Research workflow safeguards and verification boundaries

- Reject UTF-16/32 BOMs and NUL bytes in recognized text inputs, including TeX, BibTeX, Lean and JSX. Require LF for shell scripts.
- Enable the reviewed instruction inventory in EI. Preserve PowerShell checks and exercise the same policy against exact Git blobs and local files.
- Add a runnable example of stale evidence in both READMEs and document the limits of the recovery model.

## Field-distilled guardrails and documentation refresh

- Extend `ewk.py guard` and `tools/verify_candidate.py` with PS 5.1 `$global:LASTEXITCODE = 0` reset checks around `& $...`, newly introduced UTF-8 BOM rejection on non-`.ps1` code/config files (preserving pre-existing base BOMs), LF-normalized `max_instruction_bytes` checks, and optional `strict_instruction_inventory` to reject unreviewed agent instruction files outside `instruction_files`.
- Extend `pr-authoring/tools/lint_pr_body.py` with built-in draft-leak checks (`PR 草稿`, `未推送`, `未开 PR`, `DO NOT MERGE`, `WIP DRAFT`) and repeatable `--forbid-regex` for project-specific forbidden patterns.
- Distill dual-project blinded ablation, integration re-verification, target-branch `base` verification, and Windows sandbox/isolated-desktop boundaries into `references/lessons.md`.
- Refresh `README.md`, `README.zh-CN.md`, `BOOTSTRAP.md`, `OPTIMIZE.md`, `engineering-workflow-kit/README.md`, and `pr-authoring-kit/README.md` to reflect current architecture, atomic filesystem requirements, verification commands, and measured evidence.

## PS 5.1 hygiene, instruction budget, and PR path lint (`2d79d28`)

- Add deterministic `.ps1` guardrails in `ewk.py guard` for mixed CRLF/LF line endings, `$ErrorActionPreference='Stop'` around native commands without scoped `'Continue'`, and fail-open `$null -eq $LASTEXITCODE -> 0`.
- Add optional `--max-instruction-bytes` / `.ewk.json` `max_instruction_bytes` and `instruction_files` enforcement in `ewk.py guard` and `tools/verify_candidate.py`.
- Harden `lint_pr_body.py` against forward-slash Windows drive paths and `U+FFFD` mojibake in titles and bodies.

## Atomic no-clobber transactions, CLI hot-path speedups, and formal invariants (`d4c9a56` / `20ccd27`)

- Enforce strict fail-closed OS-atomic no-clobber moves in `store.py` (`os.rename` on Windows NTFS, `renameat2(RENAME_NOREPLACE)` on Linux), removing non-atomic `os.link + os.unlink` and `lexists + os.replace` fallbacks.
- Harden `ewk.py:append_evidence` with `flush() + os.fsync()` and bounded Windows transient-lock retries.
- Parallelize read-only Git queries in `lifecycle.py:topology` and `ewk.py:state_id`, stream SHA-256 tree hashing in `store.py` with unified `_ignored_entry` (`.pyc` suffix parity), and cache ancestor path checks in `global_setup.py`.
- Remove six unreferenced legacy diagrams and strip an opaque alpha channel from `ei-eval-pilot.png` (`-15.85%` source repo size at `d4c9a56`).
- Add layered formal models, negative controls, and explicit counterexamples in `tools/test_invariants.py` and `tools/test_recovery_model.py`, paired with real filesystem crash/no-clobber regressions in `tools/test_transaction_crashes.py`.

## Distribution integrity follow-up

- Preserve the original bytes of both bundled PNG assets. Compare installed images with their source files in the offline maintenance test.
- Include lifecycle, global deployment, transaction recovery, and catalog inputs among the controls that require independent review when changed.

## Evidence state correctness

- Bind verification to the repository root, staged and unstaged state, and each initialized submodule's checked-out commit and changes. The fingerprint format for dirty trees has changed. Re-run any dirty-tree receipts that report stale.
- Require unique evidence IDs and limit unbound PASS records to non-Git directories. Recheck evidence and its named inputs before accepting or promoting a verified lesson.
- Preserve valid receipts when two commands try to append to the same evidence file. Keep relative inputs bound to the original directory within the worktree.
- Treat executable documentation tooling and dependency manifests as engineering changes. The independent committed-object verifier uses the baseline policy and flags control changes for review.
- Distribute the exact CORE bytes checked against the lock. Keep the README diagrams in the runtime and leave six unreferenced diagrams in source control only.

## Verification inputs and tool startup

- Bind selected verification input files with repeatable `ewk run --input FILE`. `ewk check` reports changed or missing inputs as stale even when the Git state is current.
- Record executable startup failures as `BLOCKED` evidence. Resolve explicit relative executable paths against the target repository.

## Selective methodology and two-dimensional routing

- Add on-demand `specialized-methods.md` reference covering two-dimensional routing (`Task Type × Risk Tier`), Hillclimb iterative optimization, Project-local Verification (`Launch/Doctor/Drive/Evidence/Cleanup` + Feature Map), Interrogate five-level evidence grading, and Formal Verification negative-control/sync-commit contracts.
- Add optional `--task-type` routing to `ewk.py route` while preserving legacy output schema and prohibiting `Fast` tier for `concurrency` and `release` changes.
- Tighten `workflow.md` and `verification.md` with subagent minimal-constraint inheritance, `Attack the Premise`, lookup/probe de-duplication, and the 7-point benchmark validity checklist; regenerate `skills-lock.json` and `skills reference.md`.

## Deployment state integrity

- Reject empty adapter sets, inconsistent instruction ownership, and invalid deployment fingerprints during state loading. Keep explicit transaction recovery available with damaged state metadata.

## Empirical evaluation

- Publish a six-task paired Codex pilot, standalone lifecycle scenarios, and a reproducible Terminal-Bench verifier adaptation.
- Update the English and Chinese project introductions with a workflow cover, an evidence chart, and links to reproduce the results.

## Field feedback

- Run from a checkout without `--state`, the CLI targets the live deployment named in the managed instruction block, rather than planning a duplicate install under `~/.engineering-infrastructure`.
- State discovery checks every adapter's managed block with the existing block parser, verifies the named state owns that instruction file, and fails closed on duplicate or malformed blocks, missing deployments or agents that point to different states. A leftover `~/.engineering-infrastructure` no longer shadows the live deployment; a state with pending recovery stays locatable.
- The managed instruction block, `SKILL.md`, `ewk.py route` and the legacy v1 blocks now share one rule: route by impact and risk, not line count; low-risk fixes may run Fast with the reason recorded, and one-line changes touching concurrency, permissions, security or data escalate.
- `engineering-workflow` now covers defect fixes of any size, including one-line fixes, on the Fast tier. Recorded trigger runs had skipped one-line bug fixes (0/4).

## Runtime readiness

- Distinguish Git input freshness from build input drift and missing verification evidence in live runtime and delivery checks.
- Document exact, expiring approval and rollback for isolated Skills validation.

## Operational reliability

- Honor project Git hooks and revalidate changed build inputs even when the candidate commit is unchanged.
- Discover project deployment entrypoints and register reviewed contracts against a clean integration candidate.
- Check applicable delivery conditions, resume with existing checkpoints and propose verified lessons for review.
- Pin root-level oil-ui and oil-motion review bundles to their publishers.

## Project lifecycle and portable references

- Inspect Git topology and reconcile selected upstream and downstream changes in owned detached worktrees.
- Gate native deployment on candidate, artifact and runtime verification, with recoverable rollback.
- Archive clean released worktrees and retain repository-local checkpoints and evidence-backed knowledge.
- Fetch selected pinned publisher bundles into isolated review, preserving exact per-file hashes and existing activation gates.

## vNext

- Add Adaptive Skills Kit with a curated registry, generated reference, and exact CORE content locks.
- Unify global deployment for Codex, Claude Code, OpenCode, and Antigravity using native user discovery paths and a shared runtime per environment.
- Add exact review-based staging and activation, transaction recovery, reversible retirement and bounded local feedback.
- Integrate capability resolution into engineering workflow and keep PR policy in its own Kit.
- Replace the maintenance runbooks with executable workflows. Keep the v1 deployment helper for existing states.
