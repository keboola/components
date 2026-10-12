---
name: upkeep
description: Clean drift on the base branch - duplicated code, broken rules and ADRs, stale or contradicting docs, dead code - and fix the source agents copied each pattern from, so it does not spread again. Audits since the last upkeep with parallel read-only auditors, files one upkeep issue and ships it through ship-issue. Use for "upkeep", "upkeep dry-run", "clean up main".
argument-hint: "[dry-run] [since=<git ref>] [auditor=standard] [worker=standard] [reviewer=standard]"
---

# upkeep: drift and where it was learned

Arguments: `$ARGUMENTS`. `dry-run` stops after step 3. `since=<ref>` overrides the start of the range. `auditor`
is the auditors' tier; `worker`, `reviewer`, `escalate`, `parallel` go to ship-issue unchanged.

**Why.** Agents copy the nearest example, playbook, doc line or config. A bad pattern fixed only where it was found
comes back with the next PR. Every fix changes the copies **and the source**.

## Authorization

Without `dry-run`: everything `/ship-issue` may do, plus creating the upkeep issue (it goes straight to `backlog`:
the fixes restore the documented state and need no architect), and moving the git tag `upkeep/last`. `dry-run` is
read-only.

Never fix here (open a `triage` issue for the owner): product behavior, public contracts, anything an open PR
changes. Never delete or rewrite an accepted ADR, never drop information from `AGENTS.md` (move it to a linked doc),
never weaken a test or a check.

## 1. Scope

```bash
MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
git -C "$MAIN" fetch --prune --tags origin
HEAD=$(git -C "$MAIN" rev-parse origin/<base>)
BASE=<since=, else upkeep/last if it exists, else empty = whole repo>
WT="$(dirname "$MAIN")/$(basename "$MAIN")-wt/upkeep-${HEAD:0:7}"; RUN="$MAIN/.dev/upkeep/${HEAD:0:7}"
git -C "$MAIN" worktree add --detach "$WT" "$HEAD" && mkdir -p "$RUN"
git -C "$WT" log --format='%h %s' $BASE..$HEAD > "$RUN/commits.txt"
git -C "$WT" diff --stat $BASE..$HEAD > "$RUN/diff-stat.txt"
scripts/agents-md-check.sh > "$RUN/checks.txt" || true
```

## 2. Audit (four read-only auditors in parallel)

Read-only sub-agents at tier `<auditor>`, named `audit-<lens>`, all started at once:

```
You are a read-only auditor. Do not edit, commit, push or comment anywhere.
Checkout: <WT> (detached at <HEAD>). Range: <BASE>..<HEAD> (empty = whole repo).
Commits: <RUN>/commits.txt  Changed files: <RUN>/diff-stat.txt  Mechanical checks: <RUN>/checks.txt
Read AGENTS.md and the accepted ADRs first. Lens: <lens>.
Focus on what changed in the range, compare against the whole repo.
For every finding also find its SOURCE: the example, playbook step, agent prompt, doc line or config an agent most
likely copied it from (`git log -S`, the PR body, the closest similar file), or "none".
Output only JSON lines:
{"lens": "...", "what": "...", "where": ["path:line"], "source": "path:line|none",
 "fix": "change to copies and source", "risk": "safe|behavior|unsure", "confidence": 0-100}
No style or lint findings.
```

Lenses:
- **duplication:** a second implementation of something that exists (HTTP and retries, config loading, logging,
  error shapes, storage access, test helpers).
- **rules:** the hard rules and conventions of `AGENTS.md` and the accepted ADRs: secrets in logs, invented
  defaults, mocks where they are not allowed, a decision without an ADR, test data built into code.
- **docs:** `AGENTS.md`, `docs/`, ADRs, `agents/` (roles and playbooks) against the code: paths, commands,
  names that no longer exist; two docs that contradict; a playbook step teaching an old pattern; `AGENTS.md` over its
  budget (propose which lines move where).
- **dead:** code, scripts, examples and config nothing uses (check dynamic references first); code documented as
  existing but never called.

## 3. Triage (lead)

1. Add mechanical findings no auditor covered.
2. Drop: confidence below 60, no location, duplicates across lenses, anything an open PR changes.
3. Open each cited `path:line` and confirm it (about 30 s); drop false ones and unconfirmable ones below 80.
4. `risk` other than `safe`: do not fix; open a `triage` issue for the owner.
5. Group the rest into slices with the ship-issue rules. A slice fixes the copies and the source; if the right
   pattern is written nowhere, the source fix adds one line to the doc agents read for that area (`AGENTS.md` only
   when every agent needs it).

Save `$RUN/findings.md`. **`dry-run` ends here:** show the table in plain words, remove the worktree, stop.

## 4. Issue, 5. Ship, 6. Mark

```bash
gh issue create --title "Upkeep <YYYY-MM-DD>: <N> fixes up to <HEAD short>" --label backlog --body-file "$RUN/issue.md"
```

Body: range, owner issues from step 3.4, one section per slice (findings, **source**, fix, *Done when*). Remove the
audit worktree, then follow `agents/playbooks/ship-issue.md` with the step-3 slices as its plan. After the last
slice is merged or parked:

```bash
git -C "$MAIN" tag -f upkeep/last <HEAD> && git -C "$MAIN" push -f origin upkeep/last
```

Report how many findings went to owners instead of being fixed, with links.
