# Engineering-Infrastructure

[简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Architecture](#architecture) · [Try it](#see-a-check-go-stale) · [Results](#measured-results) · [Verification](#verification)

**Your agent says the tests passed. Are you running the version it tested?**

Engineering-Infrastructure (EI) connects a Git checkout, the inputs a check used and the artifact that actually runs. Install once in each Windows or WSL user environment. Projects keep their own build commands, tests and release policies.

![Inspect the workspace, verify the result, then deliver with a recovery path.](docs/diagrams/engineering-infrastructure.png)

## Quick start

From a reviewed checkout, use Python 3.9+ and Git 2.31+. The CLI uses the Python standard library. Select the agents you use and review the paths in the plan before applying.

```sh
python tools/setup.py plan --agents codex claude opencode antigravity
python tools/setup.py apply --agents codex claude opencode antigravity
python tools/setup.py verify
```

Look for `integrity: OK`, then repeat the plan and expect `changes: []`. Open a fresh agent session in an empty folder and check for the three Skills below. On WSL, keep state on a native filesystem that supports atomic no-replace moves.

[Paths and migration](BOOTSTRAP.md) · [Maintenance and rollback](OPTIMIZE.md)

## Architecture

| Skill | When to use it |
| --- | --- |
| [engineering-workflow](engineering-workflow-kit/README.md) | Fix a bug or deploy a build. Risk level, working tree, named checks and runtime identity |
| [adaptive-skills](adaptive-skills-kit/README.md) | Find a missing capability. Installed matches, source pins and review requirements |
| [pr-authoring](pr-authoring-kit/README.md) | Prepare a contribution. Upstream conventions, bilingual copy and offline lint |

For deployment, define build, test, install and probe commands in the project contract. The [lifecycle guide](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) covers runtime identity and recovery.

## See a check go stale

A build input can change while Git stays clean. EI can record its SHA-256 alongside a command result and compare it again before delivery.

```mermaid
flowchart LR
  A["Hash input"] --> B["Run check"]
  B -->|Failure| F["FAIL"]
  style F fill:#ffe4e6,stroke:#be123c,color:#881337
  B -->|Success| C{"Same input at recheck?"}
  C -->|Yes| D["PASS"]
  C -->|No| E["STALE"]
  classDef ok fill:#ccfbef,stroke:#087663,color:#06483c
  classDef stale fill:#fff0d5,stroke:#a9530b,color:#713503
  class D ok
  class E stale
```

In a **disposable, fresh clone** run these commands from the root, stopping on any unexpected error. Both numbers are valid JSON. The first check passes. After `1` becomes `10`, the last command reports `STALE input` and exits 1. Both demo files are ignored by Git.

```sh
cd engineering-workflow-kit/engineering-workflow/scripts
python -c "open('evidence-data.json','x').write('1')"
python -B ewk.py run --id parse --evidence evidence-demo.json --input evidence-data.json -- python -m json.tool evidence-data.json
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
python -c "open('evidence-data.json','a').write('0')"
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
```

Repeat `--require-input ID FILE` for each mandatory file relative to the check repository. This requires that specific ID to pass and fingerprint the file. It does not prove the command consumed it.

Use a new evidence file for the next verification cycle. Give independent steps their own IDs and require each one. A batch exit code alone cannot establish which steps passed.

## Guarantees & guardrails

- **Repository** · Guard checks changed text for encoding errors, shell line endings and PowerShell exit handling. EI also inventories instruction files via `.ewk.json`. Other projects can opt in with `strict_instruction_inventory`.
- **Skills** · The [catalog](adaptive-skills-kit/skills%20reference.md) distinguishes bundled, portable and local references. Default `REPORT_ONLY` keeps third-party activation subject to review.
- **Recovery** · Global updates journal each managed change. Recovery assumes a single writer, private staging paths and atomic moves. Readers can see intermediate states. [Proofs and counterexamples](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md#现场反例与检查边界)

## Measured results

| Question | Observation |
| --- | --- |
| Does installation converge? | Four Windows and three WSL adapters returned empty repeat plans. |
| Did inspection get faster? | Windows median in EI fell from 282.1 to 262.5 ms over seven paired runs. WSL ranges overlapped. |
| Did more tasks pass? | The frozen six-task Codex pilot recorded 3/6 in each arm. Full took a median 9.7 seconds longer per pair. |

![Historical paired Codex pilot showing task acceptance and session time by configuration.](docs/diagrams/ei-eval-pilot.png)

[Workstation evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Pilot protocol](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/PROTOCOL.md) · [Results and data](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/RESULTS.md)


## Verification

Run the offline suite from the repository root with native Python 3.9+:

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

`setup.py verify` validates installed files and managed instruction blocks. Verify skill discovery in a fresh target-agent session separately.

## References & project links

- **Workflow references** · [Project lifecycle](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) · [Specialized methods](engineering-workflow-kit/engineering-workflow/references/specialized-methods.md) · [Verification](engineering-workflow-kit/engineering-workflow/references/verification.md) · [Correction ladder](engineering-workflow-kit/engineering-workflow/references/correction-ladder.md) · [Distilled lessons](engineering-workflow-kit/engineering-workflow/references/lessons.md)
- **Operations & governance** · [BOOTSTRAP](BOOTSTRAP.md) · [OPTIMIZE](OPTIMIZE.md) · [Operational evidence](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [Multi-agent playbook](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md) · [Governance ledger](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)
- **Prior work** · [Lauren Tan's engineering talk](https://ai.engineer/code/2026/talks/lauren-tan) · [OpenAI harness engineering](https://openai.com/index/harness-engineering/) · [Agent Skills specification](https://agentskills.io/specification)

[Contributing](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CHANGELOG.md) · [Diagrams](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/docs/diagrams) · [Apache-2.0](LICENSE)
