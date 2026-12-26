# Codex Project Bridge 3.2

简体中文 · [English](README.en.md)

让 Codex 在新会话中接着做已有项目。打开项目后说「继续推进项目」，Codex 会先核对适用规则、最近进度和 Git 工作区，再按当前目标继续。只想了解进展时，说「只读接管，告诉我上次做到了哪里」。

仓库提供两个 Codex 技能。[`$project-bootstrap`](project-bootstrap/SKILL.md) 负责只读接管项目。可选的 [`$codebuddy-delegate`](codebuddy-delegate/SKILL.md) 把获准外发的编码任务交给 CodeBuddy CLI，Codex 负责审查差异、合入和验证。技能原文和默认指引主要使用中文。

> [!IMPORTANT]
> **全新安装默认信任所有未单独配置的项目。** 在你有权分享的范围内，Codex 可将任务、相对路径、所选文件全文（含未提交改动）和反馈发给 CodeBuddy，使用现有额度编写代码、运行自检，无需逐次询问。安装本身不调用模型。实际调用会消耗额度，未授权额外付费或其他外部操作，请先核对账户计费设置。
>
> 如需按项目授权，首次安装用 `python -I install.py --authorization strict`，已安装用 `python -I install.py --upgrade --authorization strict`。macOS 将 `python` 换成 `python3`。已有项目授权独立保留。希望完全停用委派时用全局 `solo`。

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
    H --> I["run 流式调用 CLI，按计划使用 direct、candidate 或 worktree"]
    I -->|失败或结果未知| K["停止外发，不自动重试"]
    K -->|符合条件的候选| O["recover 离线提取完整文件，审查并 check"]
    O --> P["本地核验后只记 partial 或 rejected"]
    P --> J
    K -->|本地接手| Q["记录 fallback"]
    Q --> G
    I -->|返回变更| L["Codex 审核差异并执行 check"]
    L -->|获准返工| M["revise 生成新预览，核对后续改"]
    M --> I
    L -->|审核结束| N["按需合入并验证，finish 记录结果"]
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

无需启动其他编辑器。Claude Code 与 Cursor 的兼容范围限于读取项目资料，不会调用它们的模型、钩子或插件。项目进度以可核实的文件和 Git 状态为准。每次按本机配置和当前项目要求核对权限，历史会话中的一次性批准不会沿用。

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

安装器把技能放入 `~/.agents/skills/`，将[默认指引](default-instructions.md)加入 `CODEX_HOME/AGENTS.md`。`CODEX_HOME` 默认为 `~/.codex`。全新安装按[配置模板](codebuddy-delegate/references/config.default.json)创建 `CODEX_HOME/project-bridge/config.json`。安装和升级均可指定 `--authorization trusted` 或 `--authorization strict`，只切换全局授权。若存在优先级更高的 `AGENTS.override.md`，请核对指引是否生效。新开 Codex 对话即可使用，也能显式调用 `$project-bootstrap`。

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

查看 `settings.authorization` 确认当前项目的生效授权。`mode` 决定分工，`authorization` 决定可用权限。默认每项最多续改 2 次、每批最多预留 6 次调用，含续改和已预留的失败尝试。调用次数上限不能限制实际费用。

| 项目配置 | 生效规则 |
| --- | --- |
| `projects` 中没有该 `projectKey` | 使用全局授权。全新安装为 `trusted`。本机配置缺失或旧配置没有该字段时为 `strict` |
| 已有项目项，含空对象 | 使用项目自己的 `authorization`，省略时为 `strict`。全局信任不会放宽已有项目范围 |
| `trusted` | `share`（外发）、`quota`（使用额度）、`worktree`（自主工具）、`tests`（自检）默认开启，未设读写白名单时均为 `["**"]`。显式 `false` 仍有效 |
| `strict` | 仅开启项目明确授予的权限。已明确批准当次范围时可用 `--once` 补充授权，不写入配置 |

`read`、`write` 和 `deny` 使用项目相对路径模式。指定任一读写列表时，另一项省略即为空，写权限包含读取。`--once` 不能绕过 `solo`、`deny`、显式白名单（含空列表）、信任模式下关闭的权限或项目要求。详见[两端命令和配置样例](codebuddy-delegate/references/dispatch.md)。

### 选择执行方式

**直接编码**　在可信仓库里说「这次直接编码」即可临时使用。要设为本机默认，在 Bridge 仓库运行 Windows 命令 `python -I install.py --upgrade --mode direct`，macOS 使用 `python3 -I install.py --upgrade --mode direct`。改回 `--mode economy` 可恢复候选方式。授权独立保留。

简单任务由 Codex 通过标准输入传目标、文件范围和验收条件。复杂任务先交接方案，CodeBuddy 读完指定文档后在原项目修改，按需运行指定检查。Codex 核对实际差异和新增文件，返工续用原会话。无需再复制代码。

直接写入要求项目为 trusted、允许工具、无路径限制、有 Git 提交且目标干净。已有改动时可先采用候选方式。原项目启动的 CLI 可能加载项目上下文，宿主机测试会执行代码。中断或拒绝采纳不会自动撤销，请先核对实际文件。

只有调度器的 `run` 会启动 CodeBuddy CLI。每轮由 Codex 核对离线预览、外发范围和额度权限。已授权的常规工作无需重复询问。当前用户限制、项目保密要求及专项审批仍有效。Codex 负责审核与验收。direct 直接写原项目，其他方式由 Codex 选择合入。

- **默认 `candidate`** 适合日常改代码。真实 CLI 已验证能返回候选文件。此模式禁用工具，只用私有临时目录保存请求和差异，无需额外的 Git 工作树。
- **可选 `worktree`** 将所选快照放入项目外的临时 Git 工作树，不带原仓库历史。Bridge MCP 仅提供选定文件的读取、检索和指定文件的写入。适合让 CodeBuddy 自主查阅和反复修改。CLI 和模型都需支持 MCP。只返回模拟调用文字会被拒绝，当前仅通过离线联调。`--checks` 额外提供 `verify`，最后写入后须通过有效检查。Python 编译、JSON 解析和固定文本断言只能验证各自覆盖的内容。
- **可选 Docker 测试** 需 `worktree`、`--checks`、任务中的 `suite` 和针对镜像、测试范围的一次性授权 `--once`。使用已核实的本地 Linux 镜像完整 ID，禁拉取、禁网络、只读挂载所选文件，只运行固定 Python 或 Node 测试命令，限时 60 秒。容器会执行未合入代码，真实 Docker 环境尚未验证。

### 运行时限与离线恢复

CLI 需支持 `--output-format stream-json --include-partial-messages --verbose`。600 秒为软阈值，标准输出持续增长时可继续等待。连续 180 秒没有标准输出增长会停止，只有标准错误输出也会超时。`timeoutSeconds` 是单次硬上限，默认 900 秒，可设 10 至 1800 秒。`--timeout` 只能在配置范围内设置。调度器分别抽查标准输出和标准错误文件，任一超过 32 MiB 即停止，采样间隔内可能短暂超出。

一次需求使用一个 `batch`，每个独立任务一个 `id`。`plan` 记录分工。拒绝、超时或结果未知时停止该任务，不自动重发。用 `fallback` 记录本地接手原因，其余独立任务可继续。

若本版的 `candidate` 因超时、回包格式或内容筛查失败，可将上面 `delegate.py` 命令中的 `status --project …` 换成 `recover --rundir "<runDir>"`，填入 `prepare` 返回的原运行目录。它离线核对原始快照和输出摘要，只尝试提取通过检查的完整文件变更。没有可用结果就留在本地处理。恢复不会调用模型、补写截断内容或修改原项目。审查候选全文与差异，运行 `check` 后再手动合入、测试。

### 查看结果与留存

`finish --outcome accepted` 要求正常候选的所有变更文件均与合入结果一致。部分采纳用 `partial`，至少有一个变更文件完整匹配。放弃用 `rejected`。**恢复结果只可标为 `partial` 或 `rejected`**，不能续改或记作完整采纳。仅采用片段时另行说明。

`summary` 分列 CLI 启动、可审核候选、失败、离线恢复与采纳结果。恢复后保留原失败记录。`failures` 按调用失败原因统计，`reasons` 记录本地分工和回退原因。

- `elapsed_ms` 为累计监测耗时。`first_ms` 是各次首次观测到 **CLI 标准输出** 的等待时间之和，包括启动事件，不代表模型首字延迟。仅在 `first_samples` 大于零时可用它作分母计算平均值。`soft_extensions` 记录越过软阈值后仍有输出增长的次数。
- `stdout_bytes` 为标准输出字节数。`output_tokens` 仅累计模型通过 CLI 报告的输出用量，未报告的调用不计。自检、固定断言、容器套件及 Codex 报告的测试数口径不同，不可相加。不要用这些统计推算账单或节省比例。

`CODEX_HOME/project-bridge/activity/` 保存活动摘要、原因、计数和批次预留记录，只覆盖经调度器记录的动作。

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

升级识别早期 Windows 版、`64d099f`、`fed41f7` 、3.0 和 3.1 受管文件指纹，支持已知旧版智能模式及节省额度指引。手写冲突、混合版本、未知文件指纹或受管路径包含链接时会停止。重复安装同版不会重复追加指引。

升级默认保留已有配置。配置版本仍为整数 `3`，旧配置不必迁移。升级或重装时若配置丢失，按 `strict` 恢复。要为未单独配置的项目开启信任，可执行 `python -I install.py --upgrade --authorization trusted`。撤销全局信任用 `python -I install.py --upgrade --authorization strict`。macOS 使用 `python3`。两者均保留现有项目项，切换后请在目标项目用 `status` 核对。

升级有改动时，安装器输出 `CODEX_HOME/workflow-backups/` 下的备份路径。回退前核对安装后是否有本地修改，尤其是新增的配置和授权。按 `added.json` 仅移除本次新增且未再修改的文件。`skills/` 下的条目对应 `~/.agents/skills/`，`AGENTS.md` 和 `project-bridge/config.json` 相对 `CODEX_HOME`。按同一映射恢复备份中存在的原文件。保留后续手写内容，冲突时先手动比对。

## 离线测试

在本仓库根目录执行 `python3 -X utf8 -B -m unittest discover -s tests -v`，Windows 将 `python3` 换成 `python`。测试使用临时文件和模拟响应。Windows 用例覆盖 PowerShell 入口，macOS 用例使用模拟 CLI 检查会话参数、标准输入、超时终止及路径保护。测试不验证真实登录、计费或服务响应。

[GitHub Actions](.github/workflows/offline.yml) 仅支持手动触发。在 Actions 中选择 **Offline verification → Run workflow** 可运行两个系统的测试，每个平台限时 5 分钟。

## 许可与安全

本项目采用 [MIT 许可证](LICENSE)。报告安全问题前请阅读[安全政策](SECURITY.md)。
