---
name: ship-issue
description: Autonomously ship a backlog GitHub issue or epic to the base branch without asking. This session is the lead. It splits the work into slices, cheaper worker subagents implement them in parallel worktrees, a reviewer subagent checks each slice for functional bugs only, and the lead squash-merges every green slice as soon as it is ready. Use for "ship #42", "ship issue 42", "take the backlog".
argument-hint: <issue# | url | backlog> [worker=standard] [reviewer=standard] [escalate=strong] [parallel=4]
---

# ship-issue: backlog issue to the base branch

Arguments: `$ARGUMENTS`. The first token is the issue (number or URL) or `backlog` (take the oldest startable
backlog issues, one lead run each, up to `parallel`). Optional `key=value` tokens set the tiers and the parallelism.
Defaults: `worker=standard reviewer=standard escalate=strong parallel=4`. How your tool starts, resumes and
runs sub-agents in parallel, and which model each tier is: `agents/README.md`. Always set the tier explicitly.

Project specifics (base branch, setup, checks, tests) live in `scripts/ship.config.sh`; commands to run the product
live in `AGENTS.md` and `docs/testing.md`.

## Authorization

Invoking this playbook **is** the human's request to: claim the issue; create worktrees and branches; commit, push,
open PRs and merge them through the merge queue; comment on issues and open follow-up issues (label `triage`).

It does **not** authorize: pushing the base branch directly; editing other people's branches or issues assigned to
them; touching secrets or `.env`; paid or irreversible actions; deploying; releases (a `version` change in a
`component.yml`); accepting an ADR.

**Never ask the human.** For an ambiguity take the simplest reading consistent with the spec, the contracts and the
accepted ADRs, and record it on the issue as `Assumption (autonomous, proposal): ... because ...`.

**Stop only when:** the issue does not exist, is closed, **has no `backlog` label**, is assigned to someone else, is
stale (`scripts/triage-stale.sh <n>` exits 1: move it back to `triage` with `--relabel` and stop), needs a
credential or service you do not have, or would break a hard rule in `AGENTS.md`. A stop is one issue comment plus a
short report. Never end a turn waiting for the human.

## Running as a sub-agent

When another agent started this lead, background notifications go to the parent. Run workers and reviewers in the
foreground (start several at once when your tool allows it), never hand back with a worker, reviewer or merge in
flight, and resume sub-agents by the id your tool returned.

## Roles

| Role | Who | Does |
|---|---|---|
| Lead | this session | Plans and slices; owns every git remote and GitHub write; filters review findings; runs the merge queue. Writes code only for a wave-0 contract slice or glue under ~20 lines. |
| Worker | role `worker`, tier `<worker>` | One slice in its own worktree; commits locally. |
| Reviewer | role `reviewer`, tier `<reviewer>` (`<escalate>` for risky slices) | Read-only functional review of one slice. |
| Escalation | fresh role `worker`, tier `<escalate>` | Takes a slice over after two failed fix rounds. |
| Scout | any read-only sub-agent, tier `cheap` | Optional: maps unfamiliar code, returns `path:line`. |

Lead context hygiene: never read worker transcripts; work from reports, `git diff --stat` and cited `path:line`.

## Phase 0: intake

```bash
MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
gh issue view <n> --comments
gh issue view <n> --json number,title,state,assignees,labels,body
git -C "$MAIN" fetch --prune origin && gh pr list --state open && git -C "$MAIN" branch -r
scripts/triage-stale.sh <n>
```

1. **Epic** (has sub-issues): every open `backlog` sub-issue is a delivery unit; skip closed, foreign-assigned,
   non-backlog or externally blocked ones; order the rest by their blockers.
2. **Existing work:** for each related open PR or branch, `git log origin/<base>..origin/<b>` and
   `git diff origin/<base>...origin/<b> --stat`. Continue it only if it clearly belongs to this issue.
3. **Claim:** `gh issue edit <n> --add-assignee @me` and comment `Shipping autonomously with /ship-issue; slice plan follows.`
4. Read `AGENTS.md`, `docs/workflow.md`, the ADRs the spec names, and every file the spec names.
5. **Resume:** if `$MAIN/.dev/ship/<n>/plan.md` exists, continue from the first unmerged slice; reuse existing
   branches and worktrees (`scripts/ship-start.sh` does).

## Phase 1: plan (one pass, no asking)

A **slice** is one PR that leaves the base branch working (new, not yet wired code is fine).
- Size: one worker, 15-30 minutes, 1-6 files, inside **one component folder** (plus its `CHANGELOG.md`).
- Slices that run at the same time own **disjoint files**. Hot shared files (schema, lockfile, main router,
  `AGENTS.md`, repo map) go to one slice per wave; `AGENTS.md` and the repo map are updated by the lead in the last
  slice of the issue. Name new files too.
- New shared types or signatures: a **wave-0 contract slice** lands first; nobody else starts before it is merged.
- New ADR: number from `scripts/next-adr.sh`, status Proposed.
- Each slice: `id`, `branch` (`<issue>-<slug>`), owned files, `depends_on`, `risk`, **acceptance** (observable
  result) and **verify with** (exact command that runs the real thing; never "add a test").
- `risk` for slices touching security, secrets, money, data migrations, the state machine or a public contract.

Write the plan to `$MAIN/.dev/ship/<n>/plan.md` (gitignored, also the resume state, with a status column) and post
the slice table as an issue comment.

## Phase 2: build, review and merge (rolling)

### Start a slice

```bash
scripts/ship-start.sh <issue> <slug>   # prints WORKTREE=<abs path> and PORT=<n>; exit 2 = collision
```

Run the lead from a checkout of the repo that owns the issue, so adapters and sub-agents resolve in that repo. Every
worker and reviewer brief names its role file by absolute path (`<abs path>/agents/roles/<role>.md`), because a
worktree may not contain `public/agents/`.

Start a `worker` sub-agent for every startable slice at once, named `<slice id>` when your tool supports names.

```
Your role file: <abs path>/agents/roles/worker.md (read and follow it)
Slice <id> of issue #<issue>: <title>
Worktree: <abs path>   branch <branch>   base origin/<base> <short sha>
Shell prefix: cd <abs path> &&
Port: <PORT>
Context: <the relevant part of the spec, verbatim>
Goal: <one paragraph>
Owned files: <list>
Start reading at: <path:line pointers>
Interfaces to use / provide: <signatures, from merged slices too>
Assumptions already made: <lead's rulings>
Acceptance: <observable results>
Verify with: <exact command(s)>
Out of scope: <what other slices or follow-ups handle>
```

### When a worker reports

Check in about a minute: `git -C "$WT" diff --stat origin/<base>...HEAD` stays in the owned files; `STATUS` and
`VERIFIED` are plausible. `NEEDS_CONTEXT`/`BLOCKED`: answer once from code and docs, record the assumption, resume
the same worker (or, if your tool cannot resume, a fresh one with the brief, its report and your answer). A wrong premise in the spec: comment on the issue, move it back to `triage`, park
the slice. Then start a `reviewer` sub-agent right away (name `review-<id>`):

```
Your role file: <abs path>/agents/roles/reviewer.md (read and follow it)
Review slice <id> of issue #<issue>.
Worktree: <abs path>   diff: git -C <abs path> diff origin/<base>...HEAD
Acceptance: <from the plan>
Verify with: <command, with the slice's port>
Worker report: <paste>
Risk focus: <security | data | money | contract | none>
[Re-review: previous findings <list>; review commits <old sha>..HEAD and say whether each is fixed.]
```

Never idle while a review runs: start the next slice, merge a green one, or do the glue.

### When a review comes back

- **Filter:** drop style/lint, findings without a concrete scenario, confidence below 80. Open each remaining
  `path:line` and confirm it (about 30 s); drop the false ones.
- No blockers: the slice goes to the merge queue. Blockers: resume the same worker with them verbatim, then
  re-review only the fix commits.
- **Budget:** two fix rounds; round 3 is a fresh worker at tier `<escalate>`; if that fails, **park**: push,
  open a draft PR listing the open findings, comment on the issue, go on. Dependent slices are parked too.
- **Follow-ups:** search for an existing issue, else open a self-contained one with label `triage`. Never fix a
  follow-up inside the slice.

### Crash recovery

In each slice worktree check `git log origin/<base>..HEAD` and `git status --short`, WIP-commit leftovers, spawn
a fresh worker with the previous brief plus "Continue from HEAD; read `git log origin/<base>..HEAD` first."

### Merge queue (lead only, one slice at a time, in dependency order)

```bash
scripts/ship-gate.sh "$WT" '<verify command>'      # 0 = GATE OK, 3 = rebase conflict, else the failed step
scripts/ship-pr.sh "$WT" "<imperative title>" <body-file>   # push, PR, wait for checks incl. the review bot, squash-merge
```

- PR body: what and why, verify evidence, `Closes #<n>` only in the **last** slice of issue `n` (earlier slices:
  `Refs #<n>`). No AI footer.
- The GitHub review bot (another vendor's model, `.github/workflows/agent-review.yml`) is a required check; its
  report is a PR comment. Answer each finding in one PR comment: fixed (with the commit) or rebutted with evidence
  (`path:line`, command output); the next push re-runs the review, which sees that comment. Its FIX verdict is a
  fix round counted against the budget.
- Rebase conflict: with a teammate's merged change keep their side and adapt; trivial ones the lead resolves,
  others go back to the worker.
- **Never:** merge with a red gate, skip or weaken a test, `--admin`, push the base branch.
- `SHIP_AUTOMERGE=0` in `scripts/ship.config.sh`: humans approve. `ship-pr.sh` stops at the open PR; no auto-merge.
  After the approval run `scripts/merge-pr.sh <n> <worktree>` (enqueues, waits, cleans up). Dependent slices
  wait until it is merged (check with `gh pr view`), and the final report lists the PRs waiting for a human.
- After each merge: mark the slice merged in `plan.md`; start the slices it unblocked from fresh `origin/<base>`.

## Phase 3: close and report

1. Verify each issue's *Done when* on fresh `origin/<base>` with its *Verify with* commands.
2. Comment on the issue: a table *Done when -> evidence*, merged PRs, assumptions, follow-ups, parked slices.
   Close an epic only when all sub-issues are closed and its own *Done when* holds.
3. No team chat line yet: the closing comment from step 2 is the record.
4. `git worktree prune`.
5. Final report to the human, in their language, no code names: one line per merged PR (full link + what it
   brings); one line per stop, parked slice or unverified item; after a bigger unit, 2-5 bullets "what the product
   can do now".
