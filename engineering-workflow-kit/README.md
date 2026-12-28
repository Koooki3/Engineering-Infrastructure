# engineering-workflow-kit

新装或升级用户级多端环境请优先使用[三套 Kit 全局部署入口](../BOOTSTRAP.md)（`tools/setup.py`）；旧版单 Skill 部署状态仍可通过本目录 `tools/deploy.py` 维护与回滚。

Git 项目的上下游同步、隔离 Worktree 集成、运行态部署验证、回滚、工作树归档与本地交接见[仓库与工作空间生命周期](engineering-workflow/references/lifecycle.md)。

本 Kit 提供跨项目、跨 Agent（Codex / Claude Code / OpenCode / Antigravity）、跨 OS（Windows / WSL）的最小工程闭环：**双维度风险路由 + 状态与输入绑定证据 + 机械守卫**。PR 起草与评审交接给同级 [pr-authoring-kit](../pr-authoring-kit/README.md)，能力缺口解析交接给 [adaptive-skills-kit](../adaptive-skills-kit/README.md)。

## 目录结构

```text
engineering-workflow/             # 可部署 CORE Skill 单元（打包分发至各 Agent skills 目录）
  SKILL.md                        # ~6.3 KB 常驻路由入口（单测硬预算 < 6,500 B）
  references/                     # 按需参考：workflow / verification / specialized-methods / lifecycle / correction-ladder / lessons
  templates/                      # 最小模板：task-card.md、delivery.md
  scripts/ewk.py                  # run / check / guard / route（stdlib Python ≥3.9）
  scripts/lifecycle.py            # inspect / integrate / deploy / gate / release / checkpoint / knowledge
tools/deploy.py                   # 遗留单 Skill 可逆部署脚本（apply / verify / rollback）
deploy/                           # 遗留模板 plan.example.json 与指令块
tests/                            # 覆盖 ewk、lifecycle、deploy 与 skill 卫生（体积/可移植/链接）
reports/                          # 脱敏运行验收与历史决策报告（不含本机路径与部署状态）
```

## 核心用法

- **双维度路由（`ewk.py route`）**：按影响面与风险分级（`Fast / Standard / Critical`，不按行数），可选 `--task-type {bug,feature,perf,ui,concurrency,release,research}` 输出按需专项方法映射（见 [specialized-methods.md](engineering-workflow/references/specialized-methods.md)）；`concurrency` 与 `release` 禁止降档至 `Fast`。
- **研究工程**：异常解释、算法构造与对照实验见 [research-engineering.md](engineering-workflow/references/research-engineering.md)。确定性示例与检查器位于 `engineering-workflow/examples/contrast_demo.py` 和 `engineering-workflow/scripts/contrast.py`，仅按需使用。
- **研究方法来源**：[experiment-design](https://github.com/hzwer/WritingAIPaper/blob/2019d98440eca8b0776dbe5297fadcf7245c6d4a/skills/experiment-design.md)、[experiment-audit](https://github.com/hzwer/WritingAIPaper/blob/2019d98440eca8b0776dbe5297fadcf7245c6d4a/skills/experiment-audit.md) 和 [claim-evidence-check](https://github.com/hzwer/WritingAIPaper/blob/2019d98440eca8b0776dbe5297fadcf7245c6d4a/skills/claim-evidence-check.md) 固定于提交 `2019d98440eca8b0776dbe5297fadcf7245c6d4a`。
- **绑定证据（`ewk.py run` / `check`）**：
  ```sh
  python engineering-workflow/scripts/ewk.py run --evidence .ewk/ev.json --id unit --input build/app.bin -- <命令>
  python engineering-workflow/scripts/ewk.py check --evidence .ewk/ev.json --require unit
  ```
  记录退出码、耗时、Git 状态指纹（含暂存/未跟踪/子模块）及可选 `--input` 外部文件哈希；任一工作树或输入变化立即使旧 PASS 失效。`append_evidence` 采用独占 `.tmp` 锁、重读前缀校验、`flush + fsync` 与 Windows 瞬时锁有界重试，防止并发写丢记录。
- **机械守卫（`ewk.py guard`）**：
  ```sh
  python engineering-workflow/scripts/ewk.py guard --base origin/main
  python engineering-workflow/scripts/ewk.py guard --worktree-only --max-instruction-bytes 2500 --strict-instruction-inventory
  ```
  对纳入检查的文本（含 `.tex`、`.bib`、`.lean`、`.jsx`），使用 UTF-8，禁止 UTF-16/32 BOM 和 NUL 字节。`.sh` 使用 LF，单独的 CR 也会被拒绝。严格指令清单由项目选择启用，启用前先核对 `instruction_files`。

  读取仓库根 `.ewk.json`（`protected_paths`、`local_path_re`、`bases`、`max_instruction_bytes`、`instruction_files`、`strict_instruction_inventory`），拦截受保护路径误改、`U+FFFD` 乱码、疑似密钥、本机路径、非 ASCII `.ps1` 缺 BOM、`.ps1` 混用 CRLF/LF、PS 5.1 原生命令 `Stop` / 缺 `$global:LASTEXITCODE = 0` 重置 / `$null` fail-open 陷阱、非 `.ps1` 代码/配置新增 UTF-8 BOM、根指令超字节预算及未审查指令文件扩散。
- **仓库生命周期（`lifecycle.py`）**：开工与恢复执行 `inspect --event start|resume`（并发只读 Git 探测）；交付前按适用范围执行 `gate`。

## 兼容矩阵与验证

- **全局适配器**：Windows（Codex、Claude Code、OpenCode、Antigravity）与 WSL（Codex、Claude Code、Antigravity）均通过 `tools/setup.py verify` 与隔离 HOME 升级/回滚验收；Windows 与 WSL 原生 Codex 会话亦已完成 3/3 CORE 自动发现与小修任务实测（详见 [operational.md](reports/operational.md)）。
- **Python 与 CI**：标准库 Python 3.9+；GitHub Actions 四矩阵覆盖 `ubuntu-22.04` / `windows-latest` × Python `3.9` / `3.13`（`-W error::ResourceWarning`）。

## 已知边界

- 未显式通过 `--input FILE` 绑定的 `.gitignore` 忽略文件不参与默认 Git 状态指纹；若验证命令自身修改了工作树，`ewk run` 会拒绝记录为 PASS。
- `ewk.py` 证据提供状态绑定与一致性检查，不是防宿主操作者篡改的密码学证明；多 Agent 并行任务建议各自使用独立证据文件。
- `route` 仅提供启发式风险建议，新发现的真实风险须由执行方即时升档。
- 遗留单 Skill `tools/deploy.py` 不含事务日志；新部署请统一使用 `tools/setup.py`（支持原子日志与漂移安全回滚）。
