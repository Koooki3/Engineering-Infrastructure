# Engineering-Infrastructure 多 Agent 协作与演进手册

**适用范围**：Antigravity / Codex / Claude Code / OpenCode 全协作团队  
**基线区分**：历史评测冻结基线 `5d17a76` · 当前生产演进基线 `main`（`c1acec0` 及 F10–F16 收口）  
**核心原则**：规范评估先行、需求耦合同步、项目级配套完善、全局与项目双向适时适配，四位一体。

---

## 1. 当前进度与 PR 路线图

| 阶段 | 目标与范围 | 对应 PR | 授权与冻结约束 | 状态 |
| :--- | :--- | :---: | :--- | :---: |
| **Phase 0（已完成）** | v0.2 离线隔离控制、F09 回归、Codex Integration smoke pair 与全局四端对齐 | 已入 `main` (`7656579`) | — | `PASS` |
| **Phase 1（已完成）** | PStack 源码级差距分析 + EI-Eval 盲评/归因扩展协议 + 仓库基础 `.ewk.json` 门禁 | 已入 `main` (`c480b4d`) | — | `PASS` |
| **Phase 2（已完成）** | 需求-评估耦合台账 + 多 Agent 协作手册 + 全局-项目双向适配规范 + 本地 checkpoint/knowledge | 已入 `main` (`c480b4d`) | — | `PASS` |
| **Phase 3（已落地）** | 按需引入 P0/P1 能力（`specialized-methods.md`、`ewk.py route --task-type`、Worker 约束继承、探测降噪）与目录锁更新 | 本轮合入 `main` | 已跑 `sync-reference`、全量单测与隔离 HOME 验测 | `PASS` |
| **Phase 4（全局同步完成 / 评测暂缓）** | 本机 Windows/WSL 多端全局 EI 同步更新与项目库清理；`D vs P` / `H vs D` Live 评测按用户指令暂缓 | 本地运维 + 待恢复 | 先隔离 HOME 验测，再 `plan → apply → verify`，保留回滚事务 | `IN_PROGRESS`（部署完成，评测暂缓） |

> **当前评测状态**：按用户指令，进一步 Live 评测（Track A / Track B / `P` / `H`）暂不继续推进，相关协议与准入门禁已固化留存，待后续恢复指令。

### 独立验收

维护者从独立且已审查的源码副本运行 `python -I -B tools/verify_candidate.py --repo BARE_REPO --base TRUSTED_SHA --candidate CANDIDATE_SHA`。使用控制端自有的完整裸仓库，预置两个完整提交。候选侧不得写入控制端源码、裸仓库、外部审查文件或留存的结果。执行前分别确认工具副本、可信基线和候选完整 SHA；两条轨道分别保存普通 CI 与独立检查结果。

检查仅访问 Git 提交和文件对象，使用基线提交的 `.ewk.json`，无需检出候选文件或运行候选脚本。`PASS` 的范围是已提交内容的 guardrails。候选修改策略、验证器、CI 或相关测试时需维护者独立复核。审查通过后，维护者在控制端保存包含 `base`、`candidate`、`policy_sha256`、`controller_sha256`、`guard_sha256` 和 `controls` 的清单，使用 `--review FILE` 复查；禁止直接采用候选提供的审查记录。任何字段漂移都需要新审查，基线保护检查失败不得用审查清单豁免。

此流程为 `OBSERVE`，运行结果和审查清单由控制端的权限保护。普通 CI 继续运行候选的单元测试。其他候选代码只可在无凭据、无真实工作树写权限、无受信证据写权限的隔离环境中执行；环境不可用时对应检查记为 `BLOCKED`。

---

## 2. 多 Agent 团队角色与交接契约

1. **职责分工**：
   - **协调/总管端（如 Antigravity）**：维护需求-评估耦合台账、PR 计划、跨端上下文交接与全局/项目同步基线。
   - **执行/评测端（如 Codex）**：负责隔离沙箱评测（Track A/B）、CLI 工具链开发、单元测试与回归验证。
   - **独立审查端（如 Claude Code 或跨模型子 Agent）**：按 **Interrogate 五级证据标准**（`VERIFIED` / `STATIC_PROVEN` / `SUSPECTED` / `BLOCKED` / `REJECTED`）开展对抗性审查，主审重跑复现命令并合并同根因问题。
2. **并行防冲突规范**：
   - 并行修改代码必须在独立 `git worktree` 或明确不相交的文件所有权下进行；禁止在他人仍持有的 worktree 中写入。
   - 派发子 Agent 时遵循**最小约束继承**：`brief` 明确目标、允许修改范围、基准 SHA、验收门槛与预算；**子 Agent 不得擅自追加额外门禁或无限审查轮次**。
3. **上下文与本地记忆边界**：
   - **入 Git（便携、脱敏）**：架构与调研文档（`docs/`）、评估协议（`evaluation/`）、门禁配置（`.ewk.json`）、可复用脚本与测试。
   - **留本地（严禁入 Git）**：`ewk-lifecycle/` 下的 `checkpoint` 与 `knowledge`、全局部署 `inventory`/回滚快照、个人目录路径、原始试跑转录、`ewk.py` 过程证据文件（放 `.ewk/` 或仓库外）。
4. **交接动作标准**：
   - 会话开始/恢复必跑：`python -B engineering-workflow-kit/engineering-workflow/scripts/lifecycle.py inspect --event start|resume`。
   - 阶段暂停必落盘：`lifecycle.py checkpoint <task-id>` + 本地 `HANDOFF-<agent>.md`（置于全局 state 目录外围，不入仓库），写清目标、基准 SHA、已完成证据、阻塞与恢复首步。
   - 经验沉淀走闭环：`ewk.py run/check` 绑定当前状态证据 → `lifecycle.py knowledge <id>` 记录根因与不变量 → 同一错误二次出现按纠正阶梯优先落入 **设计/API → lint/类型/测试（含 `.ewk.json` / `ewk guard`）→ 仅前两者不可行时才写文档规则** → 通用规则经 `promotion-plan` 脱敏晋升。

---

## 3. 本机全局 EI 更新向项目级的同步适配机制

本机全局 Engineering-Infrastructure 会随上游不定时更新，而各项目因技术栈、环境与所处阶段不同存在差异。所有 Agent 遵循以下**“基线继承 + 差异隔离 + 增量适配”**四步闭环：

| 步骤 | 触发时机 | 标准动作 | 出口条件 |
| :--- | :--- | :--- | :--- |
| **1. 基线感知与漂移比对** | 新会话启动、全局执行过 `setup.py apply`、或 `lifecycle.py inspect` 提示环境变化 | 核对全局 runtime 的 `revision` 与项目上次已适配基线（记于项目本地 checkpoint/notes）；识别全局 `SKILL.md`、CLI 参数（`ewk.py` / `lifecycle.py`）、schema 或受管块变更 | 明确“全局变了什么、是否影响本项目” |
| **2. 增量引入与差异保留** | 全局基线存在有效更新或破坏性契约调整 | 仅更新项目级适配层（`.ewk.json`、项目 `contract.json`、项目专属验证脚本与 `AGENTS.md` 中的项目约束），**保留项目特有运行参数与阶段进度**；不硬拷贝全局逻辑 | 差异清晰，未破坏项目冻结目标与本地配置 |
| **3. 项目内回归验证** | 完成项目级适配调整后 | 在项目实际入口重跑 `ewk guard`、`lifecycle.py inspect/gate` 及项目核心验证套件，用 `ewk.py run/check` 绑定新状态 | 全部必需检查 `PASS`，无 `STALE` 或回归 |
| **4. 双向记录与反向回流** | 项目验证通过或适配遇到全局缺陷 | 更新项目本地已适配基线记录；若项目级实践验证出通用改进或全局回归，记录 `knowledge` 并通过 `promotion-plan` 脱敏提炼回上游 | 全局与项目基线一致且可追溯 |

> **禁止事项**：冻结评测期间，禁止把未在独立版本验证的全局或项目规则直接写入生产 CORE；任何向全局推广的变更必须先经隔离 HOME 演练并保留 `setup.py rollback` 事务 ID。
