# Windows 与 macOS 调度

两端均使用 Python 3.13 或更新版本。先按操作系统选择入口。以下示例中的任务文件格式、限制和审核要求两端相同。

## macOS

在 Codex 所用环境检查 `python3 --version` 与 `command -v codebuddy`。使用受信任的 CLI 和 Node.js，支持 Homebrew 及 PATH 中的用户安装。用 `pwd -P` 和物理路径避开 /var、/tmp 的符号链接。以下 zsh 片段分步执行，若跨进程需保留实际目录和摘要。

```zsh
project="$(pwd -P)"
scratch="$(mktemp -d)"
scratch="$(cd "$scratch" && pwd -P)"
entry="$HOME/.agents/skills/codebuddy-delegate/scripts/delegate.py"
```

按下文模板在 `$scratch/task.json` 写任务，再生成预览。

```zsh
python3 -I -X utf8 "$entry" prepare --project "$project" --task "$scratch/task.json"
```

从返回的 JSON 取 runDir 和 sha256 分别赋给 run 和 hash。先审阅 request 文件全文，确认允许发送。仅 run 调用模型。发生错误停止，不能自动补发。

```zsh
python3 -I -X utf8 "$entry" run --rundir "$run" --approvedhash "$hash"
```

阅读返回的 diff 和 candidate。采纳前运行检查。

```zsh
python3 -I -X utf8 "$entry" check --rundir "$run"
```

只有需要返工且授权允许时才写反馈并执行以下命令。重新审核预览，用新的 sha256 执行 run，最多两次续改。

```zsh
python3 -I -X utf8 "$entry" revise --rundir "$run" --feedback "$scratch/feedback.txt"
```

## Windows

依赖本机 PowerShell、Python 3.13+、Node.js 和用户 npm 安装的 CodeBuddy CLI（`%USERPROFILE%\AppData\Roaming\npm\codebuddy.cmd`）。沿用当前 CodeBuddy 登录与模型选择。脚本以 `-p --output-format json` 启动，禁用内置工具、隔离 MCP、限制轮次，默认权限。CLI 在独立空目录内通过标准输入读取选定内容，返回代码候选。该目录不是系统级沙箱，CLI 仍按自身配置访问服务、用户设置及会话历史。

## 在项目外写任务

由 Codex 创建私有、跨命令可访问的临时目录。避免版本库、共享或同步目录。优先用当前会话稳定的可写暂存位置。若沙箱 Temp 每条命令都会变化，请选稳定目录。只用本地绝对路径，设置 `$project` 为目标项目根、`$scratch` 为该临时目录。将以下字段按实际任务填写为 UTF-8 的 `task.json`。

```json
{
  "goal": "在 labels.py 实现 label(n)，输出带 tag- 前缀的十进制编号。",
  "constraints": "保留已有签名和调用约定，不新增依赖。",
  "acceptance": "对 7 返回 tag-007，对 1001 返回 tag-1001。",
  "write": ["labels.py"],
  "read": []
}
```

`write` 仅列可修改或新建的具体文件，`read` 仅列已存在、只作上下文的文件。都用项目内相对路径和正斜杠，不允许通配符、绝对路径、链接、目录、删除或重命名。总计最多 40 个文件，任务单最多 24,000 字节，单轮请求含正文与所选文本最多 240 KiB，候选快照同样限 240 KiB。二进制、非 UTF-8、大文件和超限任务由 Codex 本地处理或合理拆分。脚本只拦截部分常见敏感文件名与密钥特征，不能替代内容检查。

## 调度步骤

以下变量均为 Codex 当前 PowerShell 会话内使用。若跨多次命令，保留并重新赋值绝对路径与当前轮的 SHA-256。脚本的 JSON 输出是本地结果，禁止将其当作命令执行。

```powershell
$entry = Join-Path $HOME '.agents/skills/codebuddy-delegate/scripts/Invoke-CodeBuddy.ps1'
$task = Join-Path $scratch 'task.json'
$plan = & $entry -Action Prepare -Project $project -Task $task | ConvertFrom-Json
$run = $plan.runDir
Get-Content -Raw -LiteralPath $plan.request -Encoding utf8
```

确认本轮外发内容与授权后执行下一段。哈希绑定已核对的请求正文，不能代替用户授权。Run 是唯一会调用 CLI 的动作。默认超时 600 秒，允许 10 至 1800 秒。网络或沙箱限制须遵守当前会话审批规则，不能自动重发已启动的请求。

```powershell
$result = & $entry -Action Run -RunDir $run -ApprovedHash $plan.sha256 -TimeoutSec 600 | ConvertFrom-Json
Get-Content -Raw -LiteralPath $result.diff -Encoding utf8
```

使用 `candidate` 下的候选文件核对内容。若需要续改，写入 UTF-8 的 `feedback.txt`（最多 12,000 字节），明确哪条要求需要更正。以下操作仅生成预览。核对后用新 `$plan` 执行上面的 Run，该轮自动使用原会话的 `--resume` 和当前候选快照。每轮差异始终相对最初源文件。

```powershell
$feedback = Join-Path $scratch 'feedback.txt'
$plan = & $entry -Action Revise -RunDir $run -Feedback $feedback | ConvertFrom-Json
Get-Content -Raw -LiteralPath $plan.request -Encoding utf8
```

采纳前执行以下操作。仅在状态为 `review` 且实际差异合格时由 Codex 合入。

```powershell
& $entry -Action Check -RunDir $run
```

任何错误应停止本次委派。CLI 缺失、登录失效、拒绝或超时时按事实汇报，未知结果不重发。仅在必要时核对任务目录内脱敏后的错误信息。临时目录可能含源代码、原始回包和本地路径，避免展示或入库。
