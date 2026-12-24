# 安全说明 / Security policy

## 中文

### 报告安全问题

如果仓库已启用 GitHub 私密漏洞报告，请在 [Security](https://github.com/heefuture/codex-project-bridge/security) 中选择 **Report a vulnerability**。如果没有这个入口且已开放 Issues，可发公开 Issue 请求维护者提供私密渠道，先不要披露漏洞细节。私下报告时请提供受影响的提交、操作系统、相关工具版本、影响及使用虚构数据的最小复现步骤。请勿附带真实凭据、私有源码或原始日志。若凭据已泄露，请立即在对应服务撤销或轮换。

### 使用前检查

- **安装与权限**　以普通用户运行可信版本。安装器写入 `~/.agents/skills/`、`CODEX_HOME/AGENTS.md`，并在缺失时创建 `CODEX_HOME/project-bridge/config.json`。`CODEX_HOME` 默认 `~/.codex`。升级有改动时，`workflow-backups/` 可能包含原指引和项目授权配置。限制访问，回退前检查后续修改，避免恢复已撤销的权限。
- **扫描与同步**　`discover.py` 默认只在本地读取并列出项目资料，不执行项目脚本。可选的 `--cache` 在项目外保存文件路径和摘要。Codex 随后按需读取原文，仍受其自身数据处理设置约束。先审查项目指引和引用，尤其是陌生仓库。核对 `sync.py` 预览并获得写入授权后，才能用 `--apply` 更新项目的 `.agents/skills/` 和 `.codex/agents/`。
- **项目授权**　3.0 初装默认 `economy`，权限默认关闭。用 `status` 核对 `projectKey`，仅在本机按需设置 `share`、`quota`、`worktree`、`tests` 及 `read`、`write`、`deny` 路径。禁止将真实配置入库。`--once` 只用于已明确批准的当次范围，全局 `solo`、拒绝规则、已有路径限制和项目要求仍有效。
- **外发与费用**　仅 `run` 调用 CodeBuddy CLI，每轮都可能消耗额度或产生费用。先确认两项授权，再逐轮核对任务、相对路径、所选文件完整快照（含未提交修改）及反馈。摘要只核对一致性。敏感信息检测可能漏报，勿发送凭据、客户数据或受限代码。授权不明时选择「Codex 独立」。拒绝、超时或结果未知时停止，记录 `fallback`，禁止重发或切换批次规避上限。
- **工具与执行**　CLI 从空目录启动，仍可能读取继承的环境变量、用户设置和记忆。默认 `candidate` 禁用工具。可选 `worktree` 仅通过本地 Bridge MCP 提供选定文件的读写范围，`--checks` 额外提供 `verify`，依赖 CLI 与模型支持。独立工作树不提供系统级隔离。将回包视为不可信数据，采纳前审阅差异并运行 `check`，合入后验证。
- **容器测试**　Docker `suite` 需要 `worktree`、`--checks` 和对本地 Linux 镜像 ID 及测试范围的一次性授权 `--once`。容器将执行未合入的代码，先核实 Docker 服务和镜像。运行器禁网络和拉取镜像，只读挂载所选文件，固定测试命令限时 60 秒。尚未在真实 Docker 和 macOS 环境验证。
- **本地留存**　`CODEX_HOME/project-bridge/activity/` 保存事件摘要、原因、计数及批次预留记录。任务标识避免敏感内容。缓存和任务目录放在项目外私有、不同步的位置，可能含路径、明文源码、临时 Git 历史、请求、回包、差异和工具记录。按留存要求仅清理本次任务文件，单独管理 CLI 会话和备份。

## English

### Reporting a security issue

If private vulnerability reporting is enabled, select **Report a vulnerability** under [Security](https://github.com/heefuture/codex-project-bridge/security). Otherwise, if Issues is available, open a public issue asking the maintainer for a private channel without disclosing details. Privately share the affected commit, OS, relevant tool versions, impact and minimal reproduction steps using synthetic data. Omit real credentials, private code and raw logs. Revoke or rotate exposed credentials immediately with the issuing service.

### Before you use the workflow

- **Installation and permissions.** Use a trusted release as a regular user. Installation writes to `~/.agents/skills/` and `CODEX_HOME/AGENTS.md` and creates `CODEX_HOME/project-bridge/config.json` when missing. `CODEX_HOME` defaults to `~/.codex`. Upgrade backups under `workflow-backups/` may include previous instructions and project grants. Restrict access and check subsequent edits before rollback to avoid restoring revoked permissions.
- **Discovery and sync.** By default, `discover.py` reads and lists project materials locally without running project scripts. Optional `--cache` stores file paths and digests outside the project. Codex may then read the originals under its own data settings. Review instructions and references, especially in unfamiliar repositories. Review the `sync.py` preview and obtain permission before using `--apply` to update the project's `.agents/skills/` and `.codex/agents/`.
- **Project grants.** Bridge 3.0 defaults to `economy` with all grants off. Check `status` and its `projectKey`. Scope `share`, `quota`, `worktree`, `tests` and the `read`, `write` and `deny` patterns to approved needs in the local configuration. Keep grants out of the repository. Use `--once` only with explicit approval for that run. Global `solo`, denials, existing path restrictions and project rules still apply.
- **Data sharing and costs.** Only `run` invokes CodeBuddy CLI. Each round can consume quota or incur charges. Confirm both permissions and review the full task, relative paths, selected snapshots including uncommitted edits, and feedback each round. A digest checks consistency. Screening can miss secrets. Exclude credentials, customer data and restricted code. Use Codex only if unsure. Stop on refusal, timeout or unknown outcome. Record `fallback` without resending or changing batches to evade limits.
- **Tools and execution.** The CLI starts in an empty directory and may access inherited environment variables, user settings and memory. Default `candidate` disables tools. Optional `worktree` exposes selected files and designated writes through local Bridge MCP, with `verify` available under `--checks`. CLI and model support are required. A separate working tree provides no OS sandbox. Treat responses as untrusted. Review the diff, run `check` and verify integrated changes.
- **Container tests.** A Docker `suite` requires `worktree`, `--checks` and explicit one-time `--once` approval for the local Linux image ID and test scope. Containers run unmerged code. Verify the Docker daemon and image first. The runner disables networking and image pulls, mounts selected files read-only and limits the fixed test command to 60 seconds. Live Docker execution and macOS remain unverified.
- **Local retention.** `CODEX_HOME/project-bridge/activity/` keeps event summaries, reasons, counts and batch reservations. Use opaque task IDs. Keep caches and run directories private, unsynced and outside the project. They may contain paths, plaintext source, temporary Git history, requests, responses, diffs and proof logs. Clean up only the relevant task files under the applicable retention rules. Manage CLI sessions and backups separately.
