# PR Authoring Kit

Global [bootstrap](../BOOTSTRAP.md) installs `pr-authoring`. For standalone use, place the whole `pr-authoring` folder in an agent's supported skills directory. The [skill](pr-authoring/SKILL.md) handles planning, drafting, updates, review, and evidence requirements according to the target upstream policy.

Use the [optional scaffold](pr-authoring/pull_request_template.md) and [fictional example](pr-authoring/example.md) as references. Validate every drafted PR title and body with the offline linter:

```sh
python pr-authoring/tools/lint_pr_body.py --title "feat: add a verified engineering workflow" body.md
```

- Pass `--upstream-english-only` when the target repository forbids Chinese sections.
- Pass repeatable `--forbid-regex REGEX` to reject repository-specific internal leaks (for example offline build flags or private integration branch names).
- Built-in checks also reject `U+FFFD` mojibake, backslash and forward-slash Windows drive paths, placeholder tokens, and internal draft markers (`PR 草稿`, `未推送`, `未开 PR`, `DO NOT MERGE`, `WIP DRAFT`).
- Passing lint checks form, not truth: verify every claim against real evidence and obtain publication authority independently.

For a live PR, confirm the exact target branch (`base`) and merge base with the [repository lifecycle](../engineering-workflow-kit/engineering-workflow/references/lifecycle.md) before syncing or pushing—avoid merging `main` into a PR targeting `dev`. Keep local combined integration worktrees separate from the proposed PR's actual head and diff.
