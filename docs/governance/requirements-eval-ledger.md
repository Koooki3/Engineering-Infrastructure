# 需求体系与 EI-Eval 耦合台账

**历史评测冻结基线**：`5d17a76` · **当前生产演进基线**：`main`（`c1acec0` 及后续 F10–F16 收口）  
**维护原则**：规范评估先行，需求与评估用例/验收门禁强耦合；任何新增能力默认 **零上下文膨胀**（按需加载）。  
**状态口径**：明确区分 **实现/规范状态**（`IMPLEMENTATION_PASS` / `IN_PROGRESS` / `NOT_RUN`）与 **真实场景验证状态**（`VALIDATION_PASS` / `NOT_RUN` / `DEFERRED`），不以文件存在或单测通过冒充真实工程效果验收。当前 Live 模型评测按用户指令暂缓。

---

## 1. 需求 ↔ 评估耦合矩阵

| 需求 ID | 需求标题与范围 | 任务类型 × 风险档 | 冻结与评测状态 | 零默认开销门禁 | 绑定评估 / 回归验证 | 实现/规范状态 | 真实场景验证状态 |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| `REQ-EVAL-01` | Track A 受控 API 评测（12 个公开微基准 + 2 个发布夹具） | Evaluation × Critical | 冻结对象 `5d17a76`（暂缓） | N/A（离线/隔离夹具） | `evaluation/v02/live.py --execute-public-pilot` + 冻结 private holdout | `IMPLEMENTATION_PASS` | `DEFERRED`（暂缓，缺授权凭据） |
| `REQ-EVAL-02` | Track B 原生产品多任务与跨 Agent（Codex/Antigravity/Claude）复现 | Evaluation × Standard | 冻结对象 `5d17a76`（暂缓） | N/A（独立隔离环境） | `evaluation/v02/EXTENDED_EVAL_PROTOCOL.md` + 独立确定性评分器 | `IMPLEMENTATION_PASS` | `DEFERRED`（已完成 Codex 冒烟对，其余暂缓） |
| `REQ-EVAL-03` | 盲评协议与 Benchmark 有效性核查规范落地 | Evaluation × Standard | 仅增量协议（不改冻结对象） | 不改任何 Skill 默认提示词 | `evaluation/v02/EXTENDED_EVAL_PROTOCOL.md` + `ewk guard` | `IMPLEMENTATION_PASS` | `DEFERRED`（盲评协议待后续恢复使用） |
| `REQ-EVAL-04` | PStack 一手源码级对标与能力差距矩阵 | Research × Fast | 只读调研 | 零默认加载，归档于 `docs/research/` | 核验 3 个上游仓最新 commit SHA、LICENSE 与 `ewk guard` | `IMPLEMENTATION_PASS` | `VALIDATION_PASS`（已核对一手源码与许可） |
| `REQ-OVH-01` | Track B Full `36 vs 7` 命令开销归因与探测降噪 | Performance × Standard | 归因已落地；消融暂缓 | 复用单次 `inspect`（含状态失效边界） | `5d17a76` 回执拆解 + `workflow.md` 探测降噪与失效规则 | `IMPLEMENTATION_PASS` | `DEFERRED`（收益尚未在 Live 会话实测） |
| `REQ-GOV-01` | 项目级 EI 治理与多 Agent 协同/上游同步适配机制 | Governance × Standard | 生产基线已落地 | `.ewk.json` 仅约束仓库自身，不改全局 | `ewk guard --base` + `lifecycle.py checkpoint/knowledge` + CI | `IMPLEMENTATION_PASS` | `VALIDATION_PASS`（本仓本地与 CI 已实测） |
| `REQ-CAP-01` | `Hillclimb` 按需科学化性能优化模式 | Performance × Standard | 独立版本已落地（不重启评测） | 仅写入 `references/specialized-methods.md`，Fast 零加载 | `TestSkillHygiene` 预算校验 + `verification.md` 7 项基准核查 | `IMPLEMENTATION_PASS` | `NOT_RUN`（待业务项目实际优化任务检验） |
| `REQ-CAP-02` | `Project-local Verification`（Launch/Doctor/Drive/Evidence/Cleanup + Feature Map） | Feature × Standard | 独立版本已落地 | 模板入参考，项目脚本留各业务仓库 | `verification.md` 链接校验 + `TestSkillHygiene` | `IMPLEMENTATION_PASS` | `NOT_RUN`（待真实软件项目端到端实跑） |
| `REQ-CAP-03` | `Interrogate` 动态复现与五级证据分级审查 | Review × Standard/Critical | 独立版本已落地 | 仅 Review/Critical 按需触发 | `specialized-methods.md` 五级标准 + `TestSkillHygiene` | `IMPLEMENTATION_PASS` | `NOT_RUN`（待实际代码审查场景检验） |
| `REQ-CAP-04` | 双维度工程路由（任务类型 × 风险等级）与 Worker 最小约束继承 | Orchestration × Standard | 独立版本已落地 | 不建 `22 × 3` 流程，不增大首屏上下文 | `ewk.py route --task-type` 单测 + `workflow.md` 风险重评规则 | `IMPLEMENTATION_PASS` | `NOT_RUN`（路由单测通过；真实 Agent 尚未实测） |
| `REQ-CAP-05` | `Formal Verification` 源码同步契约（覆盖边界 + sync commit + 负控制） | Verification × Critical | 独立版本已落地 | 仅状态机/并发/安全等 Critical 触发 | `verification.md` + `specialized-methods.md` 契约 | `IMPLEMENTATION_PASS` | `NOT_RUN`（待高风险状态机/并发项目检验） |
| `REQ-EVAL-05` | 引入 PStack (`P`) 外部对照与 Hybrid (`H`) 消融实验 | Evaluation × Critical | 按指令暂缓 | 严格隔离运行，独立评估价值 | `D vs P`、`H vs D` 匹配预算实验 | `IMPLEMENTATION_PASS` | `DEFERRED`（暂缓，不执行模型实验） |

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
