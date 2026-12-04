# Engineering-Infrastructure promotion kit

Use the [2:1 project cover](../diagrams/engineering-infrastructure.png) for a GitHub social preview and the [pilot chart](../diagrams/ei-eval-pilot.png) where the evaluation is discussed. The cover is an illustrated workflow. The chart is generated from the [released pilot receipts](../../evaluation/pilot-results.json). The drafts below are ready for manual review and posting.

## GitHub summary

**From code change to verified delivery.** Engineering-Infrastructure gives coding agents a shared workflow, on-demand Skills, and evidence-backed PR authoring. It ties checks to the worktree and build inputs, validates what actually runs, and can recover a verified release after a failed install. Install once per Windows or WSL user environment. V3 uses about 28% fewer shared runtime bytes than the prior stable distribution, with offline upgrade and rollback verified on both hosts. [Quick start](../../README.md#quick-start) · [Operational evidence](../../engineering-workflow-kit/reports/operational.md).

## Hacker News

**Show HN: Engineering-Infrastructure – a portable verification and recovery workflow for coding agents**

I built Engineering-Infrastructure for tasks where an agent’s edit is only the beginning. What happened to the upstream ref? Does the installed artifact match the candidate? Can we recover if installation stops halfway? The project brings those checks to Codex, Claude Code, OpenCode and Antigravity through their native user-level setup.

In an offline lifecycle evaluation, an artifact-existence check missed a changed installation and a clean working tree missed a stale input ref. Runtime checks caught both. In a separate six-task Codex pilot, both groups accepted 3/6 artifacts, and Full took a median 9.7 seconds longer per pair. I’d be interested in replications, counterexamples and cases where the workflow creates unnecessary work. [Repository](https://github.com/Koooki3/Engineering-Infrastructure) · [Report and reproduction](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/evaluation).

## Reddit

**How do you know which version your coding agent actually deployed?**

I’ve been building a shared engineering workflow for coding agents that covers active worktrees, evidence tied to commits, deployed artifact identity and rollback. One useful test kept the checkout clean while moving an input ref. The runtime correctly reported the deployment stale, and the delivery gate blocked it. The project also includes versioned Skills discovery and PR authoring.

The paired pilot and example fixtures are public. Raw model logs stay local; normalized receipts, a report and reproducible runs are in the repo. I’d appreciate examples of false passes or recovery failures worth turning into test cases. [Project and evidence](https://github.com/Koooki3/Engineering-Infrastructure).

## X

Your Git checkout can be clean while the running build is stale. Engineering-Infrastructure gives coding agents checks for the actual deployment, plus recovery and evidence-backed PRs. Eight lifecycle scenarios passed. Reproduce them: https://github.com/Koooki3/Engineering-Infrastructure

## 中文介绍

**从代码改动到可验证交付。** 一次验证的安装包随后被重新生成，源码可以一个字都没变。Engineering-Infrastructure 能识别这种输入漂移，也能核对实际运行版本、在部署失败时恢复上一版，并把真实检查结果写入 PR。Windows 和 WSL 均通过 V3 的隔离升级与回滚，新的共享运行时比上一稳定版小约 28%。[项目首页](../../README.zh-CN.md) · [实机验收](../../engineering-workflow-kit/reports/operational.md) · [评测与复现](../../evaluation/README.md)
