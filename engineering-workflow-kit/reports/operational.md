# Operational verification

## Current production baseline

[`d5c95e0`](https://github.com/Koooki3/Engineering-Infrastructure/commit/d5c95e0bcbf2d28b7a99927bf506b6a4e171298c) replaced `6018277` on the seven adapters below. Both hosts verified `a6fdde13ca973488432888ebaadd6454d70f1eaa5ec54b5babcd64dba92bbbf8` (52 files, 755,559 bytes), retained `REPORT_ONLY` and returned empty repeat plans. Isolated rollback passed on both hosts. Production rollback preflight covered 6 Windows and 5 WSL targets.

The installed evidence CLI on each host accepted repeated and comma-separated valid checks and rejected empty, missing and mixed-empty selectors. Fresh Codex discovery returned 3/3 in empty and repository workspaces on both hosts. Of 184 tests, Windows passed 181 and skipped 3, WSL passed 183 and skipped 1. [CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/48935998916) passed 4/4. The controller returned no findings and flagged six controls for review. Separate review confirmed receipt compatibility. The native task observations below belong to the prior rollout.

## Inspection and field acceptance

Windows and WSL deployed [`6018277`](https://github.com/Koooki3/Engineering-Infrastructure/commit/6018277bb027f0f4d1e64481ce6e2d34ae0826a0) over `383034b`. Both installed CLIs verified `23686b5f383a94fc53df60a48af258f020e107fc677cd3fbabcc2399f520ab16`, retained `REPORT_ONLY` and returned empty repeat plans. Windows covers Antigravity, Claude Code, Codex and OpenCode. WSL covers the first three. Production rollback preflight covered 6/6 and 5/5 targets respectively. Actual rollback ran in isolated homes.

[CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/48934265744) passed all four jobs. Of 183 local tests, Windows passed 180 and skipped 3, WSL passed 182 and skipped 1. The previous controller reported no guard findings and `REVIEW_REQUIRED` for six controls in observe mode. The diff received separate read-only review. [Counterexamples and bounds](../../docs/governance/requirements-eval-ledger.md#现场反例与检查边界) cover rename counts, fetch cache identity and PowerShell reset ordering.

Following [Codex startup work](https://github.com/openai/codex/releases/tag/rust-v0.176.0) and [VS Code's per-repository workflow](https://code.visualstudio.com/updates/v1_150), inspection combines redundant queries within one repository. Ordinary attached, aligned checkouts use six Git calls instead of nine. Windows CLI medians over seven interleaved pairs after warm-up fell from 282.1 to 262.5 ms in EI and from 276.8/334.5/271.1 to 256.7/308.2/238.4 ms in three other checkouts. Paired outputs matched. With both scripts on native WSL storage, medians were 511.3 to 519.1 ms for a mounted checkout and 61.9 to 61.5 ms for a native project. Ranges overlap. These observations cover inspection only.

Lossless recompression preserved the inflated bytes of both diagrams and saved 25,862 bytes. The 52-file installed runtime fell from 776,993 to 753,857 bytes. Tracked blobs at the implementation commit totaled 1,209,427 bytes across 102 files, down from 1,230,134 at `5552f0b`.

On both hosts a fresh Codex app-server discovered all three enabled user CORE Skills in an empty directory and in EI. Native Windows (0.177.1) and WSL (0.172.0) Codex sessions fixed an isolated discount bug without a Skill hint. Independent checks reproduced the failure, verified the fix, and confirmed unchanged HEAD and user notes. WSL recorded inspection and failing then passing tests. Two Windows sessions passed the final checks but the initial detector could not confirm inspection. A PowerShell batch can run inspection and then fail a test, returning one nonzero status. A third session matched the inspection JSON to the fixture HEAD, event and dirty count and recorded test exits 1 then 0. Keep ambiguous observations separate. Other adapters were checked for installation only. Live comparative evaluation remains deferred.

## Previous field rollout

Windows and WSL deployed [`383034b`](https://github.com/Koooki3/Engineering-Infrastructure/commit/383034baca58a141a8a259a02e2b6897a37f90a9) from `main`. Both verified fingerprint `8f3c4e4c50c41c4aa3d5a7e8e114efc75d375139d2b2e4b8597400df9fe4f52d` and retained `REPORT_ONLY`. The preceding verified distribution on both hosts was `ffce824e7d91053922747dcd929ca894a050986389acbfcc4d559116d206382d` (`2d79d28`). Documentation commits can advance `main` while the verified production distribution stays in place.

| Host | Adapters verified | Repeat plan | Production rollback preflight |
| --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | Zero changes | 10 of 10 targets |
| WSL | Antigravity, Claude Code, Codex | Zero changes | 8 of 8 targets |

Field observations from downstream projects (two independent blinded instruction ablations: 18 runs + 9 runs) and workstation runs were distilled into mechanical checks without expanding `engineering-workflow/SKILL.md` (`6,278` bytes, under the `6,500`-byte budget): `ewk.py guard` and `tools/verify_candidate.py` now enforce PS 5.1 `$global:LASTEXITCODE = 0` resets around native `& $...` calls, reject newly introduced UTF-8 BOMs in non-`.ps1` code/config files while preserving pre-existing base BOMs, normalize CRLF when enforcing `max_instruction_bytes`, and support opt-in `strict_instruction_inventory`; `lint_pr_body.py` adds built-in draft-leak checks and repeatable `--forbid-regex`. Both English and Chinese READMEs, kit READMEs, `BOOTSTRAP.md`, `OPTIMIZE.md`, and `CHANGELOG.md` were refreshed and checked for installed relative-link integrity.

Both installed CLIs (Windows NTFS and WSL native ext4 `~/.engineering-infrastructure`) verified `integrity: OK` and `REPORT_ONLY`, with zero changes on repeat `plan`, and both hosts completed isolated-home `plan` / `apply` / `verify` / repeat `plan` / actual `rollback` drills before production apply. Across `179` discovered test cases (`46` tools, `26` Adaptive Skills, `107` Engineering Workflow) with `-W error::ResourceWarning`, Windows passed `176` with `3` skips (`107` EWK: `104` passed, `3` skipped) and WSL passed `178` with `1` skip (`107` EWK: `106` passed, `1` skipped). Independent committed-object verification (`verify_candidate.py`, `OBSERVE`, `2d79d28 → 383034b`) reported zero guardrail findings and `REVIEW_REQUIRED` for the six updated control files. All four GitHub Actions matrix jobs passed for the deployed commit. [Production CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/48223802228)

The 52-file shared runtime totals `776,993` logical bytes (reflecting the expanded documentation, guardrails, and tests bundled into runtime). Earlier workstation Codex G3 probes on `e8957b7` (`6265d180`) confirmed native 3/3 CORE discovery in empty and repository workspaces on both Windows (`codex-cli 0.174.0-alpha.17`, NTFS) and WSL (`codex-cli 0.172.0`, ext4), plus completion of a real small-fix task preserving user notes (`final_verifier_passed: true`, noting Windows skipped `lifecycle_inspect` and Linux skipped failing-test-first on the one-line fix). Fresh-session discovery checks were not re-run for `383034b`, and live model evaluation remains deferred. [Governance ledger](../../docs/governance/requirements-eval-ledger.md)

## Prior production maintenance

Windows and WSL previously deployed [`2d79d28`](https://github.com/Koooki3/Engineering-Infrastructure/commit/2d79d28f10515a45264572865da004fc76abd228) (`ffce824e7d91053922747dcd929ca894a050986389acbfcc4d559116d206382d`), adding PS 5.1 mixed-EOL / `Stop`-preference / fail-open `$null` exit checks, optional `--max-instruction-bytes`, and `lint_pr_body.py` forward-slash path & `U+FFFD` checks.

Before that, Windows and WSL deployed [`20ccd27`](https://github.com/Koooki3/Engineering-Infrastructure/commit/20ccd27b14b323eb2465a17158b2684928993981) from `main`. Both verified fingerprint `6265d180a6725cecd44535fd62fc7cf20dd9584e5b09a0c1b79437a356524ca4` and retained `REPORT_ONLY`. The preceding verified distribution on both hosts was `ff71452f58e01a6b4d84e2fd1d0c001818538b76d9aa5a55308ac80161a5eb24` (`d4c9a56`).

| Host | Adapters verified | Repeat plan | Production rollback preflight |
| --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | Zero changes | 6 of 6 targets |
| WSL | Antigravity, Claude Code, Codex | Zero changes | 8 of 8 targets |

`store.py` now enforces strict fail-closed OS-atomic no-clobber moves (`os.rename` on Windows, `renameat2(RENAME_NOREPLACE)` on Linux) without falling back to `os.link + os.unlink` or `lexists + os.replace`, and shares `_ignored_entry` (`path.suffix == ".pyc"`) between `files()` and `_tree_digests()`. Because WSL 9p rejects `renameat2(RENAME_NOREPLACE)` with `EINVAL`, WSL migrated its active state directory onto native Linux ext4 (`~/.engineering-infrastructure`) while leaving the prior 9p archive intact; auto-discovery (`verify` without `--state`) and the installed CLI both report `integrity: OK` and `REPORT_ONLY`. Both hosts completed isolated-home `plan` / `apply` / `verify` / repeat `plan` / actual `rollback` drills before production apply. Across `172` discovered test cases (`44` tools, `26` Adaptive Skills, `102` Engineering Workflow) with `-W error::ResourceWarning`, Windows passed `169` with `3` skips (`102` EWK: `99` passed, `3` skipped) and WSL passed `171` with `1` skip (`102` EWK: `101` passed, `1` skipped). Independent committed-object verification (`verify_candidate.py`, `OBSERVE`) reported zero guardrail findings and `REVIEW_REQUIRED` for the six updated control files. All four GitHub Actions matrix jobs passed for the deployed commit. [Production CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47630357196)

The 52-file shared runtime totals `740,760` logical bytes (`-255` bytes vs `d4c9a56`, `+7,037` bytes / `+0.96%` vs `b289270`). Windows `setup.py verify` re-checked at `300.4 ms [290.1, 607.9]` median across seven runs after unifying `_ignored_entry`. Formal checks in `tools/test_invariants.py` and `tools/test_recovery_model.py` distinguish L1 specification enumerations, L2 finite-state protocol models, mathematical/protocol counterexamples (including F28 dual-journal `link + unlink`), and L3 real-implementation controls. Live model evaluation remains deferred, and fresh-session discovery checks were not re-run for this rollout. [Governance ledger](../../docs/governance/requirements-eval-ledger.md)

Windows and WSL earlier deployed [`d4c9a56`](https://github.com/Koooki3/Engineering-Infrastructure/commit/d4c9a5612f991ff524198fc3cf77b93e064f72ec) from `main`. Both verified fingerprint `ff71452f58e01a6b4d84e2fd1d0c001818538b76d9aa5a55308ac80161a5eb24` and retained `REPORT_ONLY`. The preceding verified distribution on both hosts was `0c5aaa95cc898173772737847275235c0b5b7654b21ca104933d5dffbc4baada` (`b289270`).

| Host | Adapters verified | Repeat plan | Production rollback preflight |
| --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | Zero changes | 10 of 10 targets |
| WSL | Antigravity, Claude Code, Codex | Zero changes | 8 of 8 targets |

Both installed CLIs verified `integrity: OK` and `REPORT_ONLY`, and both hosts completed an isolated-home `plan` / `apply` / `verify` / repeat `plan` / actual `rollback` drill before production apply. Across `165` discovered test cases (`37` tools, `26` Adaptive Skills, `102` Engineering Workflow) with `-W error::ResourceWarning`, Windows passed `162` with `3` skips (`102` EWK: `99` passed, `3` skipped) and WSL passed `164` with `1` skip (`102` EWK: `101` passed, `1` skipped); all four GitHub Actions matrix jobs passed for the deployed commit. [Production CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47627776326)

Hot-path probing now batches read-only Git queries in `lifecycle.py` and `ewk.py`, streams file hashing in `store.py`, and caches ancestor checks in `global_setup.py`. On Windows (`n = 7` non-interleaved runs each, without pre-frozen Hillclimb retention thresholds), `lifecycle.py inspect --event resume` dropped from `710.4 ms [700.4, 737.7]` to `270.5 ms [255.1, 294.6]` (`-61.9%`), `setup.py verify` from `442.6 ms [379.4, 645.0]` to `308.0 ms [302.2, 316.6]` (`-30.4%`), and `ewk.py check` from `301.8 ms [289.9, 315.3]` to `234.6 ms [217.5, 244.5]` (`-22.3%`); zero-change `setup.py plan` shifted from `324.1 ms [302.6, 465.5]` to `303.1 ms [292.8, 308.6]` (`-6.5%`, overlapping ranges — not claimed as a steady improvement), and WSL wall-clock latency was not separately benchmarked. Source repository size at `d4c9a56` decreased by `221,692` bytes (`-15.85%`, `107 → 102` files, `1,398,420 → 1,176,728` bytes) after removing six unreferenced legacy PNGs and stripping an opaque alpha channel from `ei-eval-pilot.png`, while the 52-file shared runtime grew by `7,292` bytes (`733,723 → 741,015`, `+0.99%`) due to OS-atomic no-clobber and parallel probing code. Bounded formal models and explicit counterexamples live in `tools/test_invariants.py` and `tools/test_recovery_model.py`. Live model evaluation remains deferred, and fresh-session discovery checks were not re-run for this rollout. [Governance ledger](../../docs/governance/requirements-eval-ledger.md)

Windows and WSL earlier deployed [`bf496c3`](https://github.com/Koooki3/Engineering-Infrastructure/commit/bf496c30ff6ba866f723e223e64dbb9d399123c7) from `main`. Both verified fingerprint `e173818de837a24585b6132baf1addb06f8156b88aabad9b552ca5e7d1a674ef` and retained `REPORT_ONLY`. The preceding deployment was `662b8e7`.

| Host | Adapters verified | Repeat plan | Production rollback preflight |
| --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | Zero changes | 6 of 6 targets |
| WSL | Antigravity, Claude Code, Codex | Zero changes | 5 of 5 targets |

Windows and WSL Codex discovered all three CORE Skills in a blank workspace and in the EI checkout. The other adapters passed installation integrity checks. Both hosts also completed an actual rollback in an isolated installation and restored the earlier runtime and user rule bytes. All 25 Adaptive Skills tests passed on each host, and all four CI jobs passed for the deployed commit. [Production CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47620647288)

Planning now reads the deployment record and the existing Codex rules once each in the isolated I/O probe. Tests cover a concurrent edit after the deployment record is read and a rules file that briefly changes and then returns to its original bytes. Nine paired zero-change plan runs per host found timing differences within the noise measured by same-version runs. The 52-file runtime totals 730,580 logical bytes, up 2,552 from the preceding distribution. [Correctness and I/O evidence](../../docs/governance/requirements-eval-ledger.md)

Earlier, Windows and WSL deployed [`93460a4`](https://github.com/Koooki3/Engineering-Infrastructure/commit/93460a4d1e5a468f87b4050b7e72729b9620d6cc) from `main`. Both installations verified fingerprint `7584ec5df4816c54a7827e8c69d459cf9e2c84d4439f81af82d4237e614166df` and kept `REPORT_ONLY`. The preceding production distribution was `e50d68b`.

| Host | Existing adapters updated | Integrity | Repeat plan | Production rollback preflight |
| --- | --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | OK | Zero changes | 10 of 10 targets |
| WSL | Antigravity, Claude Code, Codex | OK | Zero changes | 8 of 8 targets |

Codex discovered all three enabled user-level CORE Skills in a blank workspace and in the EI checkout on both hosts. The installed lifecycle CLI ran `inspect --event start` on the deployed source SHA. The other adapters passed installation integrity checks. Actual deployment rollback and interrupted project recovery ran in disposable installations. Production rollback used a read-only preflight. Live model evaluation remains deferred.

The native local suites passed 137 tests with three platform skips on Windows and 139 tests with one skip on WSL. Independent static review found no release blocker. The committed-object verifier issued zero guardrail findings and recorded `REVIEW_REQUIRED` for changed controls under OBSERVE. All four GitHub Actions matrix jobs for the production SHA passed. [Main CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47617229674)

The distribution holds 52 files and 727,189 logical bytes. This is 26,733 bytes above the preceding production distribution. The new regressions cover interrupted evidence writes, worktree archival and deployment publication. The measured reductions in Git subprocess calls and local Git object storage apply to the workloads and snapshots listed in the [governance ledger](../../docs/governance/requirements-eval-ledger.md).

The follow-up fixture consolidation reduces the 52-file payload to 726,484 logical bytes. The lifecycle suite retains all 20 cases, including process exits at the worktree removal and deployment publication boundaries. The installed offline maintenance check exercises the new payload.

## Earlier operational acceptance

The initial acceptance covered `34ac407`, following `8bb4486`. Windows and WSL each passed 71 Engineering Workflow tests, 13 Adaptive Skills tests, and the generated catalog consistency check.

## Correctness boundaries

- The previous implementation reused the original deployment reference set after a different named ref resolved to the same commit. The regression now exercises receipt reconciliation, changed adapter content, a failed revalidation and a successful same-commit rebuild. The verified rollback records retain distinct identities even when the resulting artifact bytes match.
- A rejecting Git reference-transaction hook was bypassed by the previous invocation. The native regression confirms the hook can refuse a fast-forward and keep the branch tip intact.
- Contract discovery and dry-run review operate on tracked entrypoints. Registration uses the chosen candidate and an inactive-state probe. A differing existing contract requires explicit reconciliation. The delivery gate reports applicable checks, including blocked or pending work.

## Native project acceptance

Used a separate clone and installation target for [Skill Loom](https://github.com/Koooki3/skill-loom). Synced its GitHub upstream and the existing local project. Both pointed to `8ccd8f5`. The candidate recognized the selected local commit as already upstream.

- Built the project's v0.3.0 wheel offline with its existing Python packaging metadata. Ran the native unittest suite and `scripts/check_release.py` before install.
- Installed the verified wheel into the isolated target. Checked installed module bytes against the wheel and invoked the installed CLI to inventory the project's real bundled skill. The probe returned zero inventory errors, the expected SHA and the artifact fingerprint `64b464c32c8fde8979da11364ebc3eea84fa4a52c8a52cf9fe519e15d4b60bb1`.
- Saved and restored a project checkpoint, verified a lesson through named EWK evidence, and produced a review-only promotion proposal. The archived candidate and independently probed runtime passed the applicable closing checks.
- Preserved the original project checkout and normal installation. The deployment demonstration used an isolated target.

## Skills and knowledge

Verified 35 pinned [oil-ui publisher files](https://github.com/oil-oil/oil-ui/tree/82464b1ef8ff41808497642dba5342852ced70ae) and 56 pinned [oil-motion publisher files](https://github.com/oil-oil/oil-motion/tree/c930f4477304603b192c9633a449c9f4da98d75c). Both local instruction files differ from the newly pinned upstream bytes. The two public bundles are available for isolated review. Demos and test material remain available from the pinned upstream trees. The local design-hub and design-workflow variants remain local pending provenance and redistribution evidence.

Project checkpoints complement native compaction or work-handoff. Knowledge promotion emits a reviewed summary proposal and a deduplication fingerprint. Native Agent memory and transcripts stay under their original host ownership.

## Workstation acceptance

Windows and WSL verified the same distribution fingerprint `ac6cf2c7870770bba70ca654bf090e48eba87b86a78b35a667815f81b42640d1`. A repeat plan on both environments returned no changes. Third-party acquisition remains in `REPORT_ONLY`.

| Platform | User-level configuration | Fresh-session evidence |
| --- | --- | --- |
| Windows Codex | Integrity verified | Found all three CORE Skills. The read-only task in a disposable workspace ran the startup inspection and passed the applicable delivery gate. |
| WSL Codex | Integrity verified | Found all three CORE Skills and completed both lifecycle checks from a new session. |
| Windows OpenCode | Integrity verified | A new session invoked the installed lifecycle entry point for startup and delivery. Both checks completed. |
| WSL Claude Code | Integrity verified | Found all three CORE Skills. OAuth authentication blocked model execution. |
| Windows Claude Code | Integrity verified | Session invocation remains unverified. |
| Windows Antigravity | Integrity verified | Subsequent workstation acceptance on `2882ef1` confirmed global rule inheritance, discovery of all three CORE Skills, and basic tool invocation. |

The native project tests used a temporary installation of Skill Loom. Other software deployments depend on their own authorized contract and independent probe. The source and release CI remain the portable verification entry points. The workstation retains rollback history and local evidence.

## Readiness follow-up

Reproduced standalone runtime reporting `CURRENT` after changing a declared external input while the deployed artifact stayed healthy and the Git refs stayed unchanged. Regression coverage checks external drift after worktree archival, simultaneous Git and build drift, and unavailable checkout-specific inputs. The delivery gate blocks a stale or unverified build.

Resolved `frontend-design` through the catalog, staged the exact Apache-2.0 Markdown bundle, and reviewed both files. With explicit one-time user approval, used `TRUSTED_AUTO` for that digest in a disposable Windows Codex workspace with an expiring policy. Codex discovered and read the installed project Skill in a new session and completed the representative design-planning task. The rollback removed the isolated entry and fresh discovery confirmed its absence. The regular Windows and WSL states use `REPORT_ONLY`.

## Recovery and trigger follow-up

On `4496474`, Windows and WSL each passed 73 Engineering Workflow tests, 17 Adaptive Skills tests, and the generated catalog check. The recovery regression ends a real writer process after a filesystem replacement, both during first installation and during an update with unchanged instructions. The checkout locates the correct pending transaction and recovers it without changing the default state. Other checks cover history without a current deployment, malformed state, a relative entry point, and a linked runtime. Explicit state selection remains available when automatic discovery stops.

Windows updated its four existing adapters and WSL updated its two existing adapters. The installed CLI reported `OK` and `REPORT_ONLY` on both, and the repeat plan returned no changes. Both distributions used fingerprint `c09da3b568f95d99215474e85732c2ea49e35eafd418dc67b3efcf79933a9f21`. Read-only rollback preflight passed for all six Windows and all four WSL targets in the new transactions. The rollback itself was exercised in isolated tests.

Reused four Windows Claude Code subagent evaluations of the unchanged workflow rules on `c3f008f`. The low-risk one-line fix loaded the workflow, selected Fast, reproduced the bug, and passed a regression test. The one-line fix with deletion risk selected Standard and passed five tests after reproducing the failure. The README typo and standalone question did not load the workflow. These single-run samples came from subagents and did not use the EWK evidence runner.

A fresh WSL Codex session on the updated deployment loaded the installed workflow and inspected the scratch Git repository. A one-line default could overwrite user configuration. The session reproduced the overwrite using a temporary fixture, checked byte preservation and explicit apply in two passing tests, and validated the regression evidence with EWK. The trace did not state a risk tier.

A fresh Windows Codex session loaded the installed workflow for an ordinary registry defect, ran startup inspection, and reproduced three incorrect behaviors involving out-of-order revisions and unrelated events. It then passed three tests and validated the regression evidence with EWK. In both Codex sessions the task prompt described only the defect and expected behavior.

The Windows Antigravity session check above is historical. This follow-up checked its installed files, while full Antigravity lifecycle execution and additional top-level Claude Code session checks remain open.

## Selective methodology and two-dimensional routing rollout

Production updates following `c1acec0` (including the F10–F16 governance and reference consistency fixes) are tracked separately from the frozen `5d17a76` evaluation subject. Before global rollout, the working tree passed 76 Engineering Workflow tests, 17 Adaptive Skills tests, the 20-entry catalog consistency check, `ewk guard`, and an isolated-HOME `plan` / `apply` / `verify` / `rollback` drill across all four adapters.

Windows (four adapters: `antigravity`, `claude`, `codex`, `opencode`) and WSL (three adapters: `antigravity`, `claude`, `codex`) both applied and verified the shared distribution fingerprint `117b271a1a9bb4a617a3fc955039641cf9294a98cf8b8cfb19d13ebd9b0aee9a`. Both installations returned `integrity: OK` in `REPORT_ONLY` mode, produced empty `changes` on a repeat `plan`, and retained reversible transaction snapshots. Fresh-session trigger and live model evaluations remain deferred by maintainer decision.

## Field maintenance, 2026-12-03

Local desktop delivery records separated the PR head, integration candidate, and installed version. Browser-extension records separated the fast repository checks from packaged-browser and live-page checks. A Python CLI deployment verified its wheel in an isolated install. Across these cases, a clean Git state could coexist with a changed verification input. EWK now binds selected input files by content and reports stale evidence when the bytes change or the file disappears. The native Codex smoke trace also recorded missing commands during both sessions, motivating an explicit startup-failure record. The regression fixture covers an ignored file changing while Git stays clean and a child executable that cannot start. [Native smoke results](../../evaluation/REPORT.md#v02-native-codex-integration-smoke-pair)

The November 30 Claude Code release added a warning that earlier unpushed work may be missing when a self-hosted subagent resumes in a new process. This supports rechecking the worktree and inputs on resume. The December 2 Codex release added fail-closed behavior for supported synchronous pre-tool hooks. This rollout places the check in the shared verifier, where the Windows and WSL adapters can use it without host-specific hook configuration. The trace-to-regression workflow also follows OpenAI's November 30 trace-grading transition guidance. [Claude Code v2.1.333](https://github.com/anthropics/claude-code/releases/tag/v2.1.333) · [Codex CLI 0.173.0](https://github.com/openai/codex/releases/tag/rust-v0.173.0) · [OpenAI trace grading](https://developers.openai.com/api/docs/guides/trace-grading)

## V3 isolated acceptance

The V3 implementation at `d811080` was tested against source baseline `cdee8b1` and stable distribution `77af616`. Windows passed 108 tests and skipped one POSIX case. WSL passed all 109 tests. Each host passed eight offline lifecycle scenarios with 67 assertions. A separate nine-case comparison matched the previous version's exit codes, output, and ordinary evidence semantics.

The new evidence checks cover a staged change canceled in the worktree, a clean submodule checked out at a different commit, relative inputs recorded from a nested directory, and a shared receipt update arriving while another verification is running. A stale input also makes the knowledge gate and promotion check fail. Independent committed-object verification uses the baseline policy and exact commit identities. Changes to verification controls are reviewed separately from the GitHub test matrix. [Review procedure](../../docs/governance/multi-agent-playbook.md#独立验收)

| Check | Observed result |
| --- | --- |
| Shared runtime | 58 → 52 files. About 28% fewer logical bytes. The two diagrams used by this distribution's README remain available offline. |
| On-demand entry | Engineering Workflow decreased from 6,315 to 6,148 UTF-8 bytes. The Adaptive Skills and PR Authoring entries stayed the same. |
| Isolation and recovery | Upgraded from the old distribution on both hosts. The installed CLI supported offline catalog checks, a zero-change repeat plan, and a no-op apply. Actual rollback restored the original runtime and user-rule bytes. |
| Runtime cost | Each host ran seven alternating samples per case. All nine default-path medians were within the baseline noise thresholds. |

The 2026 Codex pilot remains a separate historical experiment. V3 did not run a new model evaluation.

## V3 resource comparison

The fixed workload compared source baseline `cdee8b1` and V3 `b87c01f` on each host.
Windows used Python 3.12.8 and WSL used Python 3.14.4. Each host ran seven baseline calibration
samples and seven alternating samples per version and case. The predeclared tolerance for a
median increase was the larger of 15% of the calibration median or the calibration range width.
Cells give the baseline and candidate medians and observed ranges in milliseconds.

| Case | Windows baseline → V3 | Tolerance | WSL baseline → V3 | Tolerance |
| --- | ---: | ---: | ---: | ---: |
| state | 198.5 [188.8, 204.0] → 203.0 [190.0, 213.5] | 489.4 | 11.6 [10.4, 16.3] → 11.1 [10.2, 12.7] | 2.3 |
| route | 97.6 [93.7, 100.9] → 100.0 [96.3, 103.2] | 15.9 | 44.3 [42.2, 49.6] → 46.0 [42.6, 51.0] | 6.3 |
| inspect | 589.4 [545.2, 620.2] → 574.8 [559.8, 597.8] | 94.8 | 70.1 [68.3, 73.5] → 72.4 [66.3, 77.2] | 10.1 |
| run | 600.6 [560.2, 646.4] → 613.3 [591.4, 655.6] | 91.8 | 68.9 [65.0, 73.7] → 70.4 [67.1, 84.3] | 10.3 |
| check 4mib | 316.3 [301.6, 333.7] → 304.7 [299.2, 312.0] | 46.1 | 55.1 [52.8, 69.0] → 56.1 [52.8, 61.0] | 8.3 |
| verify | 252.1 [248.7, 272.4] → 255.6 [253.8, 260.6] | 38.6 | 81.4 [78.8, 92.2] → 79.2 [77.6, 89.6] | 11.9 |
| repeat plan | 299.1 [289.7, 314.2] → 283.0 [282.5, 333.7] | 44.7 | 88.4 [82.9, 116.1] → 85.3 [81.8, 89.1] | 13.0 |
| repeat apply | 478.0 [460.8, 546.6] → 453.6 [447.7, 469.2] | 71.0 | 103.0 [98.2, 109.3] → 96.8 [86.8, 115.4] | 15.1 |
| bundle | 204.7 [195.2, 215.3] → 185.5 [183.9, 193.8] | 30.5 | 73.8 [64.7, 82.0] → 71.4 [61.9, 80.4] | 12.2 |

All nine medians stayed within their host-specific tolerances. The clean EWK state check
started five Git subprocesses in both versions. The three CORE entry sizes were
6,315 → 6,148, 1,585 → 1,585 and 19,452 → 19,452 UTF-8 bytes. The seven managed global
instruction blocks each remained 766 bytes. Registry/CORE packaging reuses one captured
payload and repeat apply leaves managed content and transaction history intact.
Required-reference closure size, total I/O, physical disk use and model resources were unmeasured.
The results support a smaller distribution and fewer repeated CORE reads.

## V3 production closeout

The production source baseline at V3 closeout was [`e50d68b`](https://github.com/Koooki3/Engineering-Infrastructure/commit/e50d68b997dc70e6b9c4b434bd643e1d553adf79). Its shared runtime fingerprint was `da14da2808568d6c70b9ac77dc9da13430ba1b14d9cff6331a0ef58dc0805c4b`. The preceding deployed source was `b87c01f`. The historical evaluation still pins `5d17a76`.

| Host | Existing adapters | Installed checks | Repeat deployment | Rollback preflight |
| --- | --- | --- | --- | --- |
| Windows | Antigravity, Claude Code, Codex, OpenCode | Verify OK. Both installed PNGs match source bytes. | Zero changes and no new transaction | 6/6 targets |
| WSL | Antigravity, Claude Code, Codex | Verify OK. Both installed PNGs match source bytes. | Zero changes and no new transaction | 5/5 targets |

Both hosts kept `REPORT_ONLY`, preserved managed rules, and verified the same distribution hash. Codex located all three published CORE Skills on both hosts and ran the installed lifecycle entry point. Other agents were verified at install level. Actual rollback from the candidate to `b87c01f` ran in isolated homes and restored the previous runtime and user-rule bytes. The shared runtime remains at 52 files and 700,456 logical bytes, 27.7% below the pre-V3 stable distribution.

| V3 gate | Closeout result |
| --- | --- |
| G1 Correctness | The old installer failed the PNG byte comparison. It passes after the fix, with byte-for-byte confirmation at both production installations. |
| G2 Trusted acceptance | Independent committed guardrails passed in OBSERVE for the exact fix commit. A separate WSL run used 106 frozen `b87c01f` tests with read-only source, no network and temporary writes. Nine isolated CLI comparisons also matched. The object guard covers committed content. Behavior results apply to the exercised contracts. |
| G3 Compatibility | Frozen tests, native CLI comparisons, isolated upgrades and actual rollbacks passed. |
| G4 Runtime | Both installed CLIs passed offline maintenance checks and Codex discovery plus lifecycle inspection. No additional business project or model trial was run. |
| G5 Regression | [Four CI jobs passed](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47281976576), including the catalog check and frozen evidence checks. |
| G6 Architecture and footprint | Three CORE Skills and 20 registry entries remain. Distribution retains the six-file reduction and reuses the verified CORE snapshot. Broader refactoring remains driven by observed need. |
| G7 Deployment and recovery | The seven existing adapters were updated. Production rollback preflight and isolated rollback are recorded separately above. |
| G8 Resource evidence | The preceding table reports the existing V3 measurements and their thresholds. The closeout verified the updated payload size and no-op apply. Whole-system performance and physical storage were unmeasured. |
| G9 Historical and security boundaries | The historical evaluation files stayed byte-identical. Live evaluation remains deferred and independent review remains in OBSERVE. |
