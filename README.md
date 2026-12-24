# Codex Project Bridge 3.0

简体中文 · [English](README.en.md)

让 Codex 在新会话中接着做已有项目。打开项目后说「继续推进项目」，Codex 会先核对适用规则、最近进度和 Git 工作区，再按当前目标继续。只想了解进展时，说「只读接管，告诉我上次做到了哪里」。

仓库提供两个 Codex 技能。[`$project-bootstrap`](project-bootstrap/SKILL.md) 负责只读接管项目。可选的 [`$codebuddy-delegate`](codebuddy-delegate/SKILL.md) 把获准外发的编码任务交给 CodeBuddy CLI，Codex 负责审查差异、合入和验证。技能原文和默认指引主要使用中文。

> 本项目由第三方独立维护，与 Codex、CodeBuddy、Claude Code 和 Cursor 的提供方均无隶属关系，也未获得其官方背书。各产品名称和商标归其权利人所有。

## 工作流程

```mermaid
flowchart TD
    A["已有项目和本次目标"] --> B["本地扫描规则、角色、技能和交接记录"]
    B --> C["Codex 阅读原文，核对 Git 与进度"]
    C -->|仅查询| D["报告进展和待核实项"]
    C -->|继续开发| E["status 核对设置，plan 记录各任务分工"]
    E --> F{"适合委派且外发和额度均已授权？"}
    F -->|否| G["Codex 处理并记录原因"]
    F -->|是| H["prepare 离线预览，核对全文和范围"]
    H --> I["run 调用 CodeBuddy CLI，使用候选或工作树模式"]
    I -->|失败或结果未知| K["停止该任务并记录 fallback"]
    K --> G
    I -->|返回候选| L["Codex 审核差异并执行 check"]
    L -->|获准返工| M["revise 生成新预览，核对后续改"]
    M --> I
    L -->|审核结束| N["按块合入并验证，finish 记录结果"]
    G --> J["summary 汇总批次，单列未完成和部分采纳"]
    N --> J
```

| 资料来源 | 接管时查找的内容 |
| --- | --- |
| Codex | `AGENTS.md`、`AGENTS.override.md`、`.agents/skills`、`.codex/agents` |
| CodeBuddy | `CODEBUDDY.md`、`.codebuddy` 下的规则、角色和技能 |
| Claude Code | `CLAUDE.md`、`.claude` 下的规则、角色、技能和命令 |
| Cursor | `.cursorrules`、`.cursor/rules` 中的 Markdown 与 MDC 文件、可识别的技能和角色 |
| 通用项目 | README、交接与开发计划、技术决策、验收记录、技术栈和 Git 现状 |

无需启动其他编辑器。Claude Code 与 Cursor 的兼容范围限于读取项目资料，不会调用它们的模型、钩子或插件。项目进度以可核实的文件和 Git 状态为准，历史授权不会沿用。

## 安装

准备 Git、Python 3.13+ 和 Codex。安装脚本无需 CodeBuddy，不调用模型。提供 Windows 和 macOS 操作步骤，**macOS 尚未经过实机验证**。

```sh
git clone https://github.com/heefuture/codex-project-bridge.git
cd codex-project-bridge
```

**Windows（PowerShell）**

```powershell
python --version
python -I install.py
```

**macOS（终端）**

```sh
python3 --version
python3 -I install.py
```

安装器把技能放入 `~/.agents/skills/`，将[默认指引](default-instructions.md)加入 `CODEX_HOME/AGENTS.md`。`CODEX_HOME` 默认为 `~/.codex`。首次安装时，安装器将[配置模板](codebuddy-delegate/references/config.default.json)复制到 `CODEX_HOME/project-bridge/config.json`，已有配置原样保留。若存在优先级更高的 `AGENTS.override.md`，请核对指引是否生效。新开 Codex 对话即可使用，也能显式调用 `$project-bootstrap`。

仅在委派编码时需要 Node.js 和已登录的 CodeBuddy CLI。用 `codebuddy --version` 核对安装。Windows 入口使用 `%USERPROFILE%\AppData\Roaming\npm\codebuddy.cmd`。macOS 入口在 Codex 环境的 `PATH`、`/opt/homebrew/bin`、`/usr/local/bin` 等目录查找 `codebuddy`，无需 PowerShell。

## 使用与数据传输

| 对 Codex 说 | 分工 |
| --- | --- |
| 继续推进这个功能 | 初装默认 `economy`（节省额度）。可独立验收的实现、修复、重构、测试和文档优先委派，同类小改合并处理 |
| 这次用智能模式 | `smart` 优先委派成组实现，零散小改和文档通常由 Codex 处理 |
| 这次 Codex 独立 | `solo` 保留只读接管，跳过 CodeBuddy 调用。全局 `solo` 不能由项目配置解除 |

### 先确认设置和授权

在目标项目根目录查看本机生效设置与 `projectKey`。以下命令只读，不调用模型。

```powershell
python -I -B -X utf8 "$HOME/.agents/skills/codebuddy-delegate/scripts/delegate.py" status --project "$PWD"
```

```sh
python3 -I -B -X utf8 "$HOME/.agents/skills/codebuddy-delegate/scripts/delegate.py" status --project "$(pwd -P)"
```

初装默认每次超时 900 秒、最多续改 2 次、每批最多预留 6 次调用，含续改和已预留的失败尝试。**项目权限默认关闭**。按用户实际授权在本机配置的 `projects` 下用 `projectKey` 设置 `share`（外发）、`quota`（使用额度）、`worktree`（自主工具）和 `tests`（自检）。`read`、`write` 和 `deny` 使用项目相对路径模式，写权限包含读取，拒绝优先。已明确批准当次范围时可用 `--once`，不会保存授权，仍受 `solo`、拒绝规则、已有路径限制和项目要求约束。详见[两端命令和配置样例](codebuddy-delegate/references/dispatch.md)。

### 选择执行方式

只有调度器的 `run` 会启动 CodeBuddy CLI。每轮先审阅任务、路径、所选 UTF-8 文件全文（含未提交内容）和反馈，确认允许外发并使用额度。模式、登录和预览摘要都不能代替授权。两种方式都由 Codex 审核并合入，调度器不写回原项目。

- **默认 `candidate`** 适合日常改代码。真实 CLI 已验证能返回候选文件。此模式禁用工具，只用私有临时目录保存请求和差异，无需额外的 Git 工作树。
- **可选 `worktree`** 将所选快照放入项目外的临时 Git 工作树，不带原仓库历史。Bridge MCP 仅提供选定文件的读取、检索和指定文件的写入。适合让 CodeBuddy 自主查阅和反复修改。CLI 和模型都需支持 MCP。只返回模拟调用文字会被拒绝，当前仅通过离线联调。`--checks` 额外提供 `verify`，最后写入后须通过有效检查。Python 编译、JSON 解析和固定文本断言只能验证各自覆盖的内容。
- **可选 Docker 测试** 需 `worktree`、`--checks`、任务中的 `suite` 和针对镜像、测试范围的一次性授权 `--once`。使用已核实的本地 Linux 镜像完整 ID，禁拉取、禁网络、只读挂载所选文件，只运行固定 Python 或 Node 测试命令，限时 60 秒。容器会执行未合入代码，真实 Docker 环境尚未验证。

### 查看结果与留存

一次需求使用一个 `batch`，每个独立任务一个 `id`。`plan` 记录分工。拒绝、超时或结果未知时停止该任务，不自动重发。用 `fallback` 记录接手原因，其余独立任务可继续。合入前运行 `check`。`finish` 仅在实际改动与候选一致时记 `accepted`，放弃用 `rejected`。部分采纳在交付时单列。

`summary` 区分 CLI 启动、可审核候选、完整采纳和失败。自检、固定断言、容器套件与 Codex 报告的测试数口径不同，不能相加或推算费用和节省比例。`CODEX_HOME/project-bridge/activity/` 保存活动摘要、原因、计数和批次预留记录，只覆盖经调度器记录的动作。

临时目录可能保留源码、路径、回包和差异，请放在项目外的私有位置并按任务清理。独立目录不提供系统级隔离。CLI 可附加自身设置、记忆和会话上下文。敏感项目应选「Codex 独立」，并单独核对 Codex 的数据处理设置。

## 接管与可选同步

默认只读。在待接管项目根目录运行下列命令可手工检查索引。将示例文件替换为本次目标，每个文件使用一个 `--target`。请使用物理路径，避开符号链接。

**Windows（PowerShell）**

```powershell
python -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$PWD" --target src/app.ts --target tests/app.test.ts
```

**macOS（终端）**

```sh
python3 -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$(pwd -P)" --target src/app.ts --target tests/app.test.ts
```

先检查 `warnings`，阅读 `read` 中的适用原文，再核对 `review` 中范围不确定的规则。扫描器只标记 Git 仓库，Codex 另行核实分支、改动与近期提交。缺少证据的进度保留为未验证。详见[引用和冲突处理](project-bootstrap/references/resolution.md)。

- **缓存**。可选的 `--cache` 接受项目外私有目录的绝对路径。首次运行建立基线，以后用路径和内容摘要报告索引内的新增、修改和删除。缓存不保存文档正文，路径仍应保密。
- **同步**。仅在需要注册项目原生入口时，使用同目录的 `sync.py --project <绝对路径>` 预览。优先采用项目已有的同步方式。审读来源、确认同名冲突和复杂元数据后，经明确授权再加 `--apply`。脚本保留手写入口，仅更新校验一致的受管入口，过期项只报告。生成的角色默认只读，技能仍引用原目录。

## 升级与回退

若旧版仓库仍使用旧地址，在其目录内执行 `git remote set-url origin https://github.com/heefuture/codex-project-bridge.git`。核对分支和工作区后用 `git pull --ff-only` 更新。Windows 执行 `python -I install.py --upgrade`，macOS 执行 `python3 -I install.py --upgrade`。

升级识别早期 Windows 版、`64d099f` 和 `fed41f7` 受管文件指纹，支持已知旧版智能模式及节省额度指引。手写冲突、混合版本、未知文件指纹或受管路径包含链接时会停止。重复安装同版不会重复追加指引，已有用户配置会保留。

升级有改动时，安装器输出 `CODEX_HOME/workflow-backups/` 下的备份路径。回退前核对安装后是否有本地修改，尤其是新增的配置和授权。按 `added.json` 仅移除本次新增且未再修改的文件。`skills/` 下的条目对应 `~/.agents/skills/`，`AGENTS.md` 和 `project-bridge/config.json` 相对 `CODEX_HOME`。按同一映射恢复备份中存在的原文件。保留后续手写内容，冲突时先手动比对。

## 离线测试

在本仓库根目录执行 `python3 -X utf8 -B -m unittest discover -s tests -v`，Windows 将 `python3` 换成 `python`。测试使用临时文件和模拟响应。Windows 用例覆盖 PowerShell 入口，macOS 用例使用模拟 CLI 检查会话参数、标准输入、超时终止及路径保护。测试不验证真实登录、计费或服务响应。

[GitHub Actions](.github/workflows/offline.yml) 仅支持手动触发。在 Actions 中选择 **Offline verification → Run workflow** 可运行两个系统的测试，每个平台限时 5 分钟。

## 许可与安全

本项目采用 [MIT 许可证](LICENSE)。报告安全问题前请阅读[安全政策](SECURITY.md)。
