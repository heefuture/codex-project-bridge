# Codex Project Bridge 3.2

[简体中文](README.md) · English

Pick up an existing project in a new Codex session. Open the project and ask Codex to “continue working on this project.” Codex checks the relevant rules, recent progress and Git working tree before continuing. For a status report, say “Read only. Tell me where we left off.”

The repository provides two Codex skills. [`$project-bootstrap`](project-bootstrap/SKILL.md) gathers project context in read-only mode. Optionally, [`$codebuddy-delegate`](codebuddy-delegate/SKILL.md) sends approved coding tasks to the CodeBuddy CLI. Codex reviews the diff, integrates changes and verifies the result. **The skills and default instructions are primarily in Chinese.**

> [!IMPORTANT]
> **Fresh installs trust all projects without individual settings.** Within the scope you may share, Codex can send the task, relative paths, full selected files including uncommitted edits, and feedback to CodeBuddy. It can use existing quota for coding and self-checks without asking again each time. Installation makes no model calls. Check your account's billing settings before delegating. Trust covers existing quota only and grants no permission for additional charges or other external actions.
>
> To grant access per project, install with `python -I install.py --authorization strict` or switch an existing installation with `python -I install.py --upgrade --authorization strict`. Use `python3` on macOS. Project grants remain in effect. Set global mode to `solo` to disable delegation entirely.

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
    H --> I["Stream CLI output in direct, candidate or worktree mode"]
    I -->|Failure or unknown result| K["Stop sending requests without automatic retries"]
    K -->|Eligible candidate| O["Recover complete files offline, review and run check"]
    O --> P["Verify locally and record only partial or rejected"]
    P --> J
    K -->|Local takeover| Q["Record fallback"]
    Q --> G
    I -->|Changes| L["Codex reviews the diff and runs check"]
    L -->|Approved revision| M["Revise and review a fresh preview"]
    M --> I
    L -->|Review complete| N["Integrate if needed, verify and record finish"]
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

No other editor needs to be running. Support for Claude Code and Cursor covers reading project files only. The bridge does not invoke their models, hooks or plugins. Codex uses files and Git state to verify progress. Current local settings and project rules apply. One-time approvals from past sessions expire.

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

The installer copies both skills to `~/.agents/skills/` and adds the [default instructions](default-instructions.md) to `CODEX_HOME/AGENTS.md`. `CODEX_HOME` defaults to `~/.codex`. Fresh installs create `CODEX_HOME/project-bridge/config.json` from the [configuration template](codebuddy-delegate/references/config.default.json). Both installs and upgrades accept `--authorization trusted` or `--authorization strict` to change the global policy only. If a higher-priority `AGENTS.override.md` exists, check which instructions apply. Start a new Codex session. You can also invoke `$project-bootstrap` explicitly.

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

Check `settings.authorization` for the project's effective policy. The `mode` setting controls who does the work. The `authorization` setting controls permissions. Defaults allow two revisions per task and six reserved calls per batch, including revisions and failed attempts that reserved a slot. A call limit cannot cap charges.

| Project setting | Effective permissions |
| --- | --- |
| No matching `projectKey` under `projects` | Use the global policy. Fresh installs set `trusted`. A missing config or a legacy config without the field defaults to `strict`. |
| Matching entry, even an empty object | Use the entry's own `authorization`, defaulting to `strict`. Global trust never expands existing project grants. |
| `trusted` | Enable `share` (content sharing), `quota` (quota use), `worktree` (autonomous tools) and `tests` (self-checks) by default. Explicit `false` takes priority. If neither allowlist is set, both default to `["**"]`. |
| `strict` | Enable only explicit project grants. With approval for a specific run, `--once` can supply temporary permissions without saving them. |

Use project-relative patterns for `read`, `write` and `deny`. If you specify either allowlist, the other defaults to empty. Write access includes reading. The `--once` flag cannot bypass `solo`, `deny`, explicit allowlists (including empty lists), disabled trusted grants or project requirements. See [commands and configuration examples](codebuddy-delegate/references/dispatch.md).

### Choose an execution mode

**Direct coding**. Ask Codex to use direct mode for one task or run `python -I install.py --upgrade --mode direct` from the Bridge checkout on Windows. Use `python3 -I install.py --upgrade --mode direct` on macOS. Switch back with `--mode economy`. Authorization is preserved.

Codex sends small tasks through stdin. For complex work CodeBuddy reads the listed design documents before editing the original files and running selected checks. Codex reviews the actual changes and new files, then resumes the same session for corrections. Do not reapply changes.

Use a trusted Git root with a commit, tools enabled, unrestricted paths and clean targets. Otherwise use candidates where permitted. The CLI may load project context. Local tests execute code on your machine. Inspect files after interruption or rejection. Changes are never automatically reverted.

Only the dispatcher's `run` action starts CodeBuddy CLI. Codex checks the offline preview and permissions for sharing and quota use before each call. Routine work within existing grants needs no repeated approval. Current user restrictions, confidentiality rules and special approval requirements still apply. Codex reviews all changes. Only direct mode writes to the original project.

- **Default `candidate`** suits everyday coding. A live CLI run returned candidate files with tools disabled. The dispatcher uses a private temporary directory for requests and diffs without creating a Git worktree.
- **Optional `worktree`** supports autonomous editing. Only offline integration has passed so far. Text that imitates tool calls is rejected. This mode uses a temporary Git worktree outside the project containing only the selected snapshots, without the source repository's history. Bridge MCP exposes reads and searches within scope and writes to designated files. Both CLI and model must support MCP. With `--checks`, the final write must be followed by successful verification through `verify`. Python compilation, JSON parsing and literal assertions cover only those checks.
- **Optional Docker tests** require `worktree`, `--checks`, a task `suite` and one-time `--once` approval for the image and test scope. Use the full ID of a verified local Linux image. The runner disables image pulls and networking, mounts selected files read-only and runs a fixed Python or Node test command with a 60-second timeout. The container executes unmerged code. Live Docker execution remains unverified.

### Runtime limits and offline recovery

The CLI must support `--output-format stream-json --include-partial-messages --verbose`. The 600-second threshold is soft. The dispatcher can keep waiting while stdout grows. After 180 seconds without stdout growth it stops, even if stderr is active. The hard timeout per call is `timeoutSeconds`, configurable from 10 to 1800 seconds with a default of 900. The `--timeout` flag cannot raise that limit. The dispatcher samples stdout and stderr separately and stops if either file exceeds 32 MiB. Files may briefly grow larger between samples.

Use one `batch` per request and one `id` per independent task. Record assignments with `plan`. On refusal, timeout or unknown outcome, stop the affected task without automatically resending. Record the reason for a local takeover with `fallback` and continue independent work.

For eligible current-version `candidate` failures due to a timeout, malformed reply or screening, replace `status --project …` in the `delegate.py` command above with `recover --rundir "<runDir>"`. Use the original run directory returned by `prepare`. Recovery checks source snapshots and the saved output digest offline, then attempts to extract complete, validated file changes. It makes no model call, fills in no missing text and leaves the source project untouched. If nothing is recoverable, finish locally. Review every candidate file and the diff, then run `check` before manual integration and testing.

### Results and retention

`finish --outcome accepted` requires an exact match for every changed file from a normal candidate. Use `partial` for partial adoption with at least one exact file match, or `rejected` for discarded changes. **Recovered candidates allow only `partial` or `rejected`** and cannot be revised. Report snippet-only adoption separately.

`summary` separates CLI launches, reviewable candidates, failures, offline recoveries and adoption outcomes. Recovery preserves the original failure. `failures` groups failed calls by cause. `reasons` covers local assignments and fallback decisions.

- `elapsed_ms` totals monitored runtime. `first_ms` sums the wait for **first observed CLI stdout** across calls with output. Startup events count, so this cannot measure time to the first model token. Divide by `first_samples` only when positive to compute the average. `soft_extensions` counts calls with output growth past the soft threshold.
- `stdout_bytes` counts stdout bytes. `output_tokens` sums model output usage only where the CLI reports it. Self-checks, literal assertions, container suites and Codex-reported tests measure different things. Avoid adding them together or estimating charges or savings from these statistics.

`CODEX_HOME/project-bridge/activity/` holds activity summaries, reasons, counts and reserved batch slots. It covers only actions recorded through the dispatcher.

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

The installer recognizes the early Windows release, `64d099f`, `fed41f7`, 3.0 and 3.1 managed files, including known smart and economy instruction variants. It stops on conflicting customizations, mixed versions, unknown fingerprints or linked managed paths. Reinstallation avoids duplicate instructions.

Upgrades preserve existing settings by default. The schema version remains the integer `3`. Legacy configurations need no migration. Upgrades and reinstalls restore missing settings as `strict`. To trust projects without individual settings, use `python -I install.py --upgrade --authorization trusted`. Revoke global trust with `python -I install.py --upgrade --authorization strict`. Use `python3` on macOS. Both commands preserve project entries. Check `status` in your target project afterward.

When an upgrade changes files, the installer prints the backup path under `CODEX_HOME/workflow-backups/`. Before rolling back, check for later edits, especially to permissions in newly created configuration. Remove only unchanged additions listed in `added.json`. Map `skills/` entries to `~/.agents/skills/` and resolve `AGENTS.md` and `project-bridge/config.json` relative to `CODEX_HOME`. Restore backed-up originals using the same mapping. Compare conflicts manually to preserve later edits.

## Offline tests

From this repository's root, run `python3 -X utf8 -B -m unittest discover -s tests -v`. On Windows, substitute `python` for `python3`. Tests use temporary files and simulated responses. Windows tests cover the PowerShell entry point. macOS tests use a mock CLI to check session arguments, standard input, timeout handling and path safeguards. They do not verify real sign-in, billing or service responses.

The [GitHub Actions workflow](.github/workflows/offline.yml) runs manually. Select **Actions → Offline verification → Run workflow** to test both platforms with a five-minute timeout per platform.

## License and security

Released under the [MIT License](LICENSE). Read the [security policy](SECURITY.md) before reporting a security issue.
