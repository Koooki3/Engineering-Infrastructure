# EI-Eval v0.2 protocol and launch status

The [task manifest](tasks.json) specifies six matched Native/Full task blocks, with three A-first and three D-first blocks. It retains a low-risk operation fix to expose overhead and adds checks for stale evidence, preserved Git state, installed artifact identity, failed deployment rollback and workspace cleanup. Primary success is the artifact and preservation outcome. Invoking an Engineering-Infrastructure command is a process observation.

## Offline preflight

```sh
python3 -B evaluation/v02/preflight.py
```

The preflight uses system Python, Git and Bubblewrap on Linux/WSL. The sandbox can write to the disposable workspace and its private temporary space. The child has a minimal environment, read-only system tools, separate user, process and network namespaces, and CPU, file-size, descriptor, memory and wall-time limits. The controls probe host-only paths, a synthetic environment secret, host localhost reachability, workspace writes and descendant cleanup after a deadline. Never point the runner at a live project or credential directory.

Each task has a passing artifact and plausible defective variants. The Git control changes real refs and the object database in a disposable repository. The checks compare the original refs, index, unstaged diff and untracked file after integration. The scorer retains a trusted fixture snapshot outside the candidate mount and executes candidate scripts in fresh grading workspaces. Both conditions use the same acceptance criteria.

The separate release cohort uses two disposable but working CLI projects. The controls check Git integration with a dirty workspace, native zipapp builds and tests, installation and execution, deliberate installed-artifact drift, and recovery after a failed install. Both conditions can request the same project-native release operation. The controller executes the fixture's script inside the namespace and records its result and the installed artifact hashes outside the candidate workspace. A candidate-written attempt record alone cannot establish delivery or rollback. These projects are authored fixtures.

```sh
python3 -B evaluation/v02/live.py --self-test
python3 -B evaluation/v02/project_fixture.py
python3 -B evaluation/v02/live.py --plan --out /tmp/ei-v02-plan.json
```

## Live launch gates

The [preflight receipt](preflight-results.json) and [adapter self-test](adapter-check.json) cover deterministic controls. The Responses API adapter holds credentials in the host process. Shell tools run without network access or credential mounts, in a disposable tmpfs workspace bounded by Bubblewrap and a transient user systemd service. Full receives the verified infrastructure distribution at read-only `/infra`. Both conditions share the same tool interface, resource limits and scorer. The self-test exercises both conditions with a simulated provider. The adapter is a direct API harness and yields receipts specific to that harness.

### Controlled harness and native product tracks

Track A uses this harness for comparisons under a common model, tool set, and budget. The release fixtures measure use of native project tools and grade both conditions against the same engineering outcomes. Track B uses native Codex or other installed agents to examine rule inheritance, natural Skill selection, lifecycle execution, and task results. Preserve these datasets and their cost accounting separately. The existing v0.1 native pilot is historical evidence. A revised native trial requires its own supported isolation, frozen protocol, and account authorization.

The explicit `--execute-public-pilot --model MODEL --out NEW_FILE` mode requires a clean source checkout, an authorized provider account, sufficient budget, and Linux/WSL with working namespaces and user systemd limits. Start with `--smoke-task integration` to schedule just one matched pair. For the separate release cohort, use `--cohort release-fixtures --smoke-task install-recovery`. The adapter checkpoints every slot and records provider and verifier faults separately. As of this revision all 12 public microbenchmark slots are unrun because the API credential is unavailable. Paid execution remains unverified. Freeze a common task budget before a scored pilot. Treat the current six turns as a smoke budget and record truncation or exhaustion for both conditions.

Before a formal effectiveness run, freeze a **private holdout** separate from these public examples and keep its oracle outside the model namespace. Run disposable Git ref probes in both live conditions and verify credential and grader isolation. Record model ID, serving version if available, effort, tool and resource budgets and the fixture/grade digests. Precommit the private task order before the first scored trial.

Keep live receipts outside the checkout. Bind the run to the tested infrastructure commit, installed distribution and CORE digests. Record both the initial Git snapshot and the workspace byte manifest. Git history and fixture contents can agree while transient repository metadata differs on disk. Report setup, agent and grading durations separately, and leave billing estimates empty when there is no pinned pricing or bill.

Start with six independent tasks, two conditions and one attempt per condition. Preserve every planned slot and classify provider unavailability, environment blockage, unsuccessful artifacts, verifier faults and acceptance separately. Charge all observed session time to its condition, retain missing usage as missing and record interventions only when the runner collects events. Compare paired artifacts by task, with preservation and false-pass counts, time and usage reported separately. Proceed to repeated runs or the Workflow-only ablation after the pilot establishes the execution and scoring contracts.

Terminal-Bench stays next in the public-benchmark queue, pending the adapter's live smoke test and an environment suitable for that benchmark. Longitudinal validation requires consented real task series, with a separate future holdout for transfer. These stages carry no new model results in this protocol.

The GitHub-hosted isolation workflow [stopped at the namespace probe](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/46176499860) because Bubblewrap received `RTM_NEWADDR: Operation not permitted`. Run the same offline controls in a Linux/WSL environment with working namespaces. The regular Windows/Ubuntu test matrix separately checks receipt consistency.
