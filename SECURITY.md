# 安全说明 / Security policy

## 中文

### 报告安全问题

如果仓库已启用 GitHub 私密漏洞报告，请在 [Security](https://github.com/heefuture/codex-project-bridge/security) 中选择 **Report a vulnerability**。如果没有这个入口且已开放 Issues，可发公开 Issue 请求维护者提供私密渠道，先不要披露漏洞细节。私下报告时请提供受影响的提交、操作系统、相关工具版本、影响及使用虚构数据的最小复现步骤。请勿附带真实凭据、私有源码或原始日志。若凭据已泄露，请立即在对应服务撤销或轮换。

### 使用前检查

- **安装与权限**　以普通用户运行可信版本。安装器会写入 `~/.agents/skills/` 和 `CODEX_HOME/AGENTS.md`（默认 `~/.codex/AGENTS.md`），影响后续项目。升级备份可能包含原有指引，请限制 `CODEX_HOME/workflow-backups/` 的访问权限。
- **扫描与同步**　`discover.py` 默认只在本地读取并列出项目资料，不执行项目脚本。可选的 `--cache` 在项目外保存文件路径和摘要。Codex 随后按需读取原文，仍受其自身数据处理设置约束。先审查项目指引和引用，尤其是陌生仓库。核对 `sync.py` 预览并获得写入授权后，才能用 `--apply` 更新项目的 `.agents/skills/` 和 `.codex/agents/`。
- **外发与费用**　委派脚本只有 `run` 会调用 CodeBuddy CLI，每轮都可能消耗额度或产生费用。先确认允许外发和使用额度，再逐轮审阅请求全文，包括任务、相对路径、所选文件的完整快照（含未提交修改）和返工反馈。请求哈希只核对内容一致性。敏感信息检测可能漏报，勿发送凭据、客户数据或受限代码。授权不明时选择「Codex 独立」，跳过 CodeBuddy。超时或结果不明时不要重发。
- **运行环境与留存**　脚本在空目录中启动 CLI 并限制工具，未创建系统级沙箱。CLI 仍可能读取继承的环境变量、用户设置和会话记忆。使用可信的 CLI 和最少必要权限。任务和缓存放在项目外的私有、不同步目录。运行目录可能保留明文源码、请求、回包、差异和错误日志。委派脚本不自动合入候选代码，采纳前请审查差异、运行 `check` 并测试。按保留要求清理本次任务文件，另行管理 CLI 会话。

## English

### Reporting a security issue

If private vulnerability reporting is enabled, select **Report a vulnerability** under [Security](https://github.com/heefuture/codex-project-bridge/security). Otherwise, if Issues is available, open a public issue asking the maintainer for a private channel without disclosing details. Privately share the affected commit, OS, relevant tool versions, impact and minimal reproduction steps using synthetic data. Omit real credentials, private code and raw logs. Revoke or rotate exposed credentials immediately with the issuing service.

### Before you use the workflow

- **Installation and permissions.** Run a trusted release as a regular user. The installer writes to `~/.agents/skills/` and `CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`), affecting future projects. Restrict access to `CODEX_HOME/workflow-backups/` because upgrades can save previous instructions there.
- **Discovery and sync.** By default, `discover.py` reads and lists project materials locally without running project scripts. Optional `--cache` stores file paths and digests outside the project. Codex may then read the originals under its own data settings. Review instructions and references, especially in unfamiliar repositories. Review the `sync.py` preview and obtain permission before using `--apply` to update the project's `.agents/skills/` and `.codex/agents/`.
- **Data sharing and costs.** Only the delegation script's `run` action invokes CodeBuddy CLI. Each round may consume quota or incur charges. Confirm permission to share data and spend quota. Review each full request, including the task, relative paths, complete selected file snapshots (including uncommitted changes) and revision feedback. The request hash only checks consistency. Screening can miss secrets. Exclude credentials, customer data and restricted code. If authorization is unclear, request Codex-only mode to skip CodeBuddy. Avoid resending after a timeout or unknown outcome.
- **Runtime and retention.** The script launches the CLI in an empty directory with restricted tools. It does not create an OS sandbox. The CLI may access inherited environment variables, user settings and session memory. Use a trusted CLI with minimal privileges. Keep tasks and caches in private, unsynced directories outside the project. Run directories may retain plaintext source, requests, responses, diffs and error logs. The delegation script leaves integration to you or Codex. Review the diff, run `check` and test before adopting changes. Clean up task files according to your retention policy and manage CLI sessions separately.
