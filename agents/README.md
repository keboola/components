# Agents: roles and playbooks

Tool-neutral definitions of how agents work in this repository. Any coding agent that reads `AGENTS.md` can use
them (Claude Code, Codex, Cursor, Gemini CLI, ...). Tool-specific files are thin adapters generated from these by
`scripts/sync-agent-adapters.sh`; edit only the files here and re-run it.
Adapters resolve roles and playbooks from `public/agents/` when it exists at the repo root (kit used as a submodule), otherwise from `agents/`.
A repository with the kit in `public/` does not generate its own copies: `public/scripts/link-agent-adapters.sh` links
each kit adapter into it, one symlink per item, so its own roles and playbooks can sit next to the links; `--check`
fails when `public/` is behind the kit's `main` or a link is missing.

| Path | What |
|---|---|
| `roles/<name>.md` | A sub-agent: what it does, what it may touch, its report format. Front matter: `name`, `description`, `tier`, `access`. |
| `playbooks/<name>.md` | A procedure a lead session follows (`triage`, `ship-task`, `upkeep`, `vcr-tests`, `review-loop`, `review-component`, `new-component`, `why-this-code`, `move-ci-secrets`, `store-in-1password`, `set-ci-secret`, `rotate-credential`; their shared building blocks, which are not skills, in `playbooks/credentials/`). Front matter: `name`, `description`, `argument-hint`. |
| `tiers.conf` | Which model each tier means per tool. |

## Vocabulary used in roles and playbooks

- **Tier:** `strong` (planning, architecture, escalation), `standard` (implementation, review), `cheap` (scouting).
  `tiers.conf` maps tiers to models; always set the tier explicitly when starting a sub-agent.
- **Access:** `read-only` (no edits, no commits), `write` (edits and local commits in its worktree only).
- **Start a sub-agent `<role>` at tier `<tier>`:** give it the role file as its instructions plus the brief from the
  playbook. Start several at once when the playbook says so and your tool allows it.
- **Resume a sub-agent:** send it a follow-up message. If your tool cannot resume, start a fresh one with the
  previous brief, its last report and the new message.

## Private instructions (Component Factory members)

The team keeps agent instructions that must not be public in `keboola/components-private`: its `CLAUDE.md` and
everything that imports (its `AGENTS.md`, the team guide on testing, secrets, telemetry, contacts, L1 support, ...),
its own skills and sub-agents, and the docs they link. A session here gets the same as a session there, for anyone
with access to that repository. The session-start hook `.claude/hooks/private-instructions.py` (registered in
`.claude/settings.json`):

- fetches that repository, except `components/` and `public/`, with your own GitHub access into
  `~/.cache/keboola-components/private`, refreshed in the background every 12 hours;
- puts its `CLAUDE.md`, with the imports expanded (imports into `public/` skipped: the kit is this repo), into the
  session;
- links its own skills and sub-agents here as `private-<name>` (git-ignored).

Anything the private repo adds to its `CLAUDE.md` imports, or as its own skill or sub-agent, reaches sessions here
with no change in this repo. Claude Code passes at most 10,000 characters from a hook, so the private repo's gate
checks that budget. Without access the fetch fails quietly, is retried once a day, and nothing changes. Cloud
sessions skip it, because they reach only the repositories attached to them: start that work on the private repo.
`python3 .claude/hooks/private-instructions.py --refresh` updates the cache now.

## How each tool runs them

| | Claude Code | Codex | Any other agent / CI |
|---|---|---|---|
| Role | `.claude/agents/<role>.md` (generated); start with the Agent tool, `subagent_type=<role>` | `.codex/agents/<role>.toml` (generated); ask "have `<role>` do ..." | a fresh session with `agents/roles/<role>.md` as the system or first prompt, e.g. `claude -p` / `codex exec` in the worktree |
| Playbook | `/ship-task CFTL-123` (`.claude/skills/`, generated) | `$ship-task CFTL-123` (`.agents/skills/`, generated) | "Follow agents/playbooks/ship-task.md for CFTL-123" |
| Parallel | several Agent calls in one message | several sub-agents in one instruction | one process per worktree |

No sub-agent support at all: the lead plays each role itself in sequence (implement as `worker`, then review in a
fresh session as `reviewer`); never review your own slice in the same session.
