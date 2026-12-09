# Engineering-Infrastructure

[English](README.md)

**一套跨 Agent、跨平台、零第三方依赖的共享工程控制面，把代码改动稳妥地带到可验证、可回滚的交付。**

![从修改到可验证交付，依次检查工作区、验证实际结果、完成交付并保留恢复路径。](docs/diagrams/engineering-infrastructure.png)

每个用户环境（Windows 与 WSL 各自独立）只需安装一次，Codex、Claude Code、OpenCode 和 Antigravity 即可通过原生发现路径共享三套 CORE Kit；每个业务仓库继续保留自身的领域规则、测试与部署命令。全部脚本仅使用标准库 Python 3.9+。

[快速开始](#快速开始) · [架构与三套 Kit](#架构与三套-kit) · [核心保证与机械门禁](#核心保证与机械门禁) · [实测结果](#实测结果) · [本地验证](#本地验证) · [实机验收记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md)

## 为什么需要 Engineering-Infrastructure

在真实工程项目中，分支单测变绿并不等于交付安全：上游分支可能已经前进、被 `.gitignore` 忽略的构建产物可能已漂移、PowerShell 5.1 辅助脚本可能吞掉原生退出码、未经审查的指令文件可能悄悄膨胀进上下文，或者全局升级中途失败留下半成品。Engineering-Infrastructure 把这些高频故障点收敛为**确定性 CLI 检查、绑定工作树与构建输入的证据收据，以及可恢复的原子文件系统事务**，而不是堆砌大段散文提示词。

## 架构与三套 Kit

| Kit | 职责与能力 | 核心入口 |
| --- | --- | --- |
| [Engineering Workflow](engineering-workflow-kit/README.md) | 双维度路由（`任务类型 × 风险等级`）、状态与输入文件绑定验证（`run`/`check`）、机械差异与指令守卫（`guard`）、隔离 Worktree 集成、运行态核验与恢复。 | `SKILL.md`（~6.3 KB）· `scripts/ewk.py` · `scripts/lifecycle.py` · `references/specialized-methods.md` |
| [Adaptive Skills](adaptive-skills-kit/README.md) | 优先复用本机/已有能力，存在缺口时查阅 20 项版本锁定目录，按授权隔离暂存与审核，并承担跨端原子部署与回滚。 | `tools/setup.py` · `skills-registry.json` · `skills-lock.json` · [Skills 参考目录](adaptive-skills-kit/skills%20reference.md) |
| [PR Authoring](pr-authoring-kit/README.md) | 遵循目标上游政策，以真实证据驱动双语 PR 规划、起草与审查，内置离线 PR 文案 Linter。 | `SKILL.md` · `tools/lint_pr_body.py` |

默认入口严格控制上下文体积：全局安装只在各 Agent 指令文件写入简短受管块，常驻入口 `engineering-workflow/SKILL.md` 受 6,500 字节单测预算约束；专项方法（`Hillclimb`、`Project-local Verification`、`Interrogate`、`Formal Verification`）仅按需读取。本机部署状态、私人盘点和回滚备份均保留在 Git 仓库之外。

## 快速开始

在已审查的源码检出中使用原生 Python 3.9+，在 Windows 与 WSL 分别执行一次，只勾选实际使用的 Agent：

```sh
python tools/setup.py plan --agents codex claude opencode antigravity
python tools/setup.py apply --agents codex claude opencode antigravity
python tools/setup.py verify
```

- **文件系统前提**：事务激活与回滚依赖操作系统级原子防覆盖移动（Windows NTFS 上为 `os.rename`，Linux/WSL 原生 ext4/xfs/tmpfs 上为 `renameat2(RENAME_NOREPLACE)`）。WSL 请将 `--state` 放在原生 Linux 文件系统（如默认 `~/.engineering-infrastructure`），**不要**放在 `/mnt/*`（WSL 9p 对 `RENAME_NOREPLACE` 返回 `EINVAL`，新版 `store.py` 会安全阻塞）。
- **绑定外部构建输入**：当校验依赖被 Git 忽略的构建产物或外部脚本时，用 `ewk.py run --input FILE` 绑定内容哈希，后续字节变化或文件缺失将立即令旧证据失效。
- **控制根指令体积与扩散**：在项目 `.ewk.json` 中配置 `max_instruction_bytes`、`instruction_files` 及可选 `strict_instruction_inventory: true`，通过 `ewk.py guard` 防止指令文件膨胀与未审查指令扩散。

发现路径、旧版迁移与回滚见 [BOOTSTRAP](BOOTSTRAP.md)，日常演进与维护见 [OPTIMIZE](OPTIMIZE.md)。

## 核心保证与机械门禁

- **Fail-closed 原子事务**：`store.py` 对全局部署与回滚做日志化记录与前后签名核验，恢复时隔离漂移目标，严禁静默退化到非原子 `link + unlink` 或 `lexists + os.replace`。
- **仓库机械门禁（`ewk.py guard`）**：拦截受保护路径误改、`U+FFFD` 乱码、疑似密钥、本机路径泄露、非 ASCII `.ps1` 缺 UTF-8 BOM、`.ps1` 混用 CRLF/LF、PS 5.1 `$ErrorActionPreference='Stop'` / 缺 `$global:LASTEXITCODE = 0` 重置 / `$null` fail-open 陷阱、非 `.ps1` 代码与配置新增 UTF-8 BOM、根指令超字节预算（`--max-instruction-bytes`）及未审查指令文件扩散（`--strict-instruction-inventory`）。
- **离线 PR 卫生检查（`lint_pr_body.py`）**：校验标题格式、双语结构、占位符、`U+FFFD`、本机路径（含正反斜杠 Windows 盘符）、内部草稿残留词，并支持可重复 `--forbid-regex` 扩展项目专属禁词（如离线构建参数或内部集成分支名）。
- **分层不变量与反例验证**：[不变量与反例套件](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_invariants.py) 与 [事务恢复模型](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_recovery_model.py) 显式区分 L1 规范公式枚举、L2 有限状态 BFS 协议模型（含负对照）、数学/协议反例以及 L3 真实实现与进程崩溃回归（[真实事务崩溃测试](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/test_transaction_crashes.py)）。
- **独立提交对象验收**：[verify_candidate.py](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/tools/verify_candidate.py) 从受控裸仓按固定基线 `.ewk.json` 审查精确候选提交，对验证控制文件变更标注 `REVIEW_REQUIRED`。[独立验收流程](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md#独立验收)

## 实测结果

- **跨平台 CI 与生命周期验证**：Windows 与 WSL 均通过全部 8 项离线生命周期场景（覆盖运行态漂移、输入引用变化与失败安装回滚）。GitHub Actions 四矩阵 CI（`ubuntu-22.04` / `windows-latest` × Python `3.9` / `3.13`）离线执行全套单测、不变量模型、目录锁一致性、仓库守卫与冻结评测校验。
- **CLI 热路径性能（Windows `n = 7`，`b289270 → d4c9a56`）**：通过并发只读 Git 查询与流式目录哈希，`lifecycle.py inspect --event resume` 中位数耗时下降 **-61.9%**（`710.4 → 270.5 ms`），`setup.py verify` 下降 **-30.4%**（`442.6 → 308.0 ms`，F27 对齐后复测 `300.4 ms`），`ewk.py check` 下降 **-22.3%**（`301.8 → 234.6 ms`）；零变更 `setup.py plan`（`324.1 → 303.1 ms`）因区间重叠不宣称为稳定收益，WSL 墙钟耗时未单独测速。
- **本机多端与下游实证**：Windows（4 端 NTFS）与 WSL（3 端原生 ext4）已验证一致的共享运行时指纹、零变更重复 `plan`、生产只读回滚预检与隔离 HOME 实际回滚。Windows/WSL 原生 Codex G3 实测验证空白与仓库工作区 3/3 CORE 发现，两项独立下游盲法消融（18 次 + 9 次）印证“精简根指针 + 确定性 Linter”在显著更低 Token 与耗时下达到或超过大段散文手册的效果。[实机验收记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [治理与证据台账](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)

### 历史 Codex 配对试验（冻结于 `5d17a76`；Live 模型评测已暂缓）

六项 Codex 配对试验中，**原生组和完整组均通过 3/6**，完整组每对任务耗时中位数多 **+9.7 秒**。按维护者决策，付费/订阅 Live 模型评测当前处于暂缓状态（`DEFERRED`），确定性 CI 与冻结数据完整性校验继续常驻运行。

![Codex 原生、纯提示词和完整体系在各项任务中的验收结果与会话耗时。](docs/diagrams/ei-eval-pilot.png)

[英文技术报告](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/REPORT.md) · [任务结果与数据](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/RESULTS.md) · [评测目录与复现](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/evaluation)

## 本地验证

使用原生 Python 3.9+ 运行全套离线测试：

```sh
python -I -B -W error::ResourceWarning -m unittest discover -s engineering-workflow-kit/tests
python -I -B -W error::ResourceWarning -m unittest discover -s adaptive-skills-kit/tests
python -I -B -W error::ResourceWarning -m unittest discover -s tools
python -B tools/setup.py sync-reference --check
```

仓库守卫与生命周期夹具：

```sh
python -B engineering-workflow-kit/engineering-workflow/scripts/ewk.py guard --worktree-only
python -B evaluation/analyze.py evaluation/pilot-results.json --check-frozen
python -B evaluation/lifecycle.py
```

`setup.py verify` 负责核验已安装文件与受管指令块；各 Agent 客户端的实际发现能力需在对应全新会话中单独核验。

## 文档索引

- **工作流参考**：[项目生命周期](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) · [专项方法](engineering-workflow-kit/engineering-workflow/references/specialized-methods.md) · [验证规范](engineering-workflow-kit/engineering-workflow/references/verification.md) · [纠正阶梯](engineering-workflow-kit/engineering-workflow/references/correction-ladder.md) · [已蒸馏通用经验](engineering-workflow-kit/engineering-workflow/references/lessons.md)
- **运维与治理**：[BOOTSTRAP](BOOTSTRAP.md) · [OPTIMIZE](OPTIMIZE.md) · [实机验收记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [多 Agent 协作手册](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md) · [治理与证据台账](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)

[贡献指南](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [图稿](docs/diagrams) · [Apache-2.0](LICENSE)
