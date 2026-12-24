# Codex × CodeBuddy CLI

在 Windows 和 macOS 上使用同一套个人开发工作流。Codex 负责规划、审查实际差异、合入和验收。CodeBuddy CLI 根据文件白名单返回候选代码。默认智能模式适用于当前用户打开的各个项目，项目规则和用户的明确指令优先。

## 安装

需要 Git、Python 3.13+、Codex 和已登录的 CodeBuddy CLI。先在目标设备上验证 `codebuddy --version`，确认使用的服务和额度。Windows 使用当前用户 npm 默认安装位置的 codebuddy.cmd。macOS 在 Codex 环境的 PATH、/opt/homebrew/bin 和 /usr/local/bin 中查找 codebuddy，无需 PowerShell。两端都要能运行 CLI 需要的 Node.js。

在可访问此私有仓库的账号下执行以下命令。

```sh
git clone https://github.com/heefuture/codex-codebuddy-workflow.git
cd codex-codebuddy-workflow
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

安装脚本复制技能到 `~/.agents/skills/codebuddy-delegate`，将 [智能模式指引](default-instructions.md) 追加到 `~/.codex/AGENTS.md`，支持自定义 CODEX_HOME。相同版本重复安装不会重复追加。若检测到不同版本，先备份并移出原技能目录，检查本地改动后再运行安装。自定义过的同名指引需手工合并。启动新的 Codex 对话后可显式输入 `$codebuddy-delegate` 检查发现情况。卸载时移走该技能文件夹并仅移除上述指引段落。

## 使用

| 示例 | 行为 |
| --- | --- |
| 继续推进这个功能 | 智能选择，较大且边界清晰的编码优先委派，小改和分析由 Codex 处理 |
| 这次节省 Codex 额度 | 更多可委派的实现交由 CodeBuddy，仍需审查与验证 |
| 这次 Codex 独立 | 跳过外部委派 |

[技能说明](codebuddy-delegate/SKILL.md) · [两端命令与任务模板](codebuddy-delegate/references/dispatch.md)

仅在允许外发且已获额度授权时使用真实调用。调度器将任务与选定的 UTF-8 文件发送给 CodeBuddy，CLI 仍可能载入自身用户指引和记忆。运行目录不是操作系统沙箱。敏感项目使用 Codex 独立模式。临时文件可能含源码及回包，应置于项目外的私有目录，按任务清理。请勿将配置凭据、日志或运行目录提交到仓库。

## 离线测试

在仓库根目录执行 `python3 -X utf8 -B -m unittest discover -s tests -v`，Windows 将 python3 换成 python。测试只操作临时文件，使用模拟响应。Windows 覆盖 PowerShell 入口，macOS 使用临时模拟 CLI 检查会话参数、标准输入、超时终止及路径保护。测试不验证真实登录、计费或服务响应。

[GitHub Actions](.github/workflows/offline.yml) 仅允许手动运行。在 Actions 中选择 Offline verification → Run workflow 可同时验证两个系统，每个平台最长 5 分钟，可能消耗私有仓库的 Actions 分钟数。
