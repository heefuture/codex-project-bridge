# Codex Project Bridge

在 Windows 和 macOS 上用 Codex 接续已有项目。在项目对话中说「继续推进项目」，Codex 先核对规则、当前进度和工作区，再决定如何实现。仅需了解情况时说「只读接管，告诉我上次做到了哪里」。

| 来源 | 接管时查找的项目资料 |
| --- | --- |
| Codex | AGENTS.md、AGENTS.override.md、.agents/skills、.codex/agents |
| CodeBuddy | CODEBUDDY.md、.codebuddy 下的规则、角色和技能 |
| Claude Code | CLAUDE.md、.claude 下的规则、角色、技能和命令 |
| Cursor | .cursorrules、.cursor/rules 中的 Markdown 与 MDC 文件、可识别的技能和角色 |
| 通用项目 | README、交接与开发计划、技术决策、验收记录、技术栈和 Git 现状 |

项目资料由 Codex 在接到任务后按需读取，无需启动其他编辑器。当前的可选编码执行端是 CodeBuddy CLI。Claude Code 与 Cursor 的兼容范围是读取项目资料，不会调用它们的模型、钩子或插件。

## 安装

准备 Git、Python 3.13+ 和 Codex。只有委派编码时还需安装 Node.js 和已登录的 CodeBuddy CLI。用 `codebuddy --version` 核对安装。Windows 使用用户 npm 默认位置的 codebuddy.cmd。macOS 在 Codex 环境的 PATH、/opt/homebrew/bin 和 /usr/local/bin 中查找 codebuddy，无需 PowerShell。

在可访问此私有仓库的账号下执行以下命令。

```sh
git clone https://github.com/heefuture/codex-project-bridge.git
cd codex-project-bridge
```

**macOS（终端）**

```sh
python3 --version
python3 -I install.py
```

**Windows（PowerShell）**

```powershell
python --version
python -I install.py
```

安装脚本将两个技能放入 `~/.agents/skills/`，将[智能模式指引](default-instructions.md)加入 `~/.codex/AGENTS.md`，可自定义 CODEX_HOME。新开 Codex 对话即可使用，也能通过 `$project-bootstrap` 显式调用。用户配置若有更高优先级的 AGENTS.override.md，请自行核对是否采用这些指引。

### 从旧版升级

在原工作流仓库内用 `git remote set-url origin https://github.com/heefuture/codex-project-bridge.git` 更新旧地址。核对分支和工作区后用 `git pull --ff-only` 更新。Windows 执行 `python -I install.py --upgrade`，macOS 执行 `python3 -I install.py --upgrade`。

升级前比对受管文件，识别此前的 Windows 版和 64d099f 版。遇到未知版本、手写冲突或链接时停止，保留原文件供人工核对。升级备份在 CODEX_HOME 下的 `workflow-backups`，路径由安装器输出。回退时先确认安装后没有本地修改，按 added.json 移除本次新增文件，将备份的 skills 内容恢复至 `~/.agents/skills/`，将备份的 AGENTS.md 恢复至 CODEX_HOME。相同版本重复安装不会重复追加。

## 接管和同步

默认只读。扫描器按项目相对路径列出材料，Codex 阅读适用原文并核实 Git 和任务进度。跨目录改动要逐个指定目标，复杂规则和无法确定的范围列入 review。缺少文档或证据时保留未验证项。详见[接管流程](project-bootstrap/SKILL.md)与[引用和冲突处理](project-bootstrap/references/resolution.md)。

在待接管项目根手工核对索引时，可使用下面的命令。macOS 请用物理目录，避开符号链接。

```powershell
python -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$PWD" --target src/app.ts --target tests/app.test.ts
```

```sh
python3 -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$(pwd -P)" --target src/app.ts --target tests/app.test.ts
```

可选的 `--cache` 需要项目外的私有绝对目录。每次重新检查范围，用文件路径和内容摘要报告索引内的新增、修改、删除。首次运行建立基线。缓存不保存文档正文，路径也应视为私有信息。

仅在希望把兼容的技能和角色注册为项目原生入口时使用同目录的 `sync.py --project <绝对路径>`。先查看预览并审读来源，明确授权后再加 `--apply`。脚本保留已有手写入口，仅更新内容校验一致的受管入口，过期入口只报告。原项目已有同步器时优先按其约定操作。复杂元数据或同名来源应查原文。生成的角色默认只读，技能仍引用原目录。

## 使用

| 示例 | 行为 |
| --- | --- |
| 继续推进这个功能 | 先接管，智能选择，较大且边界清晰的编码优先委派，小改和分析由 Codex 处理 |
| 这次节省 Codex 额度 | 更多可委派的实现交由 CodeBuddy，仍需审查与验证 |
| 这次 Codex 独立 | 跳过外部委派 |

[编码委派](codebuddy-delegate/SKILL.md) · [两端命令与任务模板](codebuddy-delegate/references/dispatch.md)

仅在允许外发且已获额度授权时使用真实调用。调度器将任务与选定的 UTF-8 文件发送给 CodeBuddy，CLI 仍可能载入自身用户指引和记忆。运行目录不是操作系统沙箱。敏感项目使用 Codex 独立模式。临时文件可能含源码及回包，应置于项目外的私有目录，按任务清理。请勿将配置凭据、日志或运行目录提交到仓库。

## 离线测试

在仓库根目录执行 `python3 -X utf8 -B -m unittest discover -s tests -v`，Windows 将 python3 换成 python。测试只操作临时文件，使用模拟响应。Windows 覆盖 PowerShell 入口，macOS 使用临时模拟 CLI 检查会话参数、标准输入、超时终止及路径保护。测试不验证真实登录、计费或服务响应。

[GitHub Actions](.github/workflows/offline.yml) 仅允许手动运行。在 Actions 中选择 Offline verification → Run workflow 可同时验证两个系统，每个平台最长 5 分钟，可能消耗私有仓库的 Actions 分钟数。
