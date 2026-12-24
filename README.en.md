# Codex Project Bridge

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
    C -->|Continue work| E{"Is delegation suitable and are sharing and costs approved?"}
    E -->|No| F["Codex handles the task"]
    E -->|Yes| G["Preview the task and selected files offline"]
    G -->|Run after approval| H["CodeBuddy CLI contacts the external service"]
    H --> I["Codex reviews the diff, checks source files and integrates changes"]
    F --> J["Verify the integrated changes and report results"]
    I --> J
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

The installer copies both skills to `~/.agents/skills/` and adds the [default instructions](default-instructions.md) to the current user's `~/.codex/AGENTS.md`. Set `CODEX_HOME` to change the instructions directory. If a higher-priority `AGENTS.override.md` exists, check which instructions apply. Start a new Codex session. You can also invoke `$project-bootstrap` explicitly.

Delegation also requires Node.js and a signed-in CodeBuddy CLI. Check the installation with `codebuddy --version`. Windows uses `%USERPROFILE%\AppData\Roaming\npm\codebuddy.cmd`. On macOS, the launcher looks for `codebuddy` in the Codex environment's `PATH` and standard locations including `/opt/homebrew/bin` and `/usr/local/bin`. The macOS launcher does not require PowerShell.

## Usage and data sharing

| Ask Codex | Expected behavior |
| --- | --- |
| Continue working on this feature | The default mode favors delegation for larger, well-defined tasks when permitted. Codex handles small changes and analysis. |
| Conserve Codex quota | More eligible work can go to CodeBuddy. Review and verification still apply. Savings are not guaranteed. |
| Use Codex only | Gather project context and skip CodeBuddy calls. |

The local scanner makes no network requests. **Only the dispatcher's `Run` step invokes the CodeBuddy CLI.** It passes the task and selected UTF-8 file contents through standard input, potentially including uncommitted changes. Review the entire request and confirm permission for both data sharing and quota use before sending it. Signing in or choosing a mode does not grant permission.

The CLI may include additional context from its own settings, memory and session history. A separate working directory provides no OS-level isolation. For sensitive projects, use Codex only and check Codex's own data settings separately. The dispatcher produces candidate files and diffs without writing back to the project. Temporary files may contain source code, paths and responses. Keep them in a private directory outside the project and clean up each task's files afterward. Keep credentials, logs and run directories out of version control. See the [platform commands and task template](codebuddy-delegate/references/dispatch.md).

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

The installer checks managed files and recognizes the earlier Windows release and revision `64d099f`. It stops on unknown versions, conflicting customizations or linked paths and leaves the originals available for review. Reinstalling the same version does not duplicate the instructions.

When an upgrade makes changes, the installer prints the backup path under `CODEX_HOME/workflow-backups`. Before rolling back, confirm that the installed files have no subsequent local edits. Remove only files listed in the backup's `added.json`. Restore the backed-up `skills` contents to `~/.agents/skills/` and the backed-up `AGENTS.md` to `CODEX_HOME` (default `~/.codex`).

## Offline tests

From this repository's root, run `python3 -X utf8 -B -m unittest discover -s tests -v`. On Windows, substitute `python` for `python3`. Tests use temporary files and simulated responses. Windows tests cover the PowerShell entry point. macOS tests use a mock CLI to check session arguments, standard input, timeout handling and path safeguards. They do not verify real sign-in, billing or service responses.

The [GitHub Actions workflow](.github/workflows/offline.yml) runs manually. Select **Actions → Offline verification → Run workflow** to test both platforms with a five-minute timeout per platform.

## License and security

Released under the [MIT License](LICENSE). Read the [security policy](SECURITY.md) before reporting a security issue.
