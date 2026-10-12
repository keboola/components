# Workflow: issues, labels, branches, PRs and write-ups

How humans and agents coordinate in this repository.

## Issues and labels

| Label | Meaning | Set by |
|---|---|---|
| `triage` | New, not assessed; nobody implements it | whoever opens the issue (template sets it) |
| `backlog` | Approved spec, ready to take | the architect |
| `needs-decision` | Waits for a human decision | the architect; back to `triage` after the decision |
| `decision` | Recorded team decision | only on a human's confirmation |
| `blocked` | Waits for another issue or an outside event | anyone, with the reason in a comment |

"In progress" is the assignee plus an open PR, not a label.

- **Open an issue** for anything outside your current task (bug, follow-up, question, deferred idea) instead of
  leaving it in chat or a code comment; check for duplicates first; label `triage`.
- **Self-contained body:** Context (links), Goal, Proposed approach (a proposal), Done when (an observable result of
  running the product). The architect rewrites approved issues into the full spec (`agents/roles/architect.md`).
- **Relations** are GitHub relations (`--add-blocked-by`, sub-issues), not "depends on #n" in text.
- **Take only `backlog` issues** with no open blockers and no assignee: `gh issue edit <n> --add-assignee @me` and a
  short comment. Before starting, `scripts/triage-stale.sh <n>`; a stale issue goes back to `triage`.
- A spec that turns out wrong while implementing: comment the evidence, move it back to `triage`, take another issue.
- Research ends with one comment: method, numbers, recommendation, what remains unverified.

## Triage and staleness

The triage playbook (`agents/playbooks/triage.md`, scheduled in `.github/workflows/triage.yml`) moves stale backlog issues back to `triage`, then the
architect assesses every `triage` issue. Staleness is counted in changes since the triage fingerprint, not in time:

| Trigger | Threshold (`scripts/ship.config.sh`) |
|---|---|
| commits touching the issue's paths | `TRIAGE_PATH_COMMITS` = 3 |
| ADR it relies on superseded, or a new ADR mentions its paths | any |
| merges on the base branch (safety net, scales with team speed) | `TRIAGE_MERGES` = 50 |
| calendar days (safety net for quiet repos) | `TRIAGE_DAYS` = 30 |

Tune from `.dev/triage/log.tsv`: many unchanged re-triages: raise; workers hitting wrong premises: lower.

## Branches, worktrees and PRs

- **Worktree per task from fresh `origin/main`:** `scripts/ship-start.sh <n> <slug>` (collision check, worktree in
  `../<repo>-wt/<n>-<slug>`, setup, free port). Never work in the main checkout; never copy `.env`.
- Never change the shared git config or export `GIT_DIR`/`GIT_WORK_TREE`.
- **Check open PRs and branches**, not only main, before you design and before you open a PR; build on related work.
- Branch `<n>-<slug>`; the PR says `Closes #<n>` (only the last PR of an issue; earlier ones `Refs #<n>`).
- **One component per PR.** A PR changes one folder under `components/` (plus its docs); shared tooling goes in its
  own PR. A component change adds a line under `## Unreleased` in that folder's `CHANGELOG.md`.
- **Gate:** `scripts/ship-gate.sh <worktree> '<verify command>'` (rebase, `tools/component format` and `verify` for
  the changed folders, AGENTS.md check).
- **Review:** a reviewer agent locally, and the review bot on GitHub (a different model, required check). Answer each
  finding: fix, or rebut with evidence; then resolve the thread.
- **Open the PR, a human approves it.** The org ruleset requires one approving review on every PR, so no agent can
  merge its own work. After both reviews pass: `scripts/ship-pr.sh` (push, PR, stops: `SHIP_AUTOMERGE=0`). Do not turn on
  auto-merge: it did not enqueue the PR after a later approval. After a human approves, run `scripts/merge-pr.sh <n>
  <worktree>`: it checks the approval, clears a stale auto-merge, enqueues, waits for MERGED and removes the worktree. Never `--admin`, never push main, never weaken a test.
- **Releases need a human.** Open a PR that changes `version` in `components/*/component.yml` only when asked
  ([release](release.md)). Say what it releases and stop; a human merges it.
- PRs by other coding agents (bots) follow the same rules; a lead (human or agent) merges them, never the author.
- **Release only when asked;** after the publish, verify with a platform job on the new tag.
- **After an issue closes:** the closing comment on the issue says what it brings in plain words (no team chat
  line yet).
- Autonomy for a whole issue: the ship-issue playbook (`agents/playbooks/ship-issue.md`).
- Drift after a merge wave: the upkeep playbook, first with `dry-run`.
- Roles and playbooks live in `agents/`; tool adapters are generated (`scripts/sync-agent-adapters.sh`), never edited.

## Talking to people

- Say what a change brings or does not bring for the product and its users; no file paths, function or variable
  names in text for humans. Details on request; technical detail goes to issues, PRs, ADRs and docs.
- Questions are decisions: options, what each changes, your recommendation.
- Full URL for every PR and issue.
- Issues, PRs, docs and code comments in English; talk to each human in their language.
- Everything you write is a proposal until a human confirms the team agreed.
- No secrets in issues, comments, chat or artifacts.
