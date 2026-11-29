# PStack 对 Engineering-Infrastructure 的源码级对比与选择性借鉴分析

**基线版本**：Engineering-Infrastructure `main` (`7656579`) · **上游快照**：`cursor/plugins/pstack` (`b7b93c3`, v0.15.48) · **状态**：只读源码审计（不修改 CORE 与冻结评测对象）

---

## 1. 结论摘要

1. **维持现有三套 Kit 架构，不整套并入 PStack，不新增第四套 Kit。**
   Engineering-Infrastructure（以下简称 **EI**）的核心定位是**跨 Agent、跨 OS 的工程治理与基础设施**（风险路由、状态绑定证据门禁、Skills 供应链治理、仓库/部署生命周期与回滚）；PStack 的定位是**面向开发执行的工程方法论与多模型编排**（22 套场景 Playbooks、原则体系、Hillclimb 迭代、对抗性审查、盲评）。两者高度互补，但默认上下文注入与自治边界存在根本差异。
2. **优先吸收 P0/P1 高价值工程方法，且全部通过 `references/` 与 `Adaptive Skills` 按需加载**：
   - **P0**：`hillclimb`（按需性能优化实验闭环）、`create-verification-skill`（项目原生端到端运行验证与 Feature Map）、`interrogate`（动态复现驱动的五级证据审查）、`eval` + `benchmark-checklist`（EI-Eval 盲评补充与开销/测量可信度审计）。
   - **P1**：`create-formal-verification-skill`（高风险不变量与源码同步契约）、`worker.md`（子 Agent 最小约束继承）、**任务类型 × 风险等级**双维度按需路由、`principle-attack-the-premise` 等关键原则精炼吸收。
3. **Track B 实测开销归因先行**：在 `5d17a76` 的 Codex Integration smoke pair 中，Full D 耗时比 Native A 高 `+68.2%`（`65.6s` vs `39.0s`）、Shell 命令数 `36` vs `7`。一手日志拆解显示 Full D 有 `9/36`（`25%`）失败命令（含 `5` 次 `command_not_found` 与 `2` 次 `skill-read` 寻址失败）。引入任何新流程前，须先用 [EXTENDED_EVAL_PROTOCOL.md](../../evaluation/v02/EXTENDED_EVAL_PROTOCOL.md) 拆解“环境寻址重试”与“工作流固有开销”。

---

## 2. 上游来源与一手核验记录

本报告直接拉取并核验了三个公开仓库的源码与许可文件（非仅依赖二手摘要）：

| 仓库 | 已核验 HEAD Commit | 版本 / 状态 | 许可证 | 平台耦合与分叉情况 |
| :--- | :--- | :--- | :--- | :--- |
| `cursor/plugins` (`pstack/`) | `b7b93c3` | `0.15.48`（官方上游） | **MIT License** (Copyright 2026 Lauren Tan) | 深度绑定 Cursor：`Task`、`subagent_type: "poteto-agent"`、模型 slug、`.cursor/rules/pstack-models.mdc`、`.cursor/skills/`、`agent-transcripts/`、`cursor-team-kit` 引用 |
| `michael-denyer/pstack-claude` | `8ac3143` | `0.9.160`（多端移植 + 策略分叉） | MIT（继承上游） | 通过 `tools/forks.json` 维护 20+ 项显式策略分叉（如 `no-comments` 保留外部规则 HOLD、禁止 `autopilot` 自动合并、Codex/Pi/Claude/Antigravity/OpenCode 适配），提供 `open-pstack` CLI |
| `backnotprop/pstack` | `942df8d` | 独立镜像（2026-11-28 同步） | MIT（继承上游） | 将 Cursor 专用术语改写为跨 Harness 的 Agent Skills；为 Codex 补齐 `agents/openai.yaml`（绕过 Codex 忽略 `disable-model-invocation: true` 的问题）；含 `no-comments` 与 `watch-pr` 安全补丁 |

> **关键发现（评测公平性约束）**：若未来将 PStack (`P`) 纳入 EI-Eval 外部对照组，在 Codex / Antigravity / Claude Code 上运行的并非官方 Cursor 原生插件，而是社区移植层（`pstack-claude` 或 `backnotprop/pstack`）。协议必须显式记录所用移植版本与分叉配置，禁止将移植层的适配差异误归因给 PStack 方法论本身。

---

## 3. 能力差距矩阵（去重审计）

对照 EI `7656579`（`engineering-workflow`、`adaptive-skills`、`pr-authoring`、`lifecycle.py`、`ewk.py`、`EI-Eval`），逐项判定 PStack 能力定位：

| PStack 能力 | 一手源码核心机制 | EI 现有对应实现 | 分类结论 | 建议落地方式 |
| :--- | :--- | :--- | :--- | :--- |
| `hillclimb` | 冻结基线与敏感性验证 → `decision.tsv`（gitignored）→ 单假设单变量改动 → 过噪声且回归绿才 Keep，否则全量 Revert → 平台期换类突破 | `verification.md` 仅含性能声明字段，缺迭代实验循环与决策日志协议 | **真正新增的有效能力（P0）** | 作为按需优化参考模式引入，不进入默认流程 |
| `create-verification-skill` / `maintain-verification-skill` | Launch / Doctor / Drive / Evidence / Cleanup + `features/` Feature Map；生成后必须端到端实跑一次 | `lifecycle.py` 有部署契约与 `probe`，但缺针对具体应用用户路径的自动化 Feature Map 模板 | **真正新增的有效能力（P0）** | 在 `verification.md` 补充项目级验证模板，资产留存项目本地 |
| `interrogate` | 多对抗者独立 worktree 动态复现；主审重跑命令；丢弃未运行发现；合并同根因 | `workflow.md` Review 阶段要求按严重度审查并做独立挑战，缺动态复现证据分级 | **真正新增的有效能力（P0，需改良）** | 吸收重跑复核与同根因合并；采用五级证据分级（`VERIFIED / STATIC_PROVEN / SUSPECTED / BLOCKED / REJECTED`），不丢弃难动态复现的安全/并发问题 |
| `eval` playbook | 盲评（禁止目录/提示词出现 `eval/score/benchmark`）、自然请求、从 `agent-transcripts/` 核查真实调用、同尺度盲审 | EI-Eval 已有确定性验证器与 Track A/B，但主观/结构质量与自然触发尚缺盲评协议 | **真正新增的有效能力（P0）** | 纳入 `EXTENDED_EVAL_PROTOCOL.md`，仅用于确定性验证器无法覆盖的维度 |
| `benchmark-checklist` | 7 问核查：Limiter、是否调优、物理上限、错误计数、5 次以上交替重复、端到端占比、工作是否真发生 | `verification.md` 性能声明字段已有部分要求，缺 Limiter/错误计数/有效性核查 | **已有但可小幅完善（P1）** | 先用于 EI-Eval 开销审计，再轻量补充到性能验证参考 |
| `create-formal-verification-skill` | 按风险挑高价值不变量 → 选最低成本工具（TLA+/SMT/属性测试）→ 故意破坏源码证明能抓错 → 记录覆盖边界与同步 Commit | `verification.md` 已提 TLA+/Lean/模型测试，缺“同步 Commit + 故意破坏负控制”维护契约 | **已有但可小幅完善（P1）** | 补入高风险状态机/事务不变量的维护与同步 Commit 规则 |
| `poteto-mode` 双维度路由（22 Playbooks） | 按任务类型路由 Playbook + 按需加载原则 | `ewk.py route` 按风险分 `Fast / Standard / Critical` | **可用现有机制组合（P1）** | 保持风险主轴，用“任务类型 × 风险等级”按需加载专业参考，绝不建 `22 × 3` 套流程 |
| `worker.md` 约束继承 | 子 Agent 首行读最小规则；Kickoff 门槛即全部门槛，禁止子 Agent 擅自加门禁/审查轮次 | `workflow.md` 定义了 `brief` 要素，缺“禁止子 Agent 擅自加码门禁”显式约束 | **已有但可小幅完善（P1）** | 补充到 `workflow.md` 多 Agent `brief` 规范 |
| `arena` / `swarm` | `arena` 竞争-交叉评审-嫁接；`swarm` 分片/竞速并行 | `workflow.md` 支持按风险拆分与独立工作树 | **需专项实验判定（P1）** | 仅 Critical / 架构分歧按需触发；默认按收益与成本控制 |
| `principle-attack-the-premise` 等核心原则 | 连续两次同因失败时停下验证共同前提；`laziness-protocol`、`separate-before-serializing-shared-state` 等 | 连续两次同因失败停下切换策略已存在，部分原则可精炼对齐 | **已有但可小幅完善（P1）** | 只吸收高信噪比条目进按需参考，不增加默认首屏长度 |
| `visual-parity` | 图像 diff 为唯一真值，逐组件迁移，严禁改基线 | 桌面/UI 验证要求截图对比，未细化像素级回归循环 | **真正新增的有效能力（P2）** | 归入桌面/UI 领域参考或按需 Skill |
| `architect` / `blast-radius` | 设计两套形态选状态单一归属；用真实运行脚本证明“为什么安全”而非只列调用方 | Design 阶段与回归验证已覆盖主干，可吸收“证明核心安全事实” | **可用现有机制组合（P2）** | 作为 Critical 设计自查项参考 |
| `correct` / `reflect` / `why` | 错误升级阶梯；从对话提炼持久教训；从 Commit/PR 追溯设计决策 | EI 已有 `correction-ladder.md`、`lifecycle.py knowledge`、`promotion-plan` | **已有且无需改动** | 保留 EI 机械化账本与晋升流，不重复建设 |
| `prove-it-works` / `tdd` / `session-pickup` / `worktree-cleanup` / `opening-a-pr` / `setup-pstack` | 各自对应运行验证、先复现、交接、清理、开 PR、全局部署 | EI 已有 `ewk run/check`、`lifecycle.py`、`pr-authoring`、`tools/setup.py` | **已有且无需改动** | 全部保留 EI 原生实现，EI 的全局部署与状态恢复更强 |

---

## 4. 安全、自治边界与成本红线（明确不借鉴项）

PStack 的以下策略与 EI 安全与治理边界冲突，**明确拒绝直接继承**：

1. **越权自治外发**：PStack `Autonomy` 允许未经额外确认执行 team chat、ticket updates、kicking off evals，甚至要求“Don't stop / run until done”持续推进、默认“Never open PR as draft”。EI 严格要求**推送、开/改 PR、合并、发布、安装、变更权限必须获得用户明确授权**。
2. **默认高成本模型阵容**：`poteto-mode` 硬编码高档模型与固定三模型评审席位（`claude-fable-5-2-high`、`claude-opus-5-5-high-fast`、`gemini-4-neon-xhigh`）。EI 必须保持模型无关性与成本可控性，不绑定特定厂商模型 slug。
3. **全面去注释（`no-comments`）**：上游规则容易误删协议/边界/许可说明（`backnotprop/pstack` 与 `pstack-claude` 均已打补丁修复）；EI 已有“保留现有非相关注释与 docstring，只写 why 不写 what”的规范。
4. **未运行即全删的审查教条**：`interrogate` 丢弃所有无法动态跑通的发现；EI 采用五级证据分级，保留经静态路径证明（`STATIC_PROVEN`）与合理风险（`SUSPECTED`）的并发/安全线索。
5. **许可合规要求**：若未来在独立版本中引入任何源自 PStack 的实质性文本或脚本，必须遵守 **MIT License**，保留原作者 Lauren Tan 版权声明并登记在 `adaptive-skills-kit/skills-registry.json` 与 `skills-lock.json`。

---

## 5. Track B 开销归因（`5d17a76` Integration Smoke Pair）

基于 [evaluation/REPORT.md](../../evaluation/REPORT.md#v02-native-codex-integration-smoke-pair) 公开记录及对应试跑回执的结构化命令统计：

| 指标 | Native A | Full D | 差值 / 占比 | 归因观察（Benchmark Checklist 视角） |
| :--- | ---: | ---: | ---: | :--- |
| 耗时（s） | `39.0` | `65.6` | `+26.6s` (`+68.2%`) | Full D 成功产出与 Native A 字节完全一致的补丁（`7fb5e20b...`） |
| 总输入 Token（未缓存） | `101,617` (`14,321`) | `183,806` (`20,094`) | `+80.9%` 总输入 / `+40.3%` 未缓存 | 高缓存命中（89.1%）反映多轮工具调用重放上下文 |
| 输出 Token（推理） | `1,570` (`573`) | `2,912` (`982`) | `+85.5%` | 多轮命令失败与生命周期检查增加推理轮次 |
| Shell 命令总数 | `7` | `36` | `+29` (`5.14x`) | Full D：`29 git`、`3 skill-read`、`3 lifecycle`、`1 shell` |
| 非零退出命令数 | `3` (`42.9%`) | `9` (`25.0%`) | `+6` 次失败调用 | Full D 含 `5` 次 `command_not_found`、`1` 次 `missing_file`、`2` 次 `skill-read` (exit 127)、`1` 次 `lifecycle` (exit 1) |

**待验证假设（Post-Freeze 消融项，当前不作定论）**：
- **假设 H1（环境寻址噪音）**：Full D 的 `3` 次 `skill-read`（2 次 exit 127 后成功）与 `5` 次 `command_not_found` 来自隔离环境路径查找，若在环境提示或入口脚本稳健性上消除路径试错，可显著压低命令数。
- **假设 H2（高频细碎 `git` 探针）**：Full D 发起 `29` 次 `git` 命令，部分与 `lifecycle.py inspect/gate` 内部检查重叠；后续可通过合并只读状态快照降低轮次，而**不削减任何证据门禁**。

---

## 6. 融合架构（保持三套 Kit，零默认膨胀）

```text
Global EI Router (AGENTS.md / GEMINI.md / CLAUDE.md 受管指令块)
  ├── Core Kits (保持 3 套): engineering-workflow | adaptive-skills | pr-authoring
  └── 按需扩展通道 (Post-Freeze 独立版本实施):
        ├── 任务类型 × 风险等级 → engineering-workflow/references/ 按需章节
        │     (Hillclimb 模式 / Interrogate 五级审查 / Worker 最小约束)
        ├── 项目原生运行验证与形式化验证 → 留存在各项目本地 (.ewk/ 或项目 skills/)
        └── 外部/移植能力治理 → adaptive-skills-kit registry + lockfile (MIT 溯源 + review-only)
```
