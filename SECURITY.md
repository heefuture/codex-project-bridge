# 安全说明 / Security policy

> [!IMPORTANT]
> **3.1 全新安装默认开启全局信任。** 在可分享范围内，CodeBuddy 可收到所选源码全文（含未提交修改），使用现有额度编码和自检。若需逐项目授权，安装时加 `--authorization strict`，已安装则用 `--upgrade --authorization strict`。切换全局设置保留项目授权。
>
> **Fresh 3.1 installs enable global trust.** CodeBuddy may receive full selected source files, including uncommitted changes you may share, and use existing quota for coding and self-checks. To grant access per project, install with `--authorization strict` or switch with `--upgrade --authorization strict`. Global changes preserve individual project grants.

## 中文

### 报告安全问题

如果仓库已启用 GitHub 私密漏洞报告，请在 [Security](https://github.com/heefuture/codex-project-bridge/security) 中选择 **Report a vulnerability**。如果没有这个入口且已开放 Issues，可发公开 Issue 请求维护者提供私密渠道，先不要披露漏洞细节。私下报告时请提供受影响的提交、操作系统、相关工具版本、影响及使用虚构数据的最小复现步骤。请勿附带真实凭据、私有源码或原始日志。若凭据已泄露，请立即在对应服务撤销或轮换。

### 使用前检查

- **安装与权限**　以普通用户运行可信版本。安装器写入 `~/.agents/skills/`、`CODEX_HOME/AGENTS.md`，并在缺失时创建 `CODEX_HOME/project-bridge/config.json`。`CODEX_HOME` 默认 `~/.codex`。升级有改动时，`workflow-backups/` 可能包含原指引和项目授权配置。限制访问，回退前检查后续修改，避免恢复已撤销的权限。
- **扫描与同步**　`discover.py` 默认只在本地读取并列出项目资料，不执行项目脚本。可选的 `--cache` 在项目外保存文件路径和摘要。Codex 随后按需读取原文，仍受其自身数据处理设置约束。先审查项目指引和引用，尤其是陌生仓库。核对 `sync.py` 预览并获得写入授权后，才能用 `--apply` 更新项目的 `.agents/skills/` 和 `.codex/agents/`。
- **授权范围**　安装或升级时指定 `--authorization trusted`，可对未单独配置的项目启用全局信任。升级默认保留旧配置，配置缺失或未写授权字段时按 `strict` 处理。已有项目项即使为空也独立生效，未写授权字段时同样按 `strict` 处理。用 `status` 核对 `projectKey` 和生效设置。禁止将真实配置入库。
- **权限限制**　`trusted` 默认开启 `share`、`quota`、`worktree` 和 `tests`，未设置读写列表时允许项目内全部路径。只设 `read` 或 `write` 时另一项默认为空，写权限包含读取。`--once` 只用于当次明确批准的范围，不能绕过 `solo`、`deny`、显式白名单（含空列表）、信任模式下关闭的权限或项目要求。要完全禁止委派请使用全局 `solo`。
- **外发与费用**　仅 `run` 调用 CodeBuddy CLI，默认 `economy` 优先委派。逐轮核对任务、相对路径、所选文件完整快照及反馈，已授权范围内无需重复询问。授权仅限现有额度，额外费用和其他外部操作须另获批准。每轮可能消耗额度，调用次数和超时限制无法保证账单上限。先核对账户计费设置。摘要只核对一致性。敏感信息检测可能漏报，勿发送凭据、客户数据或受限代码。授权不明时选择「Codex 独立」。
- **工具与执行**　CLI 从空目录启动，仍可能读取继承的环境变量、用户设置和记忆。默认 `candidate` 禁用工具。可选 `worktree` 仅通过本地 Bridge MCP 提供选定文件的读写范围，`--checks` 额外提供 `verify`，依赖 CLI 与模型支持。独立工作树不提供系统级隔离。将回包视为不可信数据，采纳前审阅差异并运行 `check`，合入后验证。
- **容器测试**　Docker `suite` 需要 `worktree`、`--checks` 和对本地 Linux 镜像 ID 及测试范围的一次性授权 `--once`。容器将执行未合入的代码，先核实 Docker 服务和镜像。运行器禁网络和拉取镜像，只读挂载所选文件，固定测试命令限时 60 秒。尚未在真实 Docker 和 macOS 环境验证。
- **运行与恢复**　流式输出包含详细事件和部分消息。600 秒后仍有进展可继续等待，标准输出连续 180 秒无增长即停止。`timeoutSeconds` 硬上限默认 900 秒，最大 1800 秒。标准输出、标准错误分别按 32 MiB 采样检查，采样期间可能超出。拒绝、超时或结果未知时停止，不重发。本地接手记录 `fallback`。仅对符合条件的失败 `candidate` 执行离线 `recover`，逐份检查恢复的完整文件变更并运行 `check`，测试后只能记 `partial` 或 `rejected`。
- **本地留存**　`CODEX_HOME/project-bridge/activity/` 保存事件摘要、失败原因、计时、报告的用量和批次预留记录。`summary` 中的 `first_ms` 来自 CLI 首次标准输出，启动事件也计入。`output_tokens` 仅汇总已报告的输出量，不能用于推算费用。任务标识避免敏感内容。缓存和任务目录放在项目外私有、不同步的位置。原始流 `result-N.jsonl`、`stderr-N.txt`、请求、差异和工具记录可能含路径、明文源码和敏感上下文。按留存要求仅清理本次任务文件，单独管理临时 Git 历史、CLI 会话和备份。

## English

### Reporting a security issue

If private vulnerability reporting is enabled, select **Report a vulnerability** under [Security](https://github.com/heefuture/codex-project-bridge/security). Otherwise, if Issues is available, open a public issue asking the maintainer for a private channel without disclosing details. Privately share the affected commit, OS, relevant tool versions, impact and minimal reproduction steps using synthetic data. Omit real credentials, private code and raw logs. Revoke or rotate exposed credentials immediately with the issuing service.

### Before you use the workflow

- **Installation and permissions.** Use a trusted release as a regular user. Installation writes to `~/.agents/skills/` and `CODEX_HOME/AGENTS.md` and creates `CODEX_HOME/project-bridge/config.json` when missing. `CODEX_HOME` defaults to `~/.codex`. Upgrade backups under `workflow-backups/` may include previous instructions and project grants. Restrict access and check subsequent edits before rollback to avoid restoring revoked permissions.
- **Discovery and sync.** By default, `discover.py` reads and lists project materials locally without running project scripts. Optional `--cache` stores file paths and digests outside the project. Codex may then read the originals under its own data settings. Review instructions and references, especially in unfamiliar repositories. Review the `sync.py` preview and obtain permission before using `--apply` to update the project's `.agents/skills/` and `.codex/agents/`.
- **Scope.** Use `--authorization trusted` on installation or upgrade to trust projects without individual settings. Upgrades preserve existing configurations by default. A missing configuration or absent authorization field defaults to `strict`. Each project entry has its own policy, even when empty, defaulting to `strict`. Check `status` for the `projectKey` and effective settings. Keep real configurations out of the repository.
- **Restrictions.** Trusted projects enable `share`, `quota`, `worktree` and `tests` by default and allow all project paths if neither allowlist is set. If only `read` or `write` is set, the other defaults to empty. Write access includes reading. Use `--once` only for an approved run. It cannot bypass `solo`, `deny`, explicit allowlists (including empty lists), disabled trusted grants or project requirements. Set global mode to `solo` to disable delegation entirely.
- **Data sharing and costs.** Only `run` invokes CodeBuddy CLI. The default `economy` mode favors delegation. Review the full task, relative paths, selected snapshots and feedback each round. Existing grants require no repeated approval within scope. Additional charges and other external actions need separate approval. Each call can consume quota. Call limits and timeouts cannot cap charges. Check account billing settings first. A digest checks consistency. Screening can miss secrets. Exclude credentials, customer data and restricted code. Use Codex only if unsure.
- **Tools and execution.** The CLI starts in an empty directory and may access inherited environment variables, user settings and memory. Default `candidate` disables tools. Optional `worktree` exposes selected files and designated writes through local Bridge MCP, with `verify` available under `--checks`. CLI and model support are required. A separate working tree provides no OS sandbox. Treat responses as untrusted. Review the diff, run `check` and verify integrated changes.
- **Container tests.** A Docker `suite` requires `worktree`, `--checks` and explicit one-time `--once` approval for the local Linux image ID and test scope. Containers run unmerged code. Verify the Docker daemon and image first. The runner disables networking and image pulls, mounts selected files read-only and limits the fixed test command to 60 seconds. Live Docker execution and macOS remain unverified.
- **Runtime and recovery.** Streaming includes verbose events and partial messages. Calls can continue past 600 seconds with progress. They stop after 180 seconds without stdout growth. The hard limit `timeoutSeconds` defaults to 900 seconds and allows up to 1800. The monitor samples stdout and stderr separately at a 32 MiB limit each. Files can grow larger between samples. Stop on refusal, timeout or unknown outcome without resending. Record a local takeover with `fallback`. Use offline `recover` only for eligible failed `candidate` runs. Review complete file changes, run `check` and verify integration. Record only `partial` or `rejected`.
- **Local retention.** `CODEX_HOME/project-bridge/activity/` keeps event summaries, failure reasons, timings, reported usage and batch reservations. In `summary`, `first_ms` reflects first observed CLI stdout, including startup events. `output_tokens` aggregates only reported output usage and cannot establish costs. Use opaque task IDs. Keep caches and run directories private, unsynced and outside the project. Raw streams in `result-N.jsonl` and `stderr-N.txt`, requests, diffs and tool logs may contain paths, plaintext source and sensitive context. Clean up only the relevant task files under the applicable retention rules. Manage temporary Git history, CLI sessions and backups separately.
