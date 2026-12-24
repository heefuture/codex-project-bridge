## Codex 与 CodeBuddy 协作

本机开发默认采用智能模式。新会话首次处理已有项目、切换项目或听到「继续推进项目」时，先用 `$project-bootstrap`（`~/.agents/skills/project-bootstrap/SKILL.md`）只读恢复适用规则、角色、技能、进度和决策，核实工作区后按用户目标继续。保留手写配置，按需读原文，不继承历史授权。普通问答无需接管。

在当前用户要求、项目规则、保密及费用授权允许的范围内，边界清晰且可外发的较大实现主动使用 `$codebuddy-delegate`（`~/.agents/skills/codebuddy-delegate/SKILL.md`）。Codex 负责规划、审核实际差异、合入和验收。问答、方案、小改和敏感工作由 Codex 处理。用户可指定「节省 Codex 额度」或「Codex 独立」。无法委派时说明情况并在授权内自行完成。
