# Codex Project Bridge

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
    C -->|继续开发| E{"任务适合委派且已获外发与费用授权？"}
    E -->|否| F["Codex 直接处理"]
    E -->|是| G["离线预览任务与选定文件"]
    G -->|核准后执行 Run| H["CodeBuddy CLI 调用外部服务"]
    H --> I["Codex 审查候选差异，检查原文件后合入"]
    F --> J["验证实际变更并报告结果"]
    I --> J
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

安装脚本将两个技能放入 `~/.agents/skills/`，将[智能模式指引](default-instructions.md)加入当前用户的 `~/.codex/AGENTS.md`。设置 `CODEX_HOME` 可更改指引所在目录。若存在优先级更高的 `AGENTS.override.md`，请核对指引是否生效。新开 Codex 对话即可使用，也能显式调用 `$project-bootstrap`。

仅在委派编码时需要 Node.js 和已登录的 CodeBuddy CLI。用 `codebuddy --version` 核对安装。Windows 入口使用 `%USERPROFILE%\AppData\Roaming\npm\codebuddy.cmd`。macOS 入口在 Codex 环境的 `PATH`、`/opt/homebrew/bin`、`/usr/local/bin` 等目录查找 `codebuddy`，无需 PowerShell。

## 使用与数据传输

| 对 Codex 说 | 行为 |
| --- | --- |
| 继续推进这个功能 | 默认使用智能模式。适合委派且边界清晰的较大实现优先交给 CodeBuddy，小改和分析由 Codex 处理 |
| 这次节省 Codex 额度 | 更多符合条件的实现可交给 CodeBuddy，仍需审核与验证，实际节省量不保证 |
| 这次 Codex 独立 | 保留接管步骤，跳过 CodeBuddy 调用 |

本地扫描脚本不联网。**只有调度器的 `Run` 步骤会调用 CodeBuddy CLI**，通过标准输入传入任务和选定的 UTF-8 文件内容，可能包括未提交的改动。外发前须审阅请求全文，确认项目允许外发且额度使用已获授权。登录状态和模式选择都不能代替授权。

CLI 可能根据自身用户设置、记忆和会话附加上下文。独立工作目录不提供系统级隔离。敏感项目应选「Codex 独立」，并单独核对 Codex 本身的数据处理设置。调度器只生成候选文件和差异，不写回项目。临时目录可能包含源码、路径和回包，应放在项目外的私有位置，按任务清理。请勿提交凭据、日志或运行目录。详见[两端命令与任务模板](codebuddy-delegate/references/dispatch.md)。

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

安装器会比对受管文件，可识别此前的 Windows 版和 `64d099f` 版。遇到未知版本、手写冲突或链接时停止，保留原文件供核对。相同版本重复安装不会重复追加指引。

升级有改动时，安装器会输出 `CODEX_HOME` 下的 `workflow-backups` 备份路径。回退前确认安装后没有本地修改，按备份中的 `added.json` 移除本次新增文件，将备份的 `skills` 内容恢复至 `~/.agents/skills/`，将备份的 `AGENTS.md` 恢复至 `CODEX_HOME`（默认 `~/.codex`）。

## 离线测试

在本仓库根目录执行 `python3 -X utf8 -B -m unittest discover -s tests -v`，Windows 将 `python3` 换成 `python`。测试使用临时文件和模拟响应。Windows 用例覆盖 PowerShell 入口，macOS 用例使用模拟 CLI 检查会话参数、标准输入、超时终止及路径保护。测试不验证真实登录、计费或服务响应。

[GitHub Actions](.github/workflows/offline.yml) 仅支持手动触发。在 Actions 中选择 **Offline verification → Run workflow** 可运行两个系统的测试，每个平台限时 5 分钟。

## 许可与安全

本项目采用 [MIT 许可证](LICENSE)。报告安全问题前请阅读[安全政策](SECURITY.md)。
