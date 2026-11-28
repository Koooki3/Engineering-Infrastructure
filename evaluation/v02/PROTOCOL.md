# EI-Eval v0.2 protocol and launch status

The [task manifest](tasks.json) specifies six matched Native/Full task blocks, with three A-first and three D-first blocks. It retains a low-risk operation fix to expose overhead and adds checks for stale evidence, preserved Git state, installed artifact identity, failed deployment rollback and workspace cleanup. Primary success is the artifact and preservation outcome. Invoking an Engineering-Infrastructure command is a process observation.

## Offline preflight

```sh
python3 -B evaluation/v02/preflight.py
```

The preflight uses system Python, Git and Bubblewrap on Linux/WSL. The sandbox can write to the disposable workspace and its private temporary space. The child has a minimal environment, read-only system tools, separate user, process and network namespaces, and CPU, file-size, descriptor, memory and wall-time limits. The controls probe host-only paths, a synthetic environment secret, host localhost reachability, workspace writes and descendant cleanup after a deadline. Never point the runner at a live project or credential directory.

Each task has a passing artifact and plausible defective variants. The Git control changes real refs and the object database in a disposable repository. The checks compare the original refs, index, unstaged diff and untracked file after integration. The scorer retains a trusted fixture snapshot outside the candidate mount and executes candidate scripts in fresh grading workspaces. Both conditions use the same acceptance criteria.

The separate release cohort uses two disposable but working CLI projects. The controls check Git integration with a dirty workspace, native zipapp builds and tests, installation and execution, deliberate installed-artifact drift, and recovery after a failed install. A release must match the expected Git content and SHA. Missing attempt evidence and a changed installed artifact must both fail. These projects are authored fixtures.

```sh
python3 -B evaluation/v02/live.py --self-test
python3 -B evaluation/v02/project_fixture.py
python3 -B evaluation/v02/live.py --plan --out /tmp/ei-v02-plan.json
```

## Live launch gates

The [preflight receipt](preflight-results.json) and [adapter self-test](adapter-check.json) cover deterministic controls. The Responses API adapter holds credentials in the host process. Shell tools run without network access or credential mounts, in a disposable tmpfs workspace bounded by Bubblewrap and a transient user systemd service. Full receives the verified infrastructure distribution at read-only `/infra`. Both conditions share the same tool interface, resource limits and scorer. The self-test exercises both conditions with a simulated provider. The adapter is a direct API harness and yields receipts specific to that harness.

The explicit `--execute-public-pilot --model MODEL --out NEW_FILE` mode requires an authorized provider account, sufficient budget, and Linux/WSL with working namespaces and user systemd limits. Use `--cohort release-fixtures` for the separate release smoke pilot. The adapter checkpoints every slot and records provider and verifier faults separately. As of this revision all 12 public microbenchmark slots are unrun because the API credential is unavailable. Paid execution remains unverified.

Before a formal effectiveness run, freeze a **private holdout** separate from these public examples and keep its oracle outside the model namespace. Run disposable Git ref probes in both live conditions and verify credential and grader isolation. Record model ID, serving version if available, effort, tool and resource budgets and the fixture/grade digests. Precommit the private task order before the first scored trial.

Start with six independent tasks, two conditions and one attempt per condition. Preserve every planned slot and classify provider unavailability, environment blockage, unsuccessful artifacts, verifier faults and acceptance separately. Charge all observed session time to its condition, retain missing usage as missing and record interventions only when the runner collects events. Compare paired artifacts by task, with preservation and false-pass counts, time and usage reported separately. Proceed to repeated runs or the Workflow-only ablation after the pilot establishes the execution and scoring contracts.

Terminal-Bench stays next in the public-benchmark queue, pending the adapter's live smoke test and an environment suitable for that benchmark. Longitudinal validation requires consented real task series, with a separate future holdout for transfer. These stages carry no new model results in this protocol.
