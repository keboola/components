---
name: ship-task
description: Autonomously ship a triaged task (a Linear or Jira ticket, or a task stated in chat) to the base branch without asking. This session is the lead. It splits the work into slices, cheaper worker subagents implement them in parallel worktrees, a reviewer subagent checks each slice for functional bugs only, and the lead opens a PR per slice and merges it after the approval. Use for "ship CFTL-123", "ship this task", "build the spec".
argument-hint: <ticket key | ticket URL | slug> [worker=standard] [reviewer=standard] [escalate=strong] [parallel=4]
---

# ship-task: triaged task to the base branch

Arguments: `$ARGUMENTS`. The first token is the task: a ticket key or URL, or the slug of a spec in
`.dev/tasks/<slug>/spec.md` (written by `agents/playbooks/triage.md`). The slug is the ticket key in lower case
(`CFTL-123` -> `cftl-123`; for a URL, the key in it), else the slug as given. Optional `key=value` tokens set the
tiers and the parallelism.
Defaults: `worker=standard reviewer=standard escalate=strong parallel=4`. How your tool starts, resumes and
runs sub-agents in parallel, and which model each tier is: `agents/README.md`. Always set the tier explicitly.

Project specifics (base branch, setup, checks, tests) live in `scripts/ship.config.sh`; commands to run the product
live in `AGENTS.md` and `docs/testing.md`.

## Authorization

Invoking this playbook **is** the human's request to: create worktrees and branches; commit, push, open draft PRs, mark
them ready after their reviews and merge them through the merge queue after the approval.

It does **not** authorize: pushing the base branch directly; editing other people's branches; writing to the ticket
tracker (offer a comment, post it on a yes); touching secrets or `.env`; paid or irreversible actions; deploying;
releases (a `version` change in a `component.yml`); accepting an ADR.

**Never ask the human.** For an ambiguity take the simplest reading consistent with the spec, the contracts and the
accepted ADRs, and record it in the plan and the PR as `Assumption (autonomous, proposal): ... because ...`.

**Stop only when:** the task has no spec with the verdict Build (run `agents/playbooks/triage.md` first; any other
verdict goes to the human), the spec is stale (its fingerprint paths changed a lot or its ADR was superseded: triage
again), another open PR already does the work, the change needs a credential or service you do not have to build
or run it (one needed only to test it is not a stop: ship it marked untested,
[test access](../../docs/testing.md#test-access)), or it would break a hard rule in `AGENTS.md`. Adoption
is never a stop (`AGENTS.md`). A stop is a short report. Never end a turn waiting for the human.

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
cat "$MAIN/.dev/tasks/<slug>/spec.md"
git -C "$MAIN" fetch --prune origin && gh pr list --state open && git -C "$MAIN" branch -r
git -C "$MAIN" log --oneline <spec sha>..origin/<base> -- <spec paths>
```

1. **Spec:** no spec, or a verdict other than Build: stop (see above). Large task (size L): every part of the spec
   is a delivery unit; order them by their dependencies.
2. **Existing work:** for each related open PR or branch, `git log origin/<base>..origin/<b>` and
   `git diff origin/<base>...origin/<b> --stat`. Continue it only if it clearly belongs to this task.
3. Read `AGENTS.md`, `docs/workflow.md`, the ADRs the spec names, and every file the spec names.
4. **Resume:** if `$MAIN/.dev/ship/<slug>/plan.md` exists, continue from the first unmerged slice; reuse existing
   branches and worktrees (`scripts/ship-start.sh` does).

## Phase 1: plan (one pass, no asking)

A **slice** is one PR that leaves the base branch working (new, not yet wired code is fine).
- Size: one worker, 15-30 minutes, 1-6 files, inside **one component folder** (plus its `CHANGELOG.md`).
- Slices that run at the same time own **disjoint files**. Hot shared files (schema, lockfile, main router,
  `AGENTS.md`, repo map) go to one slice per wave; `AGENTS.md` and the repo map are updated by the lead in the last
  slice of the task. Name new files too.
- New shared types or signatures: a **wave-0 contract slice** lands first; nobody else starts before it is merged.
- New ADR: number from `scripts/next-adr.sh`, status Proposed.
- Each slice: `id`, `branch` (`<slug>-<slice>`), owned files, `depends_on`, `risk`, **acceptance** (observable
  result) and **verify with** (exact command that runs the real thing; never "add a test").
- `risk` for slices touching security, secrets, money, data migrations, the state machine or a public contract.

Write the plan to `$MAIN/.dev/ship/<slug>/plan.md` (gitignored, also the resume state, with a status column) and show
the slice table to the human in the first report line; do not wait for an answer.

## Phase 2: build, review and merge (rolling)

### Start a slice

```bash
scripts/ship-start.sh <slug>-<slice>   # prints WORKTREE=<abs path> and PORT=<n>; exit 2 = collision
```

Run the lead from a checkout of the repo that owns the component, so adapters and sub-agents resolve in that repo. Every
worker and reviewer brief names its role file by absolute path (`<abs path>/agents/roles/<role>.md`), because a
worktree may not contain `public/agents/`.

Start a `worker` sub-agent for every startable slice at once, named `<slice id>` when your tool supports names.

```
Your role file: <abs path>/agents/roles/worker.md (read and follow it)
Slice <id> of task <ticket key or slug>: <title>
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
the same worker (or, if your tool cannot resume, a fresh one with the brief, its report and your answer). A wrong
premise in the spec: park the slice and triage the task again with the evidence. Then start a `reviewer` sub-agent right away (name `review-<id>`):

```
Your role file: <abs path>/agents/roles/reviewer.md (read and follow it)
Review slice <id> of task <ticket key or slug>.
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
  open a draft PR listing the open findings and leave it a draft (no `ready-pr.sh`), go on. This is the only PR
  opened for unfinished work: every other PR waits until the slice passed the gate and the local review. Dependent slices are
  parked too.
- **Follow-ups:** collect them for the final report (what, where, why it matters). Never fix a follow-up inside
  the slice, and never open a GitHub issue for it: the human puts it into their tracker.

### Crash recovery

In each slice worktree check `git log origin/<base>..HEAD` and `git status --short`, WIP-commit leftovers, spawn
a fresh worker with the previous brief plus "Continue from HEAD; read `git log origin/<base>..HEAD` first."

### Merge queue (lead only, one slice at a time, in dependency order)

```bash
scripts/ship-gate.sh "$WT" '<verify command>'      # 0 = GATE OK, 3 = rebase conflict, else the failed step
scripts/ship-pr.sh "$WT" "<imperative title>" <body-file>   # push, open the PR as a draft
scripts/ready-pr.sh <n> "$WT"                                # after the draft reviews: ready, the bot starts
```

- Before `ship-pr.sh`, check the diff for your own credentials: the values in the folder's `data/config.json`,
  `secrets.json` and `.env`, and any key or token you used in this session. The gate cannot know them.
- PR body: what and why, the ticket (key or URL), verify evidence. No customer names. No AI footer.
- A PR that changes a component ends its body with `## After release`
  ([what it says](../../docs/release.md#after-release)); give the body file to the reviewer with the diff.
- While the PR is a draft: run `agents/playbooks/review-loop.md` on Devin Review's findings (with
  `/component-review-pr` on a component change); wait for any requested human review.
- When those are done, `scripts/ready-pr.sh` marks it ready, which starts the PR reviewer bot
  (`keboola-pr-reviewer-bot`); never request the bot by hand. Its approval is the one approval a PR needs; when it
  does not approve, a human does. Answer its findings with `review-loop.md`; after fix commits run
  `scripts/ready-pr.sh` again (it re-requests the bot). A finding that needs a change is a fix round counted
  against the budget.
- Rebase conflict: with a teammate's merged change keep their side and adapt; trivial ones the lead resolves,
  others go back to the worker.
- **Never:** merge with a red gate, skip or weaken a test, `--admin`, push the base branch.
- `SHIP_AUTOMERGE=0` in `scripts/ship.config.sh`: `ship-pr.sh` stops at the open PR; no auto-merge.
  After the approval run `scripts/merge-pr.sh <n> <worktree>` (enqueues, waits, cleans up; when it
  says it left the worktree, leave it too: `SHIP_KEEP_WORKTREE` in `docs/workflow.md`). Dependent slices
  wait until it is merged (check with `gh pr view`), and the final report lists the PRs still waiting for an
  approval.
- After each merge: mark the slice merged in `plan.md`; start the slices it unblocked from fresh `origin/<base>`.

## Phase 3: close and report

1. Verify the spec's *Done when* on fresh `origin/<base>` with its *Verify with* commands.
2. Write `$MAIN/.dev/ship/<slug>/result.md`: a table *Done when -> evidence*, merged PRs, assumptions, follow-ups,
   parked slices.
3. Offer the human a short comment for the ticket, built from `result.md`; post it only on a yes.
4. `git worktree prune`.
5. Final report to the human, in their language, no code names: one line per merged PR (full link + what it
   brings); one line per stop, parked slice or unverified item; after a bigger unit, 2-5 bullets "what the product
   can do now".
