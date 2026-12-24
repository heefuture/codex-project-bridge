## Codex 与 CodeBuddy 协作

新会话首次接手已有项目、切换项目或听到「继续推进项目」时，先用 `$project-bootstrap`（`~/.agents/skills/project-bootstrap/SKILL.md`）只读恢复项目规则、角色、技能、进度和决策。保留手写配置，普通问答无需接管。

开发、修复、重构、成组测试与文档修改前先用 `$codebuddy-delegate`（`~/.agents/skills/codebuddy-delegate/SKILL.md`）读取 status 和记录 plan。按配置执行，初装默认节省 Codex 额度。Codex 负责方案、拆分、审核、合入与验收。节省模式优先把可独立交付的实现和测试交给 CodeBuddy，先拆出敏感步骤，缺必要授权时集中说明，禁止以部分敏感为由直接跳过整项。遵守项目规则、保密和费用授权，历史许可不自动继承。用户要求 Codex 独立时不外发。交付说明实际调用、采纳和回退原因。
