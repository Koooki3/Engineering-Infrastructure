# 需求体系与 EI-Eval 耦合台账

**历史评测冻结基线**：`5d17a76` · **最近验收的生产分发基线**：`77af616`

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

## 3. 增量维护审查待观察项

2026-12-03 接受 `77af616` 作为稳定分发基线。以下为非阻塞的静态审查发现，等待实际项目使用触发。Live 模型评测继续暂缓。 [增量提交](https://github.com/Koooki3/Engineering-Infrastructure/commit/77af61691d21baf84c4d7501dac6661995fe2220) · [主 CI](https://github.com/Koooki3/Engineering-Infrastructure/actions/runs/47110215014)

2026-12-04 V3 生产分发基线更新为 `e50d68b`，指纹为 `da14da2808568d6c70b9ac77dc9da13430ba1b14d9cff6331a0ef58dc0805c4b`。源码 HEAD 可继续接收文档更新。历史评测仍冻结于 `5d17a76`。[生产验收](../../engineering-workflow-kit/reports/operational.md#v3-production-closeout)

| 编号 | 优先级 | 已知边界 | 后续触发条件 |
| --- | --- | --- | --- |
| F17 | P2 | `--input` 核对运行前后及复核时的内容，期间 A → B → A 的变化可能漏检。 | 有实际任务要求全过程不可变时，先复用既有隔离产物、部署契约和运行时探测。 |
| F18 | P2 | `ewk check` 会检查整份证据中的 PASS。新的通过记录无法覆盖同文件内旧记录的过期状态。 | 进入新的产物验证周期时，使用新证据文件，并按项目规则归档旧记录。 |
| F19 | P2 | Windows 增加了磁盘上可找到但系统无法启动的可执行文件夹具，要求退出 126 并记录 BLOCKED。同名工具夹具校验实际输出来自目标仓库。 | CLI 启动或寻址规则变化时运行两端回归。 |
| F20 | P3 | 已在 CORE 入口补充 `--input` 提示。 | 有新的实际误用时再调整。 |
| F21 | P1 | 旧分发的 PNG 字节损坏已复现。新版通过安装回归和双端生产逐字节核对。 | 资产清单变化时继续检查二进制字节。 |
| F22 | P1 验收 | committed guardrails 与旧契约行为回归分别取证。 | 继续 OBSERVE。正式增加强制门禁前复核适用行为与授权。 |
| F23 | P2 | 运行时、交付门禁、全局部署、事务恢复和 Registry/Lock 范围纳入独立控制复核。 | 信任边界变化时更新分类。 |
| F24 | P2 | 公开双端耗时中位数、区间、门限、子进程和入口字节。总 I/O、物理占用及必读闭包未测。 | 出现实测瓶颈时再专项测量。 |
| F25 | P2 | 七处生产安装均已更新。实机报告记录分发指纹、Verify、幂等及回滚预检。 | 保留原回滚记录。 |

## 4. 正确性证据与模型边界

### 现场反例与检查边界

形式化验收限定于 EI 控制的协议、状态机和明确声明的外部契约。状态枚举结论仅覆盖模型中的转换与假设。下列实现回归用于核对契约，无法证明任意工具、文件系统或 Agent 总能遵守协议。

| 契约 | 拒绝条件 | 可复查证据 |
| --- | --- | --- |
| E-I1 文本输入 | 所识别的文本含非法 UTF-8、UTF-16/32 BOM 或 NUL | `test_invalid_utf8_text_file`、`test_text_contract_on_exact_git_blobs` |
| E-I2 Shell 换行 | `.sh` 出现 CRLF 或单独 CR | `test_guard_rejects_utf16_bom_sh_crlf_and_strict_instruction_inventory`、同一 Git 对象测试 |
| E-I3 指令清单 | 启用严格模式后，受检查的指令文件未列入项目清单 | `test_strict_instruction_inventory_and_code_bom_from_trusted_policy` |

EI 已为自身启用严格清单。其他项目按需启用。外部命令的真实效果仍需独立探测，退出码只能证明约定的退出状态。

**全局穷尽的边界。** 项目契约可运行任意原生程序。假设存在总能判定所有此类程序不变量的检查器 D。给定程序 M 和输入 x，构造项目检查：每次从输入读取自然数 n，模拟 M(x) 最多 n 步，仅在模拟停机时写标记。对所有 n 都不写标记，当且仅当 M(x) 不停机。D 因而可判定停机问题，矛盾。此归约针对无统一输入和资源上界的跨项目语义。固定机器、输入域和步数可作有界验证。下文分别列出 EI 控制逻辑的证明、实测及反例，不把项目程序或模型行为纳入这些证明。

**任意有限个互不重叠目标的恢复。** 对每种操作，令 P、H 分别为单目标模型在待恢复、已提交日志下的可达磁盘状态投影。新增、覆盖、删除分别有 9、10、3 种 P。[闭包检查](../../tools/test_recovery_model.py)逐一验证初态属于 P，H ⊆ P，从 P 重启的每步仍在 P，无中断时有限步回到初态。

对目标数归纳。空序列无需写入。追加一个独立目标只增加一个坐标，激活或撤销该坐标保持其他坐标不变。发布前各坐标在 P，提交时全部在 H，回滚切换日志仍在 P 的直积。中断不改变坐标。逆序撤销可暂停在清理前，再正序清理，因为清理只作用于本坐标。故任意有限次中断后，只要有一次完整恢复且文件操作成功，撤销结果均为初态。此证明只覆盖抽象模型的受管目标，依赖单写者、私有临时路径、签名可区分及原子移动，不涵盖外部抢占、断电或读者隔离。

旧版反例：预先占用固定事务的临时目录，发布日志后建目录失败，恢复会误删原内容。新版在发布前检查空位，规划与恢复均拒绝临时目录、目标、日志和锁路径重叠。[磁盘回归](../../tools/test_transaction_crashes.py)还将三类操作、两种校验模式和目标、备份、暂存各四种签名组合成 384 种判定，与模型逐一比对。

- 指定证据不能被空项或重复参数消除。旧版 `--require ,` 可把空记录用于经验验证，重复参数只检查末组。现在各组按顺序展开，逐项拒绝空白、缺失和非 PASS。按组数归纳，追加一组只能维持或收紧原有条件。未指定时仍只校验记录格式和已有 PASS 的有效性。[实现枚举](../../tools/test_invariants.py)覆盖 84 种选择序列。[真实子进程反例](../../engineering-workflow-kit/tests/test_ewk.py)中内层失败、外层成功，外层回执不能证明内层结果。需要独立结论时分配独立检查 ID。

- Git 状态计数。旧实现将一次重命名计为两项。对于合法的 porcelain v2 NUL 流，归纳起点为空流计数 0。追加头字段不增计数，普通记录增 1，重命名或复制记录增 1 且一次消费原路径，故原路径即使形似头字段也不改变计数或 stash。截断的双路径记录拒绝解析。[实现枚举](../../tools/test_invariants.py)覆盖长度 0–5 的 1,365 种组合，[真实 Git 回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)覆盖重命名、分支和标签同名、游离及未出生分支。
- 同名远端不保证同一来源。把已抓取的远端改指不存在的目录，旧版冷却期内仍返回命中。新版要求解析出的 URL 摘要一致，抓取前后再次比对。相同地址下的服务端变化仍需强制刷新。
- PowerShell 调用顺序。将语句抽象为重置 R、调用 C、其他 N。初始未重置，R 置位，N 保持，C 要求置位并清零。按调用数归纳，每次 C 仅接受自上次 C 或起点以来至少一个 R。旧版接受 CR 与 RCC。[实现枚举](../../tools/test_invariants.py)覆盖长度 0–6 的 1,093 条轨迹。未执行分支内的 R 仍可能通过词法检查，实际执行路径须用原生测试验证。

历史修复回溯包含早期版本和 `83e90cc` 之后的增量。表中回归列给出可执行入口，模型结论另外注明假设。

| 历史修复 | 对应检查 |
| --- | --- |
| `f115cfa`、`50ff22f` 原子部署、Git 状态不可用和 Windows 路径处理 | [旧部署与恢复回归](../../engineering-workflow-kit/tests/test_deploy_and_skill.py)，[证据状态、Guard 和路由回归](../../engineering-workflow-kit/tests/test_ewk.py)。 |
| `1af171e`、`3098e09`、`cf6085e`、`dea9c9f`、`7b448e7` 文件锁重试、安装定位、状态冲突和事务恢复 | [全局安装与生命周期回归](../../adaptive-skills-kit/tests/test_lifecycle.py)覆盖有界重试、无状态参数发现、冲突拒绝、真实写入中断和无效部署元数据。 |
| `c370348`、`f1e5683`、`6d841c9` 候选输入、新鲜度、Git Hooks 和门禁 | [项目生命周期回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)覆盖引用移动、外部输入漂移、不可用输入、Hooks 和实际运行状态。 |
| `77af616`、`d811080` 证据输入、启动失败、目录解析、并发和知识门禁 | [证据回归](../../engineering-workflow-kit/tests/test_ewk.py)与[知识复核](../../engineering-workflow-kit/tests/test_project_lifecycle.py)，包括两端启动失败和同名工具。 |
| `d811080`、`e50d68b` 受信策略和实际安装二进制保真 | [独立验收回归](../../tools/test_verify_candidate.py)与[已安装 PNG 字节核对](../../adaptive-skills-kit/tests/test_lifecycle.py)。 |
| `3be25c8`、`17826bf` Skill 入口兼容预算和安装后文档链接 | [主入口字节预算](../../engineering-workflow-kit/tests/test_deploy_and_skill.py)与[已安装双语 README 的相对链接回归](../../adaptive-skills-kit/tests/test_lifecycle.py)。 |
| [早期经验台账 F02–F03](../../engineering-workflow-kit/reports/evidence-and-decisions.md)中的 PowerShell 编码、公开差异误带本机路径、保护文件及后台等待 | [Guard 与命令执行回归](../../engineering-workflow-kit/tests/test_ewk.py)检查 BOM、机器路径、受保护路径和超时后实际子进程退出。 |
| [早期经验台账 F05](../../engineering-workflow-kit/reports/evidence-and-decisions.md)中的误清用户改动 | [项目生命周期回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)验证清理拒绝脏工作树，归档成果后保留外部工作树与 Stash。此检查覆盖 EI 自管清理入口。 |
| `store.py` 审计发现的 `replace(..., vacant=True)` 非原子 TOCTOU 与非原子回退（F26 / F28） | Windows 仅用 OS 原子 `os.rename`，Linux 仅用 `renameat2(RENAME_NOREPLACE)`；严禁静默退化到 `os.link+unlink` 或 `lexists+os.replace`，底层文件系统不支持（如 WSL 9p `/mnt/d` 返回 `EINVAL`）时安全阻塞（fail-closed）；[真实事务回归](../../tools/test_transaction_crashes.py)覆盖文件/空目录 no-clobber、外部新建保护、原语不可用阻塞与日志发布失败干净回滚，[状态机模型](../../tools/test_recovery_model.py)含非原子替换与 `link+unlink` 双日志反例。 |
| `store.py` 流式目录摘要与 `files()` 过滤语义对齐（F27） | 提取共用 `_ignored_entry(path)`（`path.name == "__pycache__" or path.suffix == ".pyc"`），消除对名为 `.pyc` 普通文件的语义偏差；[真实事务回归](../../tools/test_transaction_crashes.py)与[L3 实现检查](../../tools/test_invariants.py)验证 `signature(T) == ["tree", fingerprint(files(T))]`（含 `.pyc`、`.env.pyc`、`.hidden`、嵌套空目录与字节码变更）。 |
| `ewk.py:append_evidence` 落盘缺 `fsync` 与 Windows 瞬时文件锁重试 | 补齐 `flush+fsync` 与有界 `winerror in {5, 32, 33}` 重试；[证据回归](../../engineering-workflow-kit/tests/test_ewk.py)验证瞬时锁失败后记录保留并成功追加。 |
| 实机多项目（BrimDeck 18 次盲法消融 + RI 9 次盲法消融）暴露的 PS 5.1 `$LASTEXITCODE` 未重置、非 `.ps1` 代码误带 UTF-8 BOM、未审查指令文件扩散与 PR 内部草稿/构建参数泄露 | `ewk.py guard` 与 `verify_candidate.py` 补齐 `$global:LASTEXITCODE = 0` 重置检查、`NO_BOM_EXTS` 新增 BOM 拦截、可选 `strict_instruction_inventory` 严格指令盘点与 LF 归一化字节预算；`lint_pr_body.py` 新增内部草稿词拦截与可重复 `--forbid-regex`；[EWK 回归](../../engineering-workflow-kit/tests/test_ewk.py)、[受信验收回归](../../tools/test_verify_candidate.py)与[生命周期回归](../../adaptive-skills-kit/tests/test_lifecycle.py)均覆盖正反例与 fail-closed 退出码。 |

| 不变量或反例 | 证据与范围 |
| --- | --- |
| 权限/路由/验收/清理规范公式（I01–I06、I14）、双写者证据前缀单调（I17）、工作树归档（I15）、发布恢复（I16）与已知反例（I07、I11、F28） | [不变量与反例套件](../../tools/test_invariants.py)严格区分四个验证层次（不跨层夸大证明范围）：**L1 规范公式枚举**（6,400 授权路由、6,912 验收、256 清理、98 写域、64 暂停状态，仅验证公式自洽，无对应运行时策略引擎，不证明 LLM 遵循）；**L2 有限状态 BFS 模型**（`append_evidence` 双写者、工作树归档、部署发布恢复，各自附删守卫负控制，仅在单写者/原子替换前提下成立）；**数学/协议反例**（ABA、`2^48` 脏后缀鸽笼非单射、二次读取漂移，另在[恢复模型](../../tools/test_recovery_model.py)补入 F28 `link+unlink` 双日志反例）；**L3 真实实现检查**（直接调用 `ewk.py:cmd_check` 与 `store.py:signature/files` 验证真实拒绝与 `.pyc` 等价性）。已接入 `verify_candidate.py` 控制清单与 CI `unittest discover -s tools`。 |
| 正常提交保留所有目标的最终结果。每个建模的中断状态仍能恢复到事务前。已可检测的漂移在改写前被拒绝。 | [共享日志状态机](../../tools/test_recovery_model.py)穷尽新增、更新、删除的 99 个单目标及 10,690 个双目标和三目标抽象状态。包含重复中断、遗失备份和提前提交的负控制。假设路径互不重叠、单个持锁写者、已完成的重命名原子且在进程中断后保留。另有[真实文件事务回归](../../tools/test_transaction_crashes.py)覆盖 13 次子进程硬退出。 |
| 事务正在进行时，读者可能看见部分更新。 | 反例是第一项替换已完成且第二项尚未更改，此时共享日志仍是 PENDING。检查要求提交后全部是新版本，恢复后全部回到原版。 |
| 事务回滚复原登记的目标。更强的「整个目录恢复到原样」命题不成立。 | 反例是在一个原先不存在的父目录下新增文件。回滚后文件不存在，但新建的空父目录仍保留。[真实事务回归](../../tools/test_transaction_crashes.py)固定此边界。同一 state 的单写者前提也由独立进程争锁及释放后重取验证。 |
| 同一事务的目标须互不重叠。 | 旧实现在临时目录中可接受父目录替换和子文件不变的计划，实际却改写了子文件。现在计划及日志校验都拒绝重叠目标。[回归测试](../../adaptive-skills-kit/tests/test_lifecycle.py) |
| 两次观测相同不能证明区间内恒定。 | F17 的抽象轨迹 `A → B → A` 与 `A → A → A` 拥有相同端点。仅观察首尾的判定无法区分两条轨迹。现有实现能核查可观测的净变化。 |
| 事务恢复不能区分所有来源不同的同一状态。 | 例如目标缺失且旧备份有效，可以来自协议中途，也可以来自外部删除。单目标模型只要求拒绝从签名可识别的漂移。 |
| 工作树根与 Git 公共目录可以不同。 | [嵌套 linked worktree 回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)从工作树子目录写入并读取公共 checkpoint。同时验证 detached HEAD 和 `inspect` 输出一致。 |
| 合并枚举 Git 文件不会改变稳定工作树的既有指纹。 | 按 Git 的单字符标签区分未跟踪路径与索引记录，移除标签后分别复用原路径排序和索引顺序。对两类记录的位置归纳，每一步的类型、长度和原始字节完全相同，子模块递归也保持原输入。来自真实 Git 的[回归用例](../../engineering-workflow-kit/tests/test_ewk.py)固定了外观像 Gitlink 的普通文件和 skip-worktree 条目。[Git ls-files 格式](https://git-scm.com/docs/git-ls-files#_output) |
| `.ewk` 路径组件只按宿主实际的分隔符识别。 | POSIX 反斜杠可出现在普通文件名中。旧实现把这种文件误作 `.ewk` 的内容，文件改变后错误接受旧证据。[回归](../../engineering-workflow-kit/tests/test_ewk.py)同时验证普通文件变更令证据过期，而真正的 `.ewk/` 内容仍可排除。 |
| 同一 HEAD 下的脏状态指纹不能唯一标识所有工作树。 | 后缀只有 12 位十六进制，即最多 `2^48` 种值。保持 HEAD 和文件名不变，仅改变一个未跟踪文件的 7 字节内容，就有 `2^56` 种状态。由抽屉原理，至少两个不同状态的后缀必然相同。因此该指纹用于发现变化；不能作为工作树的唯一标识或执行来源证明。 |
| 验收器批量读取已提交对象时，保留逐项读取的内容和控制摘要。 | 输入仅来自候选提交树的变更 blob ID。对请求顺序归纳，每个响应的头部标明预期 ID、类型和字节数，按长度定位内容及末尾分隔符，下一轮从精确的结束位置继续。重复 ID 共享原始缓冲区，删除项维持原有缺失值。截断、对象缺失和多余输出均失败关闭。[回归](../../tools/test_verify_candidate.py)覆盖重复二进制、空内容、删除项和无效批响应。验收器仍依赖控制端完整裸仓和可信工具副本。 |
| 工作树清理可恢复，归档完成依赖 Git 中实际可达的候选。 | 新任务进入 `READY` 前写入工作树私有引用。旧记录首次明确释放时登记，在此之前仍依赖释放方确认归属。创建指向确切候选的共享归档后，才记录 `ARCHIVING` 并调用非强制移除。移除前中断可凭私有引用识别原工作树并重查洁净状态。移除后中断，若目录和 Git 登记均已消失，可仅补写 `ARCHIVED`。同位置新建的工作树没有旧引用，归档引用缺失也令交付门禁失败。[真实中断回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)覆盖移除前后进程退出、临时新增的未跟踪文件、同路径同 SHA 的替代工作树、归档丢失和尾随空格。结论假设持锁的 EI 写者及释放后无外部并发修改。若 Git 中途留下不一致的目录和登记，工具会阻止清理并保留记录。[Git 工作树引用](https://git-scm.com/docs/git-worktree#_refs) |
| 已发布且仍可核验的部署或回滚可以完成恢复而无需调用安装器。 | 用日志操作区分部署目标和显式回滚目标。仅保存版本回执时，旧的 `stable.json` 与目标不同，恢复仍走旧版本。原子保存匹配的稳定回执后，恢复还须核对同一版本归档、契约签名、快照摘要和真实运行探针，再清掉日志。恢复安装前后核对快照，安装器写坏快照时保留日志并拒绝完成。[真实中断回归](../../engineering-workflow-kit/tests/test_project_lifecycle.py)覆盖发布前后中断与快照漂移。假设日志与回执由持锁写者持有，原子替换在进程中断后可见。旧日志、记录缺失、运行漂移和重复退出不会被当作可证明已完成。 |
| `ewk check` 返回通过时，作为 PASS 接受的记录包含真实退出码域的整数 `0` 和有效命令参数列表。 | 逐条检查先核对退出码类型与值，再要求命令列表非空、首项非空且各项均为字符串。任何违反条件的记录都会令整份检查失败。[CLI 回归](../../engineering-workflow-kit/tests/test_ewk.py)使用真实运行生成正常记录，再检查四种字段类型异常。该条件验证记录格式，实际执行证据和当前状态仍按各自门禁核对。 |
| 证据写入在原子替换前中断，已提交记录仍可读取和复核，新的验证命令在看到残留时不会启动。 | `append_evidence` 独占创建临时文件，写完后才替换正式文件。提前退出最多留下临时文件。登记的未跟踪临时文件不会参与该证据文件的 Git 指纹，原始记录和其他输入仍照常检查。[CLI 回归](../../engineering-workflow-kit/tests/test_ewk.py)在临时 JSON 写了一半时真实退出，核对旧记录、命令未执行、残留文件保持、人工确认后归档再成功追加。此结论假设同一文件系统上的原子替换，且不覆盖介质故障或外部写入。 |
| 在目录和条目稳定的前提下，可移植扫描的键和值与原扫描一致。 | 对目录深度归纳。叶节点使用同一份不跟随链接的元数据判定类型及大小，再执行原字节读取和文本扩展名归一化。每个子目录递归保留相对路径前缀，同层按原规则排除缓存和拒绝折叠后重名。二进制字节、链接、缓存和大小限制由[回归测试](../../adaptive-skills-kit/tests/test_lifecycle.py)核对。 |

模型范围为单次事务内最多三个互不重叠的目标。持久化介质故障、执行期间的外部并发修改和路径别名未纳入。真实文件系统中的事务行为由安装、回滚和故障注入测试补充核对。修改 `store.py` 的事务、恢复或回滚函数时同步复核模型。

在同一抽象下，可用归纳推导任意有限个互不重叠的目标。设第 `i` 项的原状态为 `Bᵢ`、目标状态为 `Aᵢ`。初始全部为 `Bᵢ`。单目标引理保证每项在离开 `Bᵢ` 前保存所需备份，恢复到 `Bᵢ` 后可以清理该项。由于目标与暂存路径互不重叠，推进一项不会改变其他项的引理条件。发布历史日志前逐项检查都已达到 `Aᵢ`。恢复时对逆序已处理项归纳，每项复原后保持 `Bᵢ`，未处理项仍可按单目标引理恢复。重复中断只丢失遍历位置，已复原项仍为 `Bᵢ`。因此，完成提交时是全部 `Aᵢ`，完成恢复时是全部 `Bᵢ`。这一推导依赖单写者和原子重命名假设。

目录扫描优化以 `83e90cc` 为对照，在两端隔离部署后交替测量 9 组零变更 `setup.py plan`。Windows 中位耗时从 302.6 毫秒降至 275.8 毫秒，9 组均变快，配对中位收益 23.6 毫秒，高于 15.1 毫秒门槛。WSL 中位耗时为 81.6 与 82.6 毫秒，配对中位变化为慢 0.7 毫秒，低于 4.1 毫秒噪声门槛。两端对照的扫描内容和部署完整性均一致，耗时结论限于此入口。

对只通过 `append_evidence` 写入同一文件的进程，可归纳证明已提交记录只增长。初始记录序列为 `R`。独占创建临时文件将同时进入写入阶段的进程限制为一个。持有者重新读取正式记录，只有它仍精确等于预期的 `R` 才会写 `R + [record]`，以原子替换为提交点。下一次成功写入重复此条件，因此每次提交保留原序列为前缀，读取过旧序列的写入者不能覆盖更新。进入写入前的工作命令可能并发执行，[过期写入者回归](../../engineering-workflow-kit/tests/test_ewk.py)验证了这一界限。外部直接编辑、文件别名和断电持久性不在推导范围内。

`ewk run` 已经取得有效 Git 状态时，直接据此判定当前处于 Git 仓库，省去额外探测。Windows Git trace 从 11 次降至 10 次调用，状态指纹保持一致。以 `047e38b` 进行 9 组隔离配对，记录内容一致。耗时的配对中位收益为 41.8 毫秒，低于预设的 93.8 毫秒门槛，尚无足够证据确认耗时改善。

以 `624901c` 对照合并后的 Git 枚举，在每台主机的同一临时文件系统中执行两版脚本。6 种状态逐一相同，包括未初始化子模块仍返回不可确定状态。带子模块的 `ewk run` 在 Windows 和 WSL 均从 20 次 Git 调用降到 16 次。Windows 9 组均变快，中位耗时从 1,198.0 降到 987.5 毫秒，配对中位收益 199.2 毫秒，高于 88.3 毫秒门槛。WSL 8 组变快，中位耗时从 101.7 降到 93.4 毫秒，配对中位收益 8.7 毫秒，高于 6.9 毫秒门槛。测试命令只验证取证入口自身开销。

单独测量 WSL 一万条索引记录的 `state_id`，两个版本返回同一指纹，配对中位收益 4.3 毫秒，低于 7.8 毫秒门槛。另一项 Windows 探针验证了 SHA-256 格式仓库含暂存和未跟踪文件时的指纹一致性。

独立验收器以 `83e90cc` 为受信基线、`632bd08` 为固定候选。两个版本对已提交的对象得出相同的状态、控制摘要和违规结果，控制器源码指纹按预期随实现改变。批量读取使 Git 调用从 23 次降至 9 次。两端各 9 组均变快，Windows 中位耗时从 1,434.3 降到 683.0 毫秒，WSL 从 127.6 降到 93.1 毫秒。配对中位收益分别为 747.6 与 32.1 毫秒，均高于预先计算的门槛。批响应仍由子进程一次性捕获；解析共享只读缓冲区，内容规则按文件读取所需字节。

单独测量解析已捕获的约 8 MiB 批响应，所有视图指向同一底层缓冲区，内容摘要一致。Python 解析器额外分配峰值约 2.8 KiB。此测量未包含子进程捕获和逐文件内容规则的内存。

Windows 对照 `9a4aad2` 验证同一工作树的已释放清理预览输出一致。新预览用 4 次 Git 调用核对工作树身份，旧版为 3 次；未释放请求提前拒绝，从 2 次降至 1 次。另用旧版 CLI 建立无私有引用的 `READY` 任务，再用新版清理。归档指向原提交，交付检查通过。

在 WSL 临时工作树中模拟目录已经移除、Git 登记仍在的状态，恢复返回阻塞并保留登记、任务记录和归档引用。另在 Windows 和 WSL 隔离安装同一候选，均经已安装的 CLI 完成工作树归档、交付检查和基础设施回滚。

Git 能返回已丢失对象的引用 SHA；仅比较字符串不足以证明归档可用。临时裸仓探针确认该差异，交付检查现在要求归档能解析为实际提交。回归同时覆盖删掉引用和引用仍在但目标对象缺失两种状态。

以 `70bb7cf` 为基线，重复 `setup.py apply` 复用同一次持锁计划中已读取的签名。计划之外的已推广技能仍直接读取，单独执行 `verify` 仍完整扫描。提交前事务对每个计划目标重新计算签名，任一观测改变即在写日志前退出。持续到写入前的漂移仍可被发现，观测之间发生又恢复的改变不在保证范围内。[回归](../../adaptive-skills-kit/tests/test_lifecycle.py)核对同一运行时只预扫一次、计划之后发生的漂移不能写入以及计划外已推广技能仍会阻塞。Windows 9 组配对全部变快，中位耗时从 417.3 降到 359.8 毫秒，配对中位收益 56.9 毫秒，高于 21.0 毫秒门槛。WSL 配对中位收益 4.2 毫秒，低于 11.2 毫秒门槛。测量隔离了两处工具源码变更。

部署记录参与规划的内容及其写入前提取自同一次字节读取。旧实现先解析记录 `A`，再取得签名。若其间外部编辑成 `B`，它可能以 `B` 为前提写入从 `A` 推导的状态，覆盖编辑。现在以 `A` 的签名作为前提，`B` 持续存在时会在写事务日志前拒绝应用。[并发编辑回归](../../adaptive-skills-kit/tests/test_lifecycle.py)核对编辑字节保留、事务历史不变且无 pending 文件。结论覆盖可观测的持续漂移，仍依赖受管写者使用同一把锁。

同一约束适用于由部署工具编辑的全局规则。旧实现可以把规则 `A` 的签名和规则 `B` 的内容拼成一个计划，若写入前回到 `A`，事务仍会发布含 `B` 的结果。现在规则改写及其签名都来自读到的同一份字节。回归复现了该交错并核对现有用户规则和受管规则仍可使用。空文件有自己的签名，缺失文件则没有签名。

在 Windows 的隔离 Codex 安装中，以 `662b8e7` 为对照，记录规划阶段的文件读取次数。现有部署记录和全局规则各从两次降到一次。事务开始前仍重新核验签名。

旧 CORE 目录退役的反例中，工具先通过目录验证，用户随后加入本地草稿，工具却为已变动的目录取得写入前签名并把它移出发现范围。现在接管与退役都从验证过的快照取得事务前提。对普通目录，若原始快照为 `S`，迁移规则只在接受 `S` 时返回 `H(S)`，事务在写日志前核对磁盘仍符合该签名。换行规范化只用于判断兼容性，回滚签名使用原始字节。链接事务只移动已核对的链接对象，目标内容用于判断链接是否合格。这个约束覆盖可观测的持续漂移，受管写者仍须使用同一把锁。[回归](../../adaptive-skills-kit/tests/test_lifecycle.py)核对并发草稿保留、无待恢复事务，以及 CRLF 目录能正常退役并逐字节恢复。

Windows 隔离探针记录了普通兼容目录退役时的规划读取次数，`SKILL.md` 的读取从两次降到一次。另对六张仓库文档 PNG 进行无损重压缩，逻辑体积共减少 32,762 字节。对照 Git 旧版本复核每个文件的解码像素、原始扫描线及所有非 IDAT 数据块，结果完全一致。

回滚的全量预检之后，单个目标仍可能被外部编辑。原协议会移动该目标并清理暂存目录，反例中的编辑随之丢失。现在逐项重验，移动后的对象先留在 `holding`，只有签名等于该事务的替换签名才进入可清理状态。若移动到的是外部编辑，恢复原路径或保留暂存物和事务日志。进程在验签前中断时，重试会再次检查该暂存物。已进入清理阶段的对象继续支持部分删除后的重试。

[有限状态模型](../../tools/test_recovery_model.py)穷举新增、更新、删除及有序二至三目标事务的进程中断与重试，检查正常恢复、外来对象隔离及日志完整性。[本地文件系统回归](../../tools/test_transaction_crashes.py)覆盖预检后编辑、移动前编辑、移动后进程中断和再次恢复。模型假设受管写者共用锁、重命名原子且暂存目录私有，覆盖可观测的持续漂移。

应用阶段也有对应的反例。外部修改发生在目标验签之后、移入备份之前时，旧实现会发布备份签名不符的历史记录。现在只有移动后的备份与计划签名相符，才激活替换内容。若备份包含外部编辑，原路径可用时将编辑移回。原路径已被重建时保留两份内容和待恢复日志。[回归](../../tools/test_transaction_crashes.py)覆盖两种路径，[有限状态模型](../../tools/test_recovery_model.py)覆盖验签前进程中断后的拒绝和数据保留。

以 `b289270` 为对照、`d4c9a56` 为候选，本轮并行化 `lifecycle.py:topology` 与 `ewk.py:state_id` 的独立只读 Git 探测、改用 `store.py` 流式目录摘要与递归跳过重复祖先 `check_path`，并复用 `core_snapshot` 哈希。Windows 宿主非交错各 7 轮实测中位数与观测区间：`lifecycle.py inspect` 从 `710.4 ms [700.4, 737.7]` 降至 `270.5 ms [255.1, 294.6]`（`-61.9%`）；`ewk.py check` 从 `301.8 ms [289.9, 315.3]` 降至 `234.6 ms [217.5, 244.5]`（`-22.3%`）；`setup.py verify` 从 `442.6 ms [379.4, 645.0]` 降至 `308.0 ms [302.2, 316.6]`（`-30.4%`；F27 统一 `_ignored_entry` 后复测 7 轮中位数 `300.4 ms [290.1, 607.9]`，无回归）；零变更 `setup.py plan` 为 `324.1 ms [302.6, 465.5]` 对 `303.1 ms [292.8, 308.6]`（`-6.5%`，因区间重叠不认定为稳定收益）。上述对比未预设冻结 Hillclimb 门槛，WSL 端未单独测量墙钟耗时。体积方面，移除 6 张全仓零引用的旧草图 PNG（保留于 Git 历史）并无损剥离 `ei-eval-pilot.png` 冗余不透明 Alpha 通道（像素级一致，`-2,893 B`）；`d4c9a56` 源码仓库为 `102` 文件 / `1,176,728 B`（较 `b289270` 的 `107` 文件 / `1,398,420 B` 净缩减 `-15.85%`），52 文件共享运行时为 `741,015 B`（F26–F28 移除非原子回退后降为 `740,760 B`，较 `b289270` 的 `733,723 B` 净增 `+7,037 B` / `+0.96%`，如实披露，不宣称运行时缩小）。

### 2026-12-18 补充反例与证明范围

| 命题 | 反例或推导 | 实现检查 |
| --- | --- | --- |
| 文件内容足以确定可执行性 | 同一路径和字节，POSIX 模式从 0644 改为 0755，旧证据仍通过。未跟踪普通文件现记录三个执行位。外部输入仍只绑定字节。 | test_untracked_execution_mode_invalidates_evidence |
| 分块改变摘要 | 对稳定的非可执行普通文件，旧编码为 U、带长度的路径、8 字节文件长度、文件内容。处理前 k 块后的哈希输入为同一前缀及前 k 块的拼接。初始 k=0，每步追加下一块，归纳到 EOF 即得原编码。长度不符拒绝。 | test_state_distinguishes_tagged_untracked_names_from_gitlinks |
| 文件映射相同即可回滚 | 新增空子目录不改变文件映射。严格遍历在叶目录拒绝无受管文件的子树，父目录递归检查所有非忽略子目录，按树高归纳覆盖任意有限深度。根可为空，缓存按原规则忽略。 | test_deployment_directory_drift.py |

以上推导假定遍历期间树稳定且可读。端点之间的 ABA 变化和截断摘要碰撞仍适用原反例。

### 2026-12-26 指令清单与工作树

设 F 为可见文件集合，A 为其中自动识别的指令文件，L 为显式清单。严格检查要求 A ⊆ L ⊆ F。前者等价于 A − L 为空，后者等价于 L − F 为空。只检查前者时，删除唯一列出的文件使 A 为空，旧检查仍通过。未显式配置清单时默认名称仍为可选项。字节预算逐文件按 LF 计算。

Git 强制彩色输出时，新增行首的转义序列使旧解析漏检。固定无色原始差异，独立读取按请求顺序合并。对稳定仓库，各读取返回与同参数串行调用相同的字节，任一读取失败均拒绝。并发写入仍可能产生跨时刻结果。

目录缺失不蕴含 Git 注册消失。集成前逐项检查目标及其祖先，命中任何已注册路径即在写任务记录前退出。检查后新注册的路径仍由 Git 仲裁。
