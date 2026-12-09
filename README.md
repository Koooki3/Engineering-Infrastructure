# Engineering-Infrastructure

[简体中文](README.zh-CN.md)

**A shared, portable engineering control plane that takes coding agents from a code change to verified, reversible delivery.**

![From change to verified delivery. Inspect the workspace, verify the result, and deliver with a recovery path.](docs/diagrams/engineering-infrastructure.png)

Install once per user environment (Windows and WSL independently). Codex, Claude Code, OpenCode, and Antigravity share the same three CORE Kits through their native discovery paths, while each repository keeps its own domain rules, tests, and deployment commands. Zero third-party Python dependencies (`stdlib` Python 3.9+).

[Quick start](#quick-start) · [Architecture](#architecture) · [Guarantees & guardrails](#guarantees--guardrails) · [Measured results](#measured-results) · [Verification](#verification) · [Operational evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md)

## Why Engineering-Infrastructure

Coding agents routinely pass local unit tests while missing real delivery failures: an upstream branch moved mid-task, an ignored build artifact went stale, a PowerShell helper swallowed an exit code, an unreviewed instruction file crept into context, or an interrupted update left half-written global files. Engineering-Infrastructure turns those failure modes into **deterministic CLI checks, state-bound evidence receipts, and recoverable filesystem transactions** instead of relying on bloated prompt prose.

## Architecture

| Kit | Responsibility | Key Entrypoints |
| --- | --- | --- |
| [Engineering Workflow](engineering-workflow-kit/README.md) | Two-dimensional routing (`Task Type × Risk Tier`), state- and input-bound verification (`run`/`check`), mechanical diff/instruction guardrails (`guard`), isolated worktree integration, runtime verification, and recovery. | `SKILL.md` (~6.3 KB) · `scripts/ewk.py` · `scripts/lifecycle.py` · `references/specialized-methods.md` |
| [Adaptive Skills](adaptive-skills-kit/README.md) | Reuse native/installed capabilities first, consult a hash-pinned 20-entry catalog when gaps remain, stage candidates outside discovery, and manage atomic global bootstrap/rollback. | `tools/setup.py` · `skills-registry.json` · `skills-lock.json` · [Skills reference](adaptive-skills-kit/skills%20reference.md) |
| [PR Authoring](pr-authoring-kit/README.md) | Evidence-driven bilingual PR planning, drafting, and review respecting upstream policies, paired with an offline PR linter. | `SKILL.md` · `tools/lint_pr_body.py` |

Default context stays intentionally lean: bootstrap injects a short managed block into each selected agent's global instruction file, the always-loaded `engineering-workflow/SKILL.md` stays under a 6,500-byte test budget, and specialized methods (`Hillclimb`, `Project-local Verification`, `Interrogate`, `Formal Verification`) load only on demand. Machine-local state, inventories, and rollback backups stay outside Git.

## Quick start

Use a reviewed checkout and native Python 3.9+ on each OS environment (Windows NTFS and WSL native Linux ext4 independently). Select only the agents you use:

```sh
python tools/setup.py plan --agents codex claude opencode antigravity
python tools/setup.py apply --agents codex claude opencode antigravity
python tools/setup.py verify
```

- **Filesystem requirement**: Deployment transactions require OS-atomic no-clobber moves (`os.rename` on Windows NTFS; `renameat2(RENAME_NOREPLACE)` on Linux/WSL ext4/xfs/tmpfs). On WSL, keep `--state` on a native Linux filesystem such as the default `~/.engineering-infrastructure` rather than `/mnt/*` (WSL 9p rejects `RENAME_NOREPLACE` with `EINVAL`, and `store.py` fails closed).
- **Bind external build inputs**: When a check depends on an ignored build output or external script, bind it with `ewk.py run --input FILE` so any later byte change invalidates the receipt.
- **Keep root instructions lean**: Configure `max_instruction_bytes`, `instruction_files`, and optional `strict_instruction_inventory: true` in `.ewk.json` so `ewk.py guard` blocks instruction bloat and unreviewed instruction file sprawl.

See [BOOTSTRAP](BOOTSTRAP.md) for discovery paths, migration, and rollback, and [OPTIMIZE](OPTIMIZE.md) for ongoing maintenance.

## Guarantees & guardrails

- **Fail-closed atomic transactions**: `store.py` journals every global deployment and rollback, validates pre/post signatures, isolates drifted targets during recovery, and refuses to silently downgrade to non-atomic `link + unlink` or `lexists + os.replace`.
- **Mechanical repository guardrails (`ewk.py guard`)**: Blocks protected-path edits, `U+FFFD` mojibake, secrets, machine-local paths, non-ASCII `.ps1` without UTF-8 BOM, mixed CRLF/LF `.ps1`, PS 5.1 `$ErrorActionPreference='Stop'` / missing `$LASTEXITCODE = 0` reset / fail-open `$null` exit traps, newly introduced UTF-8 BOM in code/config files, oversized root instructions (`--max-instruction-bytes`), and unreviewed instruction files (`--strict-instruction-inventory`).
- **Offline PR hygiene (`lint_pr_body.py`)**: Checks Conventional Commit titles, bilingual layout, placeholders, `U+FFFD`, local paths (backslash and forward-slash Windows drives), internal draft leaks, and repeatable project-specific `--forbid-regex` rules.
- **Layered verification models**: [Invariant & counterexample suite](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_invariants.py) and [recovery model](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_recovery_model.py) explicitly separate L1 specification enumerations, L2 finite-state BFS protocol models (with negative controls), mathematical/protocol counterexamples, and L3 real-implementation crash/filesystem regressions ([transaction crash suite](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_transaction_crashes.py)).
- **Independent committed-object review**: [verify_candidate.py](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/verify_candidate.py) evaluates exact candidate commits from a bare repository against a pinned baseline `.ewk.json` policy and flags changes to verification controls as `REVIEW_REQUIRED`. [Review procedure](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md#独立验收)

## Measured results

- **Cross-platform CI & lifecycle verification**: All 8 offline lifecycle scenarios pass on Windows and WSL (catching runtime drift, moved input refs, and failed-install rollback). Four-job GitHub Actions CI (`ubuntu-22.04` / `windows-latest` × Python `3.9` / `3.13`) runs the full unit, invariant, catalog-lock, repo-guard, and frozen-evidence suites offline.
- **CLI hot-path performance (Windows `n = 7`, `b289270 → d4c9a56`)**: Parallelizing read-only Git probes and streaming SHA-256 tree hashing cut median wall-clock time on `lifecycle.py inspect --event resume` by **-61.9%** (`710.4 → 270.5 ms`), `setup.py verify` by **-30.4%** (`442.6 → 308.0 ms`; `300.4 ms` after F27 alignment), and `ewk.py check` by **-22.3%** (`301.8 → 234.6 ms`); zero-change `setup.py plan` shifted `324.1 → 303.1 ms` with overlapping ranges (not claimed as a steady gain), and WSL wall-clock latency was not separately timed.
- **Workstation & field validation**: Native Windows (4 adapters, NTFS) and WSL (3 adapters, ext4) deployments verified identical shared-runtime hashes, zero-change repeat plans, read-only rollback preflight, and isolated-home actual rollback. Native Codex G3 checks confirmed 3/3 CORE discovery in empty and repo workspaces on both OSes, and two independent downstream blinded instruction ablations validated that lean root pointers paired with deterministic linters match or outperform large prose handbooks at substantially lower token and latency cost. [Operational evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Governance ledger](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)

### Historical Codex pilot (frozen at `5d17a76`; live model evaluation deferred)

The six-task paired Codex pilot recorded **3/6 accepted artifacts for Native and 3/6 for Full**, with Full taking a median **9.7 seconds longer per pair**. Live model evaluations remain deferred by maintainer decision while deterministic CI and frozen-artifact integrity checks remain active.

![Per-task acceptance and elapsed seconds for native, prompt-only and full Codex configurations.](docs/diagrams/ei-eval-pilot.png)

[Technical report](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/REPORT.md) · [Results and data](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/RESULTS.md) · [Evaluation directory](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/evaluation)

## Verification

Run the offline verification suite with native Python 3.9+:

```sh
python -I -B -W error::ResourceWarning -m unittest discover -s engineering-workflow-kit/tests
python -I -B -W error::ResourceWarning -m unittest discover -s adaptive-skills-kit/tests
python -I -B -W error::ResourceWarning -m unittest discover -s tools
python -B tools/setup.py sync-reference --check
```

For repository hygiene checks and lifecycle fixtures:

```sh
python -B engineering-workflow-kit/engineering-workflow/scripts/ewk.py guard --worktree-only
python -B evaluation/analyze.py evaluation/pilot-results.json --check-frozen
python -B evaluation/lifecycle.py
```

`setup.py verify` validates installed files and managed instruction blocks; verify skill discovery in a fresh target-agent session separately.

## References & project links

- **Workflow references**: [Project lifecycle](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) · [Specialized methods](engineering-workflow-kit/engineering-workflow/references/specialized-methods.md) · [Verification](engineering-workflow-kit/engineering-workflow/references/verification.md) · [Correction ladder](engineering-workflow-kit/engineering-workflow/references/correction-ladder.md) · [Distilled lessons](engineering-workflow-kit/engineering-workflow/references/lessons.md)
- **Operations & governance**: [BOOTSTRAP](BOOTSTRAP.md) · [OPTIMIZE](OPTIMIZE.md) · [Operational evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Multi-agent playbook](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md) · [Governance ledger](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)
- **Prior work**: [Lauren Tan's engineering talk](https://ai.engineer/code/2026/talks/lauren-tan) · [OpenAI harness engineering](https://openai.com/index/harness-engineering/) · [Agent Skills specification](https://agentskills.io/specification)

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE)
