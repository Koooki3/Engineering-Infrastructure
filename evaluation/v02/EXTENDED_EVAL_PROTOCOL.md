# EI-Eval v0.2 Extended Protocol: Attribution, Blind Qualitative Checks, and External Baselines

**Status**: Additive governance extension (does **not** modify [v0.2 PROTOCOL](PROTOCOL.md), frozen v0.1 receipts, or frozen v0.2 subjects `5d17a76` / `7656579`).

---

## 1. Scope and Freeze Boundary

1. **Frozen artifacts remain untouched.** All rules in [evaluation/PROTOCOL.md](../PROTOCOL.md) and [evaluation/v02/PROTOCOL.md](PROTOCOL.md) continue to govern existing Track A microbenchmarks, release fixtures, and Track B smoke pairs.
2. **Additive scope only.** This document defines three supplementary evaluation controls for post-smoke diagnostic work, non-deterministic quality assessment, and future external-workflow comparisons:
   - Overhead & benchmark validity attribution;
   - Blinded qualitative evaluation for dimensions deterministic graders cannot measure;
   - Admission criteria for external baseline `P` (PStack) and hybrid candidate `H` (EI + selected PStack practices).
3. **Deterministic verification remains primary.** Whenever a task outcome can be graded by execution, state preservation, hash identity, or invariant checks, deterministic verifiers outrank LLM judges.

---

## 2. Benchmark Validity & Overhead Attribution Checklist

Before attributing latency, token, or command-count deltas to workflow overhead or improvement, audit every measured run against these seven checks:

1. **Limiter decomposition**: Separate session time and shell commands into (a) environment/path discovery retries (`exit_code` 127, `command_not_found`, `missing_file`), (b) redundant read-only probes, (c) mandatory workflow/lifecycle gates, and (d) actual implementation/verification work.
2. **Parity of configuration**: Confirm identical model ID, reasoning effort, timeout budget, sandbox/isolation constraints, and initial Git state across arms. Disclose any difference in CLI vs. direct API harness.
3. **Physical and logical bounds**: Cross-check claimed time savings or overhead against command counts, cached vs. uncached input tokens, and reasoning output tokens. Never report cached-heavy total input tokens as a direct proxy for billed cost without stating provider pricing/cache rules.
4. **Error and retry accounting**: Report nonzero exit codes and failed tool invocations separately from total commands. Fast rejections and slow retries distort timing if aggregated silently.
5. **Repeatability**: A single paired smoke observation (e.g., `n = 1` per arm) is **exploratory** only. Formal comparative claims require interleaved multi-run schedules (`A, D, A, D, ...` or balanced blocks) and median/range reporting.
6. **End-to-end relevance**: Measure overhead relative to real multi-step tasks (including verification and recovery), not only trivial single-file edits where fixed setup dominates.
7. **Work actually executed**: Verify via independent trace/artifact inspection that required checks ran against the final candidate state rather than failing silently or grading stale outputs.

---

## 3. Blinded Qualitative Evaluation Protocol

Use this protocol **only** for quality dimensions that deterministic graders cannot score reliably (e.g., PR reviewability, architectural clarity, natural Skill triggering without prompt hints):

1. **Zero leakage in candidate inputs**:
   - Candidate directories, branch names, and prompts must **never** contain `eval`, `test`, `judge`, `experiment`, `rubric`, `score`, `compare`, `benchmark`, `candidate`, or `arena`.
   - Use organic, task-shaped user requests. Never ask the candidate to explain which Skills or rules it followed.
2. **Trace-verified invocation (no self-report)**:
   - Confirm whether a Skill or workflow tool actually loaded and executed by inspecting session event streams or command receipts—never from the agent's prose summary.
3. **Blinded single-pass judging**:
   - Strip model names, condition labels (`A`/`D`/`P`/`H`), and Harness metadata before scoring. Assign randomized opaque labels.
   - A single judge (or cross-vendor judge panel) scores all candidates for a task in one pass against a pre-registered 3–6 item rubric held back from candidates.
4. **Human/coordinator audit**:
   - The evaluation owner reads raw candidate artifacts alongside the judge's scores and records any rubric ambiguity or judge bias separately.

---

## 4. External Baseline (`P`) and Hybrid (`H`) Admission Gate

Before running any formal comparison involving PStack (`P`) or a Hybrid EI+PStack variant (`H`):

| Condition | Definition | Freeze Requirement |
| :--- | :--- | :--- |
| `A` | Native Agent (unmodified harness defaults) | Baseline |
| `B` | Prompt-only (static written goals, no Kits) | Baseline |
| `C` | Workflow-only (`engineering-workflow` only) | Ablation |
| `D` | Full Engineering-Infrastructure (3 Kits + global router) | Current subject |
| `P` | PStack (external methodology baseline) | **New cohort only** |
| `H` | EI + selected on-demand PStack capabilities (independent post-freeze version) | **Post-freeze only** |

**Mandatory admission checks for `P` and `H`:**
1. **Exact provenance & port disclosure**: Pin exact Git commit SHA and license (`MIT` for PStack). If testing on Codex, Claude Code, or Antigravity via a community port (e.g., `pstack-claude` or `backnotprop/pstack`) rather than Cursor native, disclose the port repo, commit, and policy forks explicitly—never misattribute port defects to upstream PStack.
2. **Complete current frozen cohort first**: Do not modify CORE Kits or global deployments until the current frozen Track A/B evaluation cohort is closed or explicitly branched into a new versioned subject.
3. **Matched resources & isolation**: Enforce identical model, effort, turn/time caps, network/credential isolation, and independent deterministic scorers across all arms.
4. **Full outcome retention**: Retain all `PASS`, `FAIL`, `TIE`, timeout, and `BLOCKED` receipts in the denominator. Do not promote `H` capabilities into production CORE defaults unless `H vs D` demonstrates net value without unacceptable overhead on low-risk tasks.
