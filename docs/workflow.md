# Workflow: tasks, branches, PRs and write-ups

How humans and agents coordinate in this repository.

## Tasks

Work comes from the team's ticket trackers (Linear, Jira) or from a human in chat. This repository has no issue
queue: GitHub issues are not used for component work, and agents never open them.

- **Triage first:** `agents/playbooks/triage.md` judges a task before anyone builds it. The architect looks for the
  real need behind the ticket and returns a verdict: Build, Solve differently, Don't build, or Needs a decision.
  A patch or PR attached to the ticket is one hypothesis, not the answer.
- **Build only a task with the verdict Build:** `agents/playbooks/ship-task.md` takes the spec
  (`.dev/tasks/<slug>/spec.md`, local and gitignored) and ships it. A spec whose paths changed a lot since its
  fingerprint, or whose ADR was superseded, is triaged again.
- **Also a task:** standardizing or upgrading a component, upkeep, a health review's finding group. They go through
  the same triage and ship path.
- **Follow-ups** (bug, deferred idea, question outside the current task) go into the final report and the PR
  description. The human puts them into their tracker.
- **Writing to a ticket** (comment, status) only when the human asks; offer the text.
- Research ends with one report: method, numbers, recommendation, what remains unverified.

## Branches, worktrees and PRs

- **Worktree per task from fresh `origin/main`:** `scripts/ship-start.sh <branch>` (collision check, worktree in
  `../<repo>-wt/<branch>`, setup, free port). Never work in the main checkout; never copy `.env`.
  In a repo that holds this kit as `public/`, a kit change starts inside it: `cd public && scripts/ship-start.sh
  <branch>` gives `../<that repo>-wt/public-<branch>`, a worktree of this repo; the ship scripts there act on this
  repo and run `tools/public-check` with that repo's `tools/public-check-patterns.txt`.
- Never change the shared git config or export `GIT_DIR`/`GIT_WORK_TREE`.
- **Check open PRs and branches**, not only main, before you design and before you open a PR; build on related work.
- Branch `<ticket key or slug>-<what>` in lower case; the PR names the ticket (key or URL) when there is one.
- **One component per PR.** A PR changes one folder under `components/` (plus its docs); shared tooling goes in its
  own PR. A component change adds a line under `## Unreleased` in that folder's `CHANGELOG.md`.
- **Say what happens after release.** The description of a PR that changes a component has a section
  `## After release` ([what it says](release.md#after-release)); `scripts/ship-pr.sh` refuses the PR without it.
- **Gate:** `scripts/ship-gate.sh <worktree> '<verify command>'` (rebase, `tools/component format` and `verify` for
  the changed folders, AGENTS.md check).
- **Review:** a reviewer agent locally (`agents/roles/reviewer.md`), then the reviews on GitHub. Answer each
  finding with `agents/playbooks/review-loop.md`: fix, or rebut with evidence; then resolve the thread.
- **Open the PR as a draft, only for finished work.** After the gate and the local review: `scripts/ship-pr.sh`
  (push, draft PR, stops: `SHIP_AUTOMERGE=0`). Never open a PR for work in progress: Devin Review reviews every
  push from the moment the PR exists, and each run costs. The one exception: a slice parked by ship-task.
  While it is a draft: answer Devin Review and your own review loop (`review-loop.md`, `/component-review-pr` on a
  component change), and wait for any human review you or the task requested. Push the fixes of one round at once.
- **Devin Review** (in repositories listed in `SHIP_DEVIN_REPOS`, `scripts/ship.config.sh`) finds bugs; it never
  approves. What it reports is in `REVIEW.md`; why: [ADR-0008](adr/0008-devin-review-finds-bugs-bot-approves.md).
  It reports on the commit status `Devin Review` (`pending`, then `success`, also with findings) and posts findings
  as review threads. `scripts/devin-status.sh <pr>` says whether Devin is done with the head commit and what to do
  (wait, act, or hand to a human). Only a status written by Devin's own account counts: anyone with write
  access can post a status of that name. At its spend limit (per PR, or the organization's credits) Devin skips the
  review: a human decides; never comment `/devin review` then. Devin never answers a reply: rebut with evidence,
  then resolve the thread yourself.
- **Ready for review starts the bot.** When those reviews are done: `scripts/ready-pr.sh <n> <worktree>`. It refuses
  while a check fails, a thread is unresolved, a requested review is pending or Devin Review has not finished the
  head commit, then runs `gh pr ready`. It also refuses, and so does `scripts/merge-pr.sh`, when CI never started
  on the head commit (no required check has a run and nothing is running): close and reopen the PR or push an
  empty commit, as the script says. `keboola-pr-reviewer-bot` starts on ready for review: never request it by
  hand. Exception: fix commits on a ready PR that the bot has not reviewed; run `scripts/ready-pr.sh` again and it
  re-requests the bot once Devin has finished them and no thread is open.
  Limit: on a PR authored by a GitHub App (`<name>[bot]`, `app/<name>` in `gh`) the bot does not start on ready
  for review, and a request from the App is ignored too: it trusts only an author or requester with write access.
  A human with write access requests it; the script says so.
- **One approval merges it.** The org ruleset requires one approving review on every PR; the bot's approval is that
  review. When the bot does not approve, a human does. Do not turn on auto-merge: it did not enqueue the PR after a
  later approval. After the approval, run `scripts/merge-pr.sh <n> <worktree>`: it checks the approval, clears a
  stale auto-merge, enqueues, waits for MERGED and removes the worktree. With `SHIP_KEEP_WORKTREE=1` in the
  environment it leaves the worktree and the local branch: something else on that machine removes them later,
  because sessions may still run inside, so do not remove them yourself. Never `--admin`, never push main, never
  weaken a test.
- **Releases need a human's request.** Open a PR that changes `version` in `components/*/component.yml` only when a
  human asks ([release](release.md)). It needs the same one approval as every PR; say what it releases.
- PRs by other coding agents (bots) follow the same rules; a lead (human or agent) merges them, never the author.
- **Release only when asked;** after the publish, verify with a platform job on the new tag.
- **After a task is done:** the final report says what it brings in plain words; offer a ticket comment.
- Autonomy for a whole task: the ship-task playbook (`agents/playbooks/ship-task.md`).
- Drift after a merge wave: the upkeep playbook, first with `dry-run`.
- Roles and playbooks live in `agents/`; tool adapters are generated (`scripts/sync-agent-adapters.sh`), never edited.

## Talking to people

- Say what a change brings or does not bring for the product and its users; no file paths, function or variable
  names in text for humans. Details on request; technical detail goes to PRs, ADRs and docs.
- Questions are decisions: options, what each changes, your recommendation.
- Full URL for every PR and ticket.
- PRs, docs and code comments in English; talk to each human in their language.
- Everything you write is a proposal until a human confirms the team agreed.
- No secrets in tickets, comments, chat or artifacts.
