---
name: review-loop
description: Answer all review feedback on an open pull request until nothing actionable is left. Collects every review thread, review summary and bot report, fixes or rebuts each one with evidence, verifies, pushes, replies, resolves, and repeats. Works with human and bot reviewers; never merges. Use for "fix the PR comments", "address the review", "babysit the PR".
argument-hint: <pr#> [rounds=N]
---

# review-loop: answer review feedback until the PR is clean

Arguments: `$ARGUMENTS`. The first token is the PR number (default: the PR of the current branch). `rounds=N` caps
the loop (default 5). Tiers and sub-agents: `agents/README.md`.

Why a loop: every push can draw new findings, and a reviewer that is not the author catches what the author
overlooks. Why a gate on each finding: reviewers, bots included, also report noise. Implementing every comment
churns the PR; dismissing a real one ships a bug. Each finding gets a verdict backed by the code.

## Authorization

Invoking this playbook **is** the human's request to: commit and push to the PR branch **this session owns**; reply
to review threads and PR comments; resolve a thread you answered; comment `/devin review` once per head when
Devin Review did not start (see *Wait for Devin Review*); edit the PR description when it drifted; mark
the PR ready for review with `scripts/ready-pr.sh` when the loop ends clean (see *Draft first*).

It does **not** authorize: merging or enabling auto-merge, `--admin`, force-push, editing someone else's branch,
approving or requesting changes as a review verdict, a `version` change in a `component.yml`, touching secrets.
On a branch you do not own: comment-only mode (see Pre-flight).

**Never ask the human.** Take the simplest reading consistent with the code and the accepted ADRs, and say so in
the reply. Findings that need a decision go to *Hand to a human*, not into a question.

## Draft first

Every PR opens as a draft ([workflow](../../docs/workflow.md)). The PR reviewer bot (`keboola-pr-reviewer-bot`)
starts only when the PR is marked ready for review, so it reviews a head that the other reviews already cleaned:

1. **Draft:** this loop answers Devin Review (in repositories listed in `SHIP_DEVIN_REPOS`; what it reports:
   `REVIEW.md`), your own review (`/component-review-pr` on a component change) and any human review requested
   on the PR. Never request the bot by hand.
2. **Clean and no requested review pending:** `scripts/ready-pr.sh <pr> <worktree>` marks the PR ready (it refuses
   while a check fails, a thread is unresolved, a requested review is pending or Devin Review has not finished
   the head commit). The bot starts; run the loop again on its findings.
3. **Fix commits on a ready PR:** Devin reviews them, the bot has not; after Devin finished and its threads are
   answered, run `scripts/ready-pr.sh` again, which re-requests the bot. On a branch you do not own
   (comment-only mode) never change the draft state.

A PR parked with open findings stays a draft.

## Pre-flight

```bash
gh auth status
gh pr view <pr> --json number,state,headRefName,baseRefName,headRefOid,mergeable,body
git rev-parse --abbrev-ref HEAD && git status --short
gh api user --jq .login
gh pr view <pr> --json author,isCrossRepository --jq '{author: .author.login, fork: .isCrossRepository}'
```

Stop when the PR is not open, or the local branch is not its head branch.

**Ownership check.** You own the branch only when the PR is not from a fork (`fork` is false) **and** its author is
your `gh api user` login, or the human named this PR as theirs to fix. Otherwise run in **comment-only mode**:
judge every finding and post the verdicts as one PR comment; never commit, push or resolve a thread.

A `CONFLICTING` or behind PR: merge `origin/<base>` into the branch (`git merge origin/<base>`, resolve, verify,
plain `git push`); a review of a conflicted head is wasted. Never rebase a pushed branch: that needs a force-push.
Uncommitted changes you did not make: leave them out of every commit.

## One round

### 0. Wait for Devin Review

Devin reports on the commit status `Devin Review` of the head commit, not with a review: a clean run posts no
review at all, and `success` comes also when it found something. Read it every few minutes with
`scripts/devin-status.sh <pr>` (read-only; `ready-pr.sh` uses the same rules). In comment-only mode run it from a
checkout of the base branch, never from the PR's branch: its author could have changed the script. It prints one
verdict and Devin's own words:

| Verdict | Do |
|---|---|
| `DONE` | collect (also outside `SHIP_DEVIN_REPOS`, where Devin does not run) |
| `WAIT` | read it again in a few minutes; no status on the head: follow the printed steps |
| `ACT` | do what it says, push, back to step 0; comment-only mode: hand to a human |
| `HUMAN` | hand to a human: stop the loop, quote the verdict in the final report, never mark the PR ready past it |

At its spend limit Devin skips the review and says so in the status (`HUMAN`). Never comment `/devin review`
then: a manual review runs past the limit and costs.

### 1. Collect: all three sources

An empty thread list does not mean "no feedback". Fetch all of them:

```bash
OWNER_REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
gh api graphql -F owner="${OWNER_REPO%/*}" -F repo="${OWNER_REPO#*/}" -F number=<pr> -f query='
query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){pullRequest(number:$number){
 reviewThreads(first:100){nodes{id isResolved isOutdated path line
  comments(first:20){nodes{body author{login} createdAt}}}}
 reviews(first:50){nodes{state body author{login}}}}}}'
gh api --paginate "repos/$OWNER_REPO/issues/<pr>/comments" --jq '.[] | {id, author: .user.login, body}'
```

1. **Review threads** with `isResolved == false`. Outdated ones count: the concern may still hold.
2. **Review summaries** (the body of a submitted review) that contain requests.
3. **PR comments** from bots or humans: a bot report is often one comment with a findings table, not threads.
   Skip rows already struck through or marked done. Dedupe a finding that appears as both thread and table row.
   A component-review report has the header `| # | Area | Sev | Location | Finding |`, one finding per row; its
   inline comments start with `**[#N · Sev]**`. Keep `#N` as the finding's handle and cite it in every reply.

**No open feedback** (no unresolved thread, no live finding, and Devin Review done on the head per step 0): say "no unresolved comments", compare the PR
description with `git log origin/<base>..HEAD` and `git diff origin/<base>...HEAD`, update only the stale parts
keeping its structure and Devin's block (step 4), and stop.

Write each finding down: id, author, `path:line`, the ask. More than 100 threads: page through all of them.

### 2. Judge: one verdict per finding

Read the file around `path:line` and `git diff origin/<base>...HEAD`; do not take the comment's word for it. Then:

| Verdict | Meaning | Action |
|---|---|---|
| Fix | Correct, in scope, safe for existing configurations | Change the code |
| Already done | The code (or a later commit) already does it | Reply with the commit, resolve |
| Rebut | Wrong about the code, or noise (see below) | Reply with evidence, resolve |
| Defer | Real, but outside this PR | Reply, list it as a follow-up in the final report, resolve |
| Hand to human | Redesign, a question, an owner's trade-off | Reply with the ask and a recommendation; leave open |

Judging rules:
- **Trace before you believe.** "What if this is `None`?" is a finding only if a real caller can pass `None`.
- **Preference is not a finding.** "I would do it differently" without a concrete defect: rebut, politely.
- **One call site, no abstraction.** A helper or interface for a single use needs a second real use.
- **Code the PR did not touch** is a Defer, not a Fix: real bugs are deferred, never dismissed.
- **Modern syntax flagged as invalid:** check the Python version the component pins and run that line under it.
- **Usually real:** docs, help text or schema text that drifted from the code; tests that do not test what their
  name says; silent truncation, type coercion and null-unsafe helpers in extraction code. Default to Fix.
- **When unsure, treat it as real.** A wrongly fixed nit costs a commit; a wrongly dismissed bug costs a release.
- **Never rebut on a pattern alone:** secrets and auth, backward compatibility (configuration schema and defaults,
  output tables and columns, primary keys, state, sync actions, `docs/component-standards.md`), data loss, a real
  failure turned into a silent success, injection and unvalidated input. Rebut these only by showing at
  `path:line` that the comment is wrong about the code.
- Platform or UI behaviour claims: check the published docs (developers.keboola.com) before you accept or reject.
- **Calibration:** more than five Fixes in one round: re-check each against this list.

When the work is large, judge in a separate sub-agent with a fresh context (tier `standard`, role `reviewer`,
read-only): it returns `finding id, verdict, one-line reason` and posts nothing. A verdict the judge and you
disagree on defaults to Fix.

### 3. Fix

- Change only what the finding asks, one component per PR ([workflow](../../docs/workflow.md)). Rebuts and
  deferrals change no code.
- Then `tools/component format --changed` and `tools/component verify <folder>`; a failing check from your change
  is fixed before the commit. Pre-existing failures: note them, do not hide them.
- One commit per round: `git commit -m "Address review comments (#<pr>)"`; add the missing `## Unreleased` line
  in the component's `CHANGELOG.md` if the fix changes behaviour. No `version` change.
- **Self-review before the push** (skip it when the round made no commit, and in comment-only mode). Each push
  starts another review (a Devin Review run, which costs, or the bot), and most later findings are defects in the
  fix itself or the same root cause left elsewhere in the diff. Run a sub-agent with a fresh context (tier
  `standard`, role `reviewer`, read-only) with the findings of this round and `REVIEW.md`. It reviews this round's
  commit (`git show HEAD`) and searches the whole PR diff (`git diff origin/<base>...HEAD`) for the same root
  cause: is each finding fixed at every place it occurs in the PR (code the PR did not touch is a Defer), does the
  fix break what the old code or text guaranteed, does it contradict anything nearby? Fix what it confirms, run the
  format and verify commands above again, then fold all of it into the same commit (`git add` and
  `git commit --amend`; it is not pushed yet, so no force-push) and push once.
- `git push` (never force). No commit when no finding needed a change.
- CI red on the new head: classify before acting. Failure in code the diff changed: fix it. In code the diff did
  not touch: the branch is probably behind `origin/<base>`, merge it in. Infrastructure or network flake: rerun the job
  once; an identical second failure is not a flake.

### 4. Answer and resolve

Reply on the thread, then resolve it. Replies are short: what, where, why. No filler, no apology.

```bash
gh api graphql -F id=<threadId> -F body='<reply>' -f query='
mutation($id:ID!,$body:String!){
 addPullRequestReviewThreadReply(input:{pullRequestReviewThreadId:$id,body:$body}){comment{id}}}'
gh api graphql -F id=<threadId> -f query='
mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}'
```

- Fix: `Fixed in <sha>: <what changed>.`
- Already done: `Already addressed in <sha>: <how>.`
- Rebut: `Not changing this: <reason> (<path:line> or command output).` Evidence, never tone. Devin Review never
  answers a reply: resolve its thread yourself after the reply. It resolves a thread itself when a push fixed it.
- Defer: `Real, out of scope here. Tracked in #<n>.`
- Hand to human: `Needs a decision: <what the reviewer wants>. Recommendation: <one line>.` Do not resolve.

Findings from a PR comment or review summary have no thread: post **one** PR comment listing each finding by its
number and outcome, never one comment per row. Edit your own earlier comment instead of adding another.
A reviewer from another team reads cold: say what changed and why, not only "done".

When the diff has drifted from the PR description, update the changed parts only (`gh pr edit <pr> --body-file`).
Start from the current body (`gh pr view <pr> --json body -q .body`) and keep Devin's block between
`<!-- devin-review-badge-begin -->` and `<!-- devin-review-badge-end -->` as it is.

### 5. Decide whether to continue

Stop when one of these holds:

- **Clean:** no unresolved actionable thread, no unanswered finding, the verify passes, CI is green or only
  pending, and, where step 0 applies, Devin Review is done on the current head (a push in this round means a
  new head, so go back to step 0 first). Threads left open for a human do not block *clean*.
- **Only human items left:** every open thread is *Hand to human*.
- **No progress:** the round made no commit, found nothing new, and only repeated points you already rebutted.
  Two reviewers disagreeing in a circle is a human's call; do not loop on it.
- **Round limit:** `rounds` reached.

Otherwise wait for the next review (Devin Review runs on every push: step 0; on a ready PR re-request the bot with
`scripts/ready-pr.sh` after Devin finished your push; poll `gh pr view <pr> --json reviews,statusCheckRollup` a
few times; never block on a reviewer that is not configured) and start the next round. Never wait forever.

When the loop stops *clean*, run `scripts/ready-pr.sh`: on a draft it marks the PR ready (step 2 of *Draft first*),
on a ready PR with fix commits it re-requests the bot (step 3). If the script exits nonzero, report what blocked
it and stop. If it says the bot has already reviewed the head commit, stop. Otherwise, wait for the bot's
review and run the loop again on its findings.

## Never

Merge, enable auto-merge, `--admin`, force-push, rebase a pushed branch;
delete a reviewer's comment (answer and resolve it); resolve a
thread you did not answer; weaken or skip a test to satisfy a finding; write customer names, internal hosts or a
secret value into a reply; claim a fix you did not run.

## Final report

To the human, short, no code names: PR link; rounds run and why the loop stopped; per outcome the count of Fix,
Already done, Rebut, Defer, Hand to human; **every rebuttal with its one-line reason** so a wrong dismissal is
easy to catch; follow-ups for the human's tracker; verify and CI state; each open *Hand to human* thread with the concern and
your recommendation; whether the PR is still a draft or ready and reviewed by the bot. End with: the merge is the
human's.
