# Codex Project Bridge 3.0

[简体中文](README.md) · English

Pick up an existing project in a new Codex session. Open the project and ask Codex to “continue working on this project.” Codex checks the relevant rules, recent progress and Git working tree before continuing. For a status report, say “Read only. Tell me where we left off.”

The repository provides two Codex skills. [`$project-bootstrap`](project-bootstrap/SKILL.md) gathers project context in read-only mode. Optionally, [`$codebuddy-delegate`](codebuddy-delegate/SKILL.md) sends approved coding tasks to the CodeBuddy CLI. Codex reviews the diff, integrates changes and verifies the result. **The skills and default instructions are primarily in Chinese.**

> This independent, third-party project has no official affiliation with or endorsement from the providers of Codex, CodeBuddy, Claude Code or Cursor. Product names and trademarks belong to their respective owners.

## How it works

```mermaid
flowchart TD
    A["Existing project and current goal"] --> B["Scan local rules, roles, skills and handoff notes"]
    B --> C["Codex reads sources and checks Git and progress"]
    C -->|Status only| D["Report progress and open questions"]
    C -->|Continue work| E["Check status and record a plan for each task"]
    E --> F{"Eligible with sharing and quota approved?"}
    F -->|No| G["Codex handles the task and records why"]
    F -->|Yes| H["Prepare offline and review the full request"]
    H --> I["Run CodeBuddy CLI in candidate or worktree mode"]
    I -->|Failure or unknown result| K["Stop this task and record fallback"]
    K --> G
    I -->|Candidate| L["Codex reviews the diff and runs check"]
    L -->|Approved revision| M["Revise and review a fresh preview"]
    M --> I
    L -->|Review complete| N["Integrate selected changes, verify and record finish"]
    G --> J["Summarize the batch and flag partial or unfinished work"]
    N --> J
```

| Source | Project material checked |
| --- | --- |
| Codex | `AGENTS.md`, `AGENTS.override.md`, `.agents/skills`, `.codex/agents` |
| CodeBuddy | `CODEBUDDY.md` and rules, roles and skills under `.codebuddy` |
| Claude Code | `CLAUDE.md` and rules, roles, skills and commands under `.claude` |
| Cursor | `.cursorrules`, Markdown and MDC files in `.cursor/rules`, recognizable skills and roles |
| General | README, handoff notes, plans, technical decisions, acceptance records, technology stack and Git state |

No other editor needs to be running. Support for Claude Code and Cursor covers reading project files only. The bridge does not invoke their models, hooks or plugins. Codex uses files and Git state to verify progress. Past approvals do not carry over.

## Installation

Install Git, Python 3.13+ and Codex. The installer runs without CodeBuddy and makes no model calls. Instructions cover Windows and macOS. **The macOS workflow has not been verified on a physical Mac.**

```sh
git clone https://github.com/heefuture/codex-project-bridge.git
cd codex-project-bridge
```

**Windows (PowerShell)**

```powershell
python --version
python -I install.py
```

**macOS (Terminal)**

```sh
python3 --version
python3 -I install.py
```

The installer copies both skills to `~/.agents/skills/` and adds the [default instructions](default-instructions.md) to `CODEX_HOME/AGENTS.md`. `CODEX_HOME` defaults to `~/.codex`. The installer copies the [configuration template](codebuddy-delegate/references/config.default.json) to `CODEX_HOME/project-bridge/config.json` only when that file is missing. If a higher-priority `AGENTS.override.md` exists, check which instructions apply. Start a new Codex session. You can also invoke `$project-bootstrap` explicitly.

Delegation also requires Node.js and a signed-in CodeBuddy CLI. Check the installation with `codebuddy --version`. Windows uses `%USERPROFILE%\AppData\Roaming\npm\codebuddy.cmd`. On macOS, the launcher looks for `codebuddy` in the Codex environment's `PATH` and standard locations including `/opt/homebrew/bin` and `/usr/local/bin`. The macOS launcher does not require PowerShell.

## Usage and data sharing

| Ask Codex | Division of work |
| --- | --- |
| Continue working on this feature | New installations default to `economy`. Delegate eligible implementation, fixes, refactoring, tests and docs. Group related small edits. |
| Use smart mode for this task | `smart` favors grouped implementation. Codex usually handles isolated edits and docs. |
| Use Codex only | `solo` keeps read-only discovery and skips CodeBuddy. Project settings cannot override global `solo`. |

### Check settings and permissions

Run the appropriate read-only command at the project root to see effective settings and the `projectKey`. Neither command calls a model.

```powershell
python -I -B -X utf8 "$HOME/.agents/skills/codebuddy-delegate/scripts/delegate.py" status --project "$PWD"
```

```sh
python3 -I -B -X utf8 "$HOME/.agents/skills/codebuddy-delegate/scripts/delegate.py" status --project "$(pwd -P)"
```

Defaults allow 900 seconds per call, two revisions per task and six reserved calls per batch, including revisions and failed attempts that reserved a slot. **Project grants default to off.** With user approval, use the `projectKey` under `projects` in the local configuration. The grants are `share` for sharing content, `quota` for quota use, `worktree` for autonomous tools and `tests` for self-checks. Use project-relative patterns for `read`, `write` and `deny`. Write access includes reading and denials take priority. After explicit approval for a single run, `--once` leaves no persistent grant. It still respects `solo`, denials, existing path restrictions and project rules. See [commands and configuration examples](codebuddy-delegate/references/dispatch.md).

### Choose an execution mode

Only the dispatcher's `run` action starts CodeBuddy CLI. Before each call, review the task, paths, full selected UTF-8 snapshots including uncommitted edits, and any feedback. Confirm permission to share and spend quota. A mode, sign-in or preview digest grants no authorization. Codex reviews and integrates changes in both modes. The dispatcher never writes back to the source project.

- **Default `candidate`** suits everyday coding. A live CLI run returned candidate files with tools disabled. The dispatcher uses a private temporary directory for requests and diffs without creating a Git worktree.
- **Optional `worktree`** supports autonomous editing. Only offline integration has passed so far. Text that imitates tool calls is rejected. This mode uses a temporary Git worktree outside the project containing only the selected snapshots, without the source repository's history. Bridge MCP exposes reads and searches within scope and writes to designated files. Both CLI and model must support MCP. With `--checks`, the final write must be followed by successful verification through `verify`. Python compilation, JSON parsing and literal assertions cover only those checks.
- **Optional Docker tests** require `worktree`, `--checks`, a task `suite` and one-time `--once` approval for the image and test scope. Use the full ID of a verified local Linux image. The runner disables image pulls and networking, mounts selected files read-only and runs a fixed Python or Node test command with a 60-second timeout. The container executes unmerged code. Live Docker execution remains unverified.

### Results and retention

Use one `batch` per request and one `id` per independent task. Record assignments with `plan`. On refusal, timeout or unknown outcome, stop the affected task without automatically resending. Record the reason with `fallback` and continue independent work. Run `check` before integration. Use `finish` with `accepted` only when integrated changes match the candidate, or `rejected` for discarded changes. Report partial adoption separately.

`summary` distinguishes CLI launches, reviewable candidates, full adoption and failures. Self-checks, literal assertions, container suites and Codex-reported tests measure different things. Avoid adding them together or estimating charges or savings from counts. `CODEX_HOME/project-bridge/activity/` holds activity summaries, reasons, counts and reserved batch slots. It covers only actions recorded through the dispatcher.

Private run directories may retain source, paths, responses and diffs. Keep them outside the project and clean up each task's files afterward. A separate directory provides no OS-level isolation. The CLI may add context from its own settings, memory and sessions. For sensitive projects, use Codex only and review Codex's own data settings separately.

## Inspect project context and optionally sync entries

Discovery is read-only by default. To inspect the index manually, run the appropriate command at the root of the project you want to resume. Replace the examples with one `--target` per file. Use physical paths without symbolic links.

**Windows (PowerShell)**

```powershell
python -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$PWD" --target src/app.ts --target tests/app.test.ts
```

**macOS (Terminal)**

```sh
python3 -I -B -X utf8 "$HOME/.agents/skills/project-bootstrap/scripts/discover.py" --project "$(pwd -P)" --target src/app.ts --target tests/app.test.ts
```

Check `warnings` first, read the applicable sources listed in `read`, then resolve uncertain rules in `review`. The scanner only detects Git markers. Codex separately verifies the branch, changes and recent commits. Progress without supporting evidence stays unverified. See [references and conflict resolution](project-bootstrap/references/resolution.md).

- **Cache**. Optionally pass `--cache` with the absolute path of a private directory outside the project. The first run creates a baseline. Future runs compare paths and content hashes to report additions, changes and deletions in the index. The cache omits document bodies. Treat paths as private.
- **Sync**. To register compatible skills and roles as native Codex entries, preview with `sync.py --project <absolute-path>` from the same scripts directory. Prefer an existing project-specific sync process. Review sources, naming conflicts and complex metadata before explicitly authorizing `--apply`. The script preserves handwritten entries, updates only managed entries that pass integrity checks and reports stale entries without deleting them. Generated roles default to read-only and skills point to their original directories.

## Upgrade and rollback

If your clone still uses the old URL, run `git remote set-url origin https://github.com/heefuture/codex-project-bridge.git` in that clone. Check the branch and working tree, then run `git pull --ff-only`. Use `python -I install.py --upgrade` on Windows or `python3 -I install.py --upgrade` on macOS.

The installer recognizes the early Windows release, `64d099f` and the managed files from `fed41f7`, including known smart and economy instruction variants. It stops on conflicting customizations, mixed versions, unknown fingerprints or linked managed paths. Reinstallation preserves user configuration and avoids duplicate instructions.

When an upgrade changes files, the installer prints the backup path under `CODEX_HOME/workflow-backups/`. Before rolling back, check for later edits, especially to permissions in newly created configuration. Remove only unchanged additions listed in `added.json`. Map `skills/` entries to `~/.agents/skills/` and resolve `AGENTS.md` and `project-bridge/config.json` relative to `CODEX_HOME`. Restore backed-up originals using the same mapping. Compare conflicts manually to preserve later edits.

## Offline tests

From this repository's root, run `python3 -X utf8 -B -m unittest discover -s tests -v`. On Windows, substitute `python` for `python3`. Tests use temporary files and simulated responses. Windows tests cover the PowerShell entry point. macOS tests use a mock CLI to check session arguments, standard input, timeout handling and path safeguards. They do not verify real sign-in, billing or service responses.

The [GitHub Actions workflow](.github/workflows/offline.yml) runs manually. Select **Actions → Offline verification → Run workflow** to test both platforms with a five-minute timeout per platform.

## License and security

Released under the [MIT License](LICENSE). Read the [security policy](SECURITY.md) before reporting a security issue.
