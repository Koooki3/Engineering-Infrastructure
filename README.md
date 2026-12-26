# Engineering-Infrastructure

[简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Architecture](#architecture) · [Try it](#see-a-check-go-stale) · [Results](#measured-results) · [Verification](#verification)

**Your agent says the tests passed. Are you running the version it tested?**

Engineering-Infrastructure (EI) links checkouts, verification inputs and running artifacts. Install per Windows or WSL user environment. Projects retain their build, test and release policies.

![Inspect the workspace, verify the result, then deliver with a recovery path.](docs/diagrams/engineering-infrastructure.png)

## Quick start

From a reviewed checkout, use Python 3.9+ and Git 2.31+. Select your agents and review the plan paths before applying. The CLI uses the standard library.

```sh
python tools/setup.py plan --agents codex claude opencode antigravity
python tools/setup.py apply --agents codex claude opencode antigravity
python tools/setup.py verify
```

Expect `integrity: OK` and `changes: []` on a repeat plan. Check Skill discovery in a fresh agent session. On WSL, use a native filesystem supporting atomic no-replace moves.

[Paths and migration](BOOTSTRAP.md) · [Maintenance and rollback](OPTIMIZE.md)

## Architecture

| Skill | When to use it |
| --- | --- |
| [engineering-workflow](engineering-workflow-kit/README.md) | Fix a bug or deploy a build. Risk level, working tree, named checks and runtime identity |
| [adaptive-skills](adaptive-skills-kit/README.md) | Find a missing capability. Installed matches, source pins and review requirements |
| [pr-authoring](pr-authoring-kit/README.md) | Prepare a contribution. Upstream conventions, bilingual copy and offline lint |

Define build, test, install and probe commands in the project contract. The [lifecycle guide](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) covers runtime identity and recovery.

## See a check go stale

A build input can change while Git stays clean. EI can record its SHA-256 alongside a command result and compare it again before delivery.

```mermaid
flowchart LR
  A["Hash input"] --> B["Run check"]
  B -->|Failure| F["FAIL"]
  style F fill:#ffe4e6,stroke:#be123c,color:#881337
  B -->|Success| G{"Input bound to ID?"}
  G -->|No| F
  G -->|Yes| C{"Input unchanged?"}
  C -->|Yes| D["PASS"]
  C -->|No| E["STALE"]
  classDef ok fill:#ccfbef,stroke:#087663,color:#06483c
  classDef stale fill:#fff0d5,stroke:#a9530b,color:#713503
  class D ok
  class E stale
```

In a **fresh disposable clone**, run from the root. Stop on unexpected errors. The first check passes. Changing valid JSON from `1` to `10` makes the last command report `STALE input` and exit 1. Git ignores both demo files.

```sh
cd engineering-workflow-kit/engineering-workflow/scripts
python -c "open('evidence-data.json','x').write('1')"
python -B ewk.py run --id parse --evidence evidence-demo.json --input evidence-data.json -- python -m json.tool evidence-data.json
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
python -c "open('evidence-data.json','a').write('0')"
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
```

Repeat `--require-input ID FILE` per required file, relative to `--repo` (default: current directory). The named check must pass and record its fingerprint. Command consumption needs separate verification.

Use a new evidence file per cycle and require each independent step by ID. A batch exit code cannot establish each result.

## Guarantees & guardrails

- **Repository** · Guard checks encoding, shell line endings and PowerShell exits. With `strict_instruction_inventory`, list every instruction file in `instruction_files`. An explicit list also requires every entry to exist.
- **Skills** · The [catalog](adaptive-skills-kit/skills%20reference.md) distinguishes bundled, portable and local references. `REPORT_ONLY` requires review before third-party activation.
- **Recovery** · Updates journal managed changes. Recovery requires one writer, private staging and atomic moves. Readers may see intermediate states. [Proofs and counterexamples](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md#现场反例与检查边界)

## Measured results

| Question | Observation |
| --- | --- |
| Does installation converge? | Four Windows and three WSL adapters returned empty repeat plans. |
| Did inspection get faster? | Windows median in EI fell from 282.1 to 262.5 ms over seven paired runs. WSL ranges overlapped. |
| Did more tasks pass? | The frozen six-task Codex pilot recorded 3/6 in each arm. Full took a median 9.7 seconds longer per pair. |

![Codex pilot: acceptance and session time by task and configuration.](docs/diagrams/ei-eval-pilot.png)

The chart shows individual attempts. Prompt-only covers two tasks. ▲ marks a CLI startup failure.

[Workstation evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Pilot protocol](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/PROTOCOL.md) · [Results and data](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/RESULTS.md)


## Verification

From the root, run the offline suite with native Python 3.9+:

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

`setup.py verify` checks installed files and managed instructions. Check discovery in a fresh target-agent session.

## References & project links

- **Workflow references** · [Project lifecycle](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) · [Specialized methods](engineering-workflow-kit/engineering-workflow/references/specialized-methods.md) · [Verification](engineering-workflow-kit/engineering-workflow/references/verification.md) · [Correction ladder](engineering-workflow-kit/engineering-workflow/references/correction-ladder.md) · [Distilled lessons](engineering-workflow-kit/engineering-workflow/references/lessons.md)
- **Operations & governance** · [BOOTSTRAP](BOOTSTRAP.md) · [OPTIMIZE](OPTIMIZE.md) · [Operational evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Multi-agent playbook](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md) · [Governance ledger](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)
- **Prior work** · [Lauren Tan's engineering talk](https://ai.engineer/code/2026/talks/lauren-tan) · [OpenAI harness engineering](https://openai.com/index/harness-engineering/) · [Agent Skills specification](https://agentskills.io/specification)

[Contributing](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CHANGELOG.md) · [Diagrams](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/docs/diagrams) · [Apache-2.0](LICENSE)
