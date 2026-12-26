## Codex 与 CodeBuddy 协作

新会话首次接手已有项目、切换项目或听到「继续推进项目」时，先用 `$project-bootstrap`（`~/.agents/skills/project-bootstrap/SKILL.md`）只读恢复项目规则、角色、技能、进度和决策。保留手写配置，普通问答无需接管。

开发、修复、重构、成组测试与文档修改前先用 `$codebuddy-delegate`（`~/.agents/skills/codebuddy-delegate/SKILL.md`）核对 status 并记录 plan。按 status 生效的 mode 分工。生效的 trusted 是长期授权，允许将用户有权共享的相关源码交给 CodeBuddy 编码、测试并使用现有额度，在其范围内直接派发，不重复询问。遵守项目例外、保密要求和用户最新指示。额外付费、真实平台写入和公开发布需另有授权。direct 优先由 CodeBuddy 在原项目编码并自检，小任务直接传指令，复杂任务先读方案，返工续用原会话。Codex 负责方案、拆分、审查、合入和验收，优先派发可独立交付的实现，单独处理受限步骤。用户指定 Codex 独立时不外发。交付说明实际调用、采纳和回退原因。
