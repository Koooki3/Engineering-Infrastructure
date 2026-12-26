# Engineering-Infrastructure

[English](README.md) · [快速开始](#快速开始) · [架构](#架构与三套-kit) · [动手试试](#亲眼看一次验证失效) · [实测结果](#实测结果) · [本地验证](#本地验证)

**Agent 说测试通过了。你正在用的，还是它测过的那个版本吗？**

Engineering-Infrastructure（EI）关联 Git 工作区、验证输入和运行产物。Windows 和 WSL 各安装一次，项目沿用自己的构建、测试和发布流程。

![从检查工作区、验证运行结果到保留可恢复的交付记录。](docs/diagrams/engineering-infrastructure.png)

## 快速开始

在审查过的仓库根目录运行。需要 Python 3.9+ 和 Git 2.31+。CLI 只用标准库。选择所用 Agent，确认计划路径后应用。

```sh
python tools/setup.py plan --agents codex claude opencode antigravity
python tools/setup.py apply --agents codex claude opencode antigravity
python tools/setup.py verify
```

确认 `integrity: OK`，重复计划应显示 `changes: []`。在新会话检查 Skill 发现。WSL 状态须放在支持原子无覆盖移动的原生文件系统上。

[路径与迁移](BOOTSTRAP.md) · [维护与回滚](OPTIMIZE.md)

## 架构与三套 Kit

| 调用入口 | 何时使用与核对内容 |
| --- | --- |
| [engineering-workflow](engineering-workflow-kit/README.md) | 修复缺陷、集成或部署，核对风险级别、工作树、指定检查和实际运行版本 |
| [adaptive-skills](adaptive-skills-kit/README.md) | 补齐缺少的能力，核对本机命中项、来源指纹和授权条件 |
| [pr-authoring](pr-authoring-kit/README.md) | 准备上游贡献，核对上游规范、双语正文和离线检查 |

在项目契约中定义构建、测试、安装和探测命令。[生命周期指南](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) 说明运行版本核验与恢复。

## 亲眼看一次验证失效

即使 Git 工作树干净，构建输入也可能已经改变。EI 可以记录输入文件的 SHA-256，在交付前重新比对。

```mermaid
flowchart LR
  A["记录输入摘要"] --> B["执行检查"]
  B -->|失败| F["FAIL"]
  style F fill:#ffe4e6,stroke:#be123c,color:#881337
  B -->|成功| G{"指定 ID 已记录输入？"}
  G -->|否| F
  G -->|是| C{"复核时输入一致？"}
  C -->|是| D["PASS"]
  C -->|否| E["STALE"]
  classDef ok fill:#ccfbef,stroke:#087663,color:#06483c
  classDef stale fill:#fff0d5,stroke:#a9530b,color:#713503
  class D ok
  class E stale
```

在**新建的临时克隆**中从根目录运行，遇意外错误先停止。首次检查通过。把有效 JSON 从 `1` 改为 `10` 后，末次检查报告 `STALE input` 并返回 1。Git 忽略两个示例文件。

```sh
cd engineering-workflow-kit/engineering-workflow/scripts
python -c "open('evidence-data.json','x').write('1')"
python -B ewk.py run --id parse --evidence evidence-demo.json --input evidence-data.json -- python -m json.tool evidence-data.json
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
python -c "open('evidence-data.json','a').write('0')"
python -B ewk.py check --evidence evidence-demo.json --require-input parse evidence-data.json
```

每个必需文件使用一项 `--require-input ID FILE`，路径相对 `--repo` 解析，默认使用当前目录。指定检查须通过并记录指纹。命令是否使用该文件需单独验证。

每轮使用新证据文件。独立步骤分别分配 ID 并要求通过。批处理总退出码不能说明每一步的结果。

## 核心保证与机械门禁

- **仓库** · Guard 检查编码、Shell 换行和 PowerShell 退出码。启用 `strict_instruction_inventory` 后，显式配置的 `instruction_files` 须覆盖所有指令文件，且每项都须存在。
- **能力** · [能力目录](adaptive-skills-kit/skills%20reference.md) 区分内置、可迁移和本机能力。默认 `REPORT_ONLY` 要求审查后激活第三方 Skill。
- **恢复** · 更新逐项记录受管改动。恢复依赖单写者、私有临时路径和原子移动。读者可能看到中间状态。 [证明与反例](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md#现场反例与检查边界)

## 实测结果

| 验收问题 | 观测结果 |
| --- | --- |
| 重复安装会改写什么？ | Windows 四端、WSL 三端的重复计划均为零变更。 |
| 检查是否更快？ | EI 仓库 Windows 七组配对中位数从 282.1 降至 262.5 毫秒。WSL 区间重叠。 |
| 任务通过率提高了吗？ | 冻结的六任务 Codex 试验中，两组均为 3/6。完整配置耗时更长，配对差值中位数为 9.7 秒。 |

![Codex 试验逐任务验收结果和会话耗时。](docs/diagrams/ei-eval-pilot.png)

图中每个标记代表一次尝试。仅提示词组覆盖两个任务。▲ 表示 CLI 启动失败。

[实机记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [试验方案](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/PROTOCOL.md) · [结果与数据](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/evaluation/RESULTS.md)


## 本地验证

在仓库根目录使用原生 Python 3.9+ 运行全套离线测试：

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

`setup.py verify` 核验已安装文件和受管指令。各客户端的 Skill 发现需在新会话核验。

## 文档索引

- **工作流参考**：[项目生命周期](engineering-workflow-kit/engineering-workflow/references/lifecycle.md) · [专项方法](engineering-workflow-kit/engineering-workflow/references/specialized-methods.md) · [验证规范](engineering-workflow-kit/engineering-workflow/references/verification.md) · [纠正阶梯](engineering-workflow-kit/engineering-workflow/references/correction-ladder.md) · [已蒸馏通用经验](engineering-workflow-kit/engineering-workflow/references/lessons.md)
- **运维与治理**：[BOOTSTRAP](BOOTSTRAP.md) · [OPTIMIZE](OPTIMIZE.md) · [实机验收记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/engineering-workflow-kit/reports/operational.md) · [多 Agent 协作手册](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/multi-agent-playbook.md) · [治理与证据台账](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/docs/governance/requirements-eval-ledger.md)

**参考资料**：[Lauren Tan 的工程演讲](https://ai.engineer/code/2026/talks/lauren-tan) · [OpenAI 工程实践](https://openai.com/index/harness-engineering/) · [Agent Skills 规范](https://agentskills.io/specification)

[贡献指南](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CONTRIBUTING.md) · [变更记录](https://github.com/Koooki3/Engineering-Infrastructure/blob/main/CHANGELOG.md) · [图稿](https://github.com/Koooki3/Engineering-Infrastructure/tree/main/docs/diagrams) · [Apache-2.0](LICENSE)
