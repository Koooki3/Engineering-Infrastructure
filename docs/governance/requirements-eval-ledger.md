# 需求体系与 EI-Eval 耦合台账

**基线**：`main` (`7656579`) · **维护原则**：规范评估先行，需求与评估用例/验收门禁强耦合；任何新增能力默认 **零上下文膨胀**（按需加载），冻结评测期间不改 CORE。**当前状态**：Live 评测执行按用户指令暂缓推进，相关协议与台账已就绪待命。

---

## 1. 需求 ↔ 评估耦合矩阵

| 需求 ID | 需求标题与范围 | 任务类型 × 风险档 | 冻结约束 | 零默认开销门禁 | 绑定评估 / 回归验证 | 目标 PR | 当前状态 |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `REQ-EVAL-01` | Track A 受控 API 评测（12 个公开微基准 + 2 个发布夹具） | Evaluation × Critical | 冻结对象 `5d17a76` | N/A（离线/隔离夹具） | `evaluation/v02/live.py --execute-public-pilot` + 冻结 private holdout | 评测交付 | `NOT_RUN`（缺授权 API 凭据与预算） |
| `REQ-EVAL-02` | Track B 原生产品多任务与跨 Agent（Codex/Antigravity/Claude）复现 | Evaluation × Standard | 冻结对象 `5d17a76` | N/A（独立隔离环境） | `evaluation/v02/EXTENDED_EVAL_PROTOCOL.md` + 独立确定性评分器 | 评测交付 | `IN_PROGRESS`（已完成 Codex Integration smoke pair） |
| `REQ-EVAL-03` | 盲评协议与 Benchmark 有效性核查规范落地 | Evaluation × Standard | Pre-freeze 允许（仅文档/协议） | 不改任何 Skill 默认提示词 | `evaluation/v02/EXTENDED_EVAL_PROTOCOL.md` 人工审阅 + `ewk guard` | **PR #1** | `PASS`（本轮已落地并验证） |
| `REQ-EVAL-04` | PStack 一手源码级对标与能力差距矩阵 | Research × Fast | Pre-freeze 允许（只读调研） | 零默认加载，归档于 `docs/research/` | 核验 3 个上游仓最新 commit SHA、LICENSE 与 `ewk guard` | **PR #1** | `PASS`（本轮已落地并验证） |
| `REQ-OVH-01` | Track B Full `36 vs 7` 命令开销归因与消融基线 | Performance × Standard | Pre-freeze 只诊断；优化须 Post-freeze | 诊断不改 CORE；优化须保持门禁不退化 | 对 `5d17a76` 回执做命令失败率与环境寻址拆解 + 后续消融 | **PR #1 / #3** | `IN_PROGRESS`（归因已完成，优化待解冻） |
| `REQ-GOV-01` | 项目级 EI 治理与多 Agent 协同/上游同步适配机制 | Governance × Standard | Pre-freeze 允许（非 CORE 配置与文档） | `.ewk.json` 仅约束仓库自身，不改全局 | `ewk guard --worktree-only` + `lifecycle.py checkpoint/knowledge` | **PR #2** | `PASS`（本轮已落地并验证） |
| `REQ-CAP-01` | `Hillclimb` 按需科学化性能优化模式 | Performance × Standard | **Post-freeze only** | 仅写入 `references/` 或按需 Skill，Fast 任务零加载 | 冻结负载基准前后对比 + 负控制（无收益/退化必须 Revert） | **PR #3** | `PLANNED` |
| `REQ-CAP-02` | `Project-local Verification`（Launch/Doctor/Drive/Evidence/Cleanup + Feature Map） | Feature × Standard | **Post-freeze only** | 通用模板入参考，项目脚本留各业务仓库 | 在至少 1 个真实项目端到端实跑一次并保留清理后证据 | **PR #3** | `PLANNED` |
| `REQ-CAP-03` | `Interrogate` 动态复现与五级证据分级审查 | Review × Standard/Critical | **Post-freeze only** | 仅 Review/Critical 按需触发 | 复现命令重跑通过 + 同根因合并 + 五级标签完整性检查 | **PR #3** | `PLANNED` |
| `REQ-CAP-04` | 双维度工程路由（任务类型 × 风险等级）与 Worker 最小约束继承 | Orchestration × Standard | **Post-freeze only** | 不建 `22 × 3` 流程，不增大首屏上下文 | `ewk route` 回归测试 + 子 Agent 越权加码门禁测试 | **PR #3** | `PLANNED` |
| `REQ-CAP-05` | `Formal Verification` 源码同步契约（覆盖边界 + sync commit + 负控制） | Verification × Critical | **Post-freeze only** | 仅状态机/并发/安全等 Critical 触发 | 故意破坏目标代码不变量，验证检查必红后恢复 | **PR #3** | `PLANNED` |
| `REQ-EVAL-05` | 引入 PStack (`P`) 外部对照与 Hybrid (`H`) 消融实验 | Evaluation × Critical | **Post-freeze only** | 严格隔离运行，独立评估价值 | `D vs P`、`H vs D` 匹配预算实验（记录正负与平局全部结果） | **PR #4** | `PLANNED` |

---

## 2. 双维度工程路由规范（Task Type × Risk Tier）

EI 坚持**以风险等级（Fast / Standard / Critical）为主轴**，在 Post-Freeze 阶段通过“任务类型”按需加载对应参考能力，避免流程爆炸：

| 任务类型 | Fast（低风险/局部/易回退） | Standard（一般功能/非平凡修复） | Critical（跨模块/并发/迁移/安全/发布） |
| :--- | :--- | :--- | :--- |
| **Bug Fix** | 复现 + 最小修复 + 局部回归（单 Agent） | 3–5 行计划 + 复现用例 + 针对性回归 + 真实入口运行 | 显式验收契约 + 独立/对抗性验证（五级证据）+ 回滚演练 |
| **Performance** | 单次基线对比 + `benchmark-checklist` 基础核查 | 冻结基线 + `benchmark-checklist` 全核查 + 回归门禁 | `Hillclimb` 多轮单变量实验循环 + 端到端负载与资源上限验证 |
| **Feature / Refactor** | 局部改动 + `ewk guard` + 现有测试 | 3–5 行计划 + 边界设计 + 行为测试 + `ewk check` | `Architect` 双形态比选 + 影响面实跑证明 + 独立 Review |
| **Desktop / UI / App** | 局部修补 + 构建与相关单测 | 真实入口启动验证 + 前后截图/状态转换对照 | Project-local Verification（Launch/Doctor/Drive/Cleanup）+ Visual Parity |
| **State Machine / Concurrency** | 强制升档（**禁止走 Fast**） | 属性/并发测试 + 竞态复现 | `Formal Verification`（模型/不变量 + 同步 Commit + 故意破坏负控制） |
| **Release / Global Sync** | 强制升档（**禁止走 Fast**） | 隔离 HOME 验测 + `plan/apply/verify` | 独立 Worktree 集成 + 事务回滚演练 + 运行时探针 + 显式用户授权 |
