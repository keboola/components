---
name: why-this-code
description: Find why component code is shaped the way it is before you change it - a guard, retry, workaround, odd default, magic number or dead-looking branch. Reads this repo's history, then the old source repo at the snapshot commit from catalog.json, its PRs, and the vendor's public API docs. Returns a cited answer that separates what the record says from what is inferred. Read-only, posts nothing. Use for "why is this here", "is it safe to remove", or before refactoring legacy code. Not for a failing job.
argument-hint: "<path[:lines] | symbol> [question]"
---

# why-this-code: the reason behind odd code

Arguments: `$ARGUMENTS`. Code shows what it does, never why. The why sits in commits, PRs and vendor docs, and
it is incomplete. Existing configurations depend on odd-looking code ([AGENTS.md](../../AGENTS.md) rule 1), so
delete or "fix" it only after you know what it is for.

Read-only: change nothing, post nothing. If the answer belongs in a PR or a ticket, the human asks for it.
Never put customer names, secrets or customer data into the answer; it may end up in a public PR.

## 1. Pin the target and the question

Name the target (file and lines, symbol, constant, schema field) and the question (rationale, tradeoff,
"safe to remove?"). If it is vague, pick the likeliest target, say so in one line and go on. A guess inside the
question ("I assume it is for rate limits?") is a hypothesis to test, not the answer.

## 2. History in this repo

Components were imported as snapshots without history ([migration](../../docs/migration.md)), so this repo
usually shows one import commit plus later changes. Work them out first.

```bash
git blame -L <start>,<end> <file>
git log -L <start>,<end>:<file> --format='%h %ad %s' -s      # edits of exactly these lines
git log --follow --format='%h %ad %s' --date=short -- <file>
git log -1 --format=%B <sha>                                  # PR number, ticket reference
gh pr view <number> --json title,body,mergedAt,comments,reviews
```

If the lines were last touched by the import commit, the reason is in the old repo: go to step 3. If a later
change here touched them, read its PR and continue to step 3 for the origin.

## 3. History in the old source repo

`catalog.json` names it and the snapshot commit. Read the entry; never guess the repo from the folder name.

```bash
python3 -c "import json; c=json.load(open('catalog.json'))['components']; \
print(next(x for x in c if x['folder']=='<folder>'))"
```

`source.repo` is the host and path, `source.path` the subfolder when one repo held several components
(templates always do), `commit` the snapshot. Clone to a scratch directory outside this repo and read-only:

```bash
GIT_TERMINAL_PROMPT=0 git ls-remote https://<source.repo> HEAD   # readable? an error means no
git clone --quiet https://<source.repo> <scratch>/src && cd <scratch>/src
git cat-file -t <commit>                           # the snapshot must exist
git log -L <start>,<end>:<path-in-old-repo> --format='%h %ad %s' -s <commit>
git log -S'<literal>' --format='%h %ad %s' --date=short <commit> -- <source.path>
git log --merges --ancestry-path --reverse --format='%h %s' <introducing-sha>..<commit> -- <source.path>
```

- In the `--reverse` list the first line is the merge that brought the commit in; later ones are unrelated.
- The old file layout can differ from this repo's: find the code by a literal string (`-S`), not by line number.
- Trace past the last touch to the commit that introduced the target; the latest commit is rarely the reason.
- Squash and merge commits carry the PR number in the subject (`(#12)`, `Merged in ... (pull request #12)`).
  For a GitHub source: `gh pr view <n> --repo <owner/repo> --json title,body,comments,reviews`; also search
  `gh pr list --repo <owner/repo> --state all --search <sha>`. Other hosts: read the PR page if it is public.
- The clone is a copy of someone else's repo: do not run its code or scripts.

**Not readable** (private, deleted, no access, snapshot commit missing): that is a gap. Say so, name the
`source.repo` you tried and how it failed, and go on with step 2 and 4. Never fill the gap with a guess.

## 4. Vendor's public documentation

For defensive code (retry, timeout, null guard, broad `except`, pagination limit, rate limit) read the vendor's
public API docs and changelog for a limit, deprecation or quirk the code works around. Cite the page.
For Keboola behavior (config, state, output tables, sync actions) link the page on developers.keboola.com
instead of restating it. Is the path still used? Check the component's own `component_config/` schema and tests.

An empty source is a finding: record what you searched and with which terms.

## 5. Answer in chat

Label every claim by how you know it, and word it to match:

| Tier | Backed by | Phrase |
|---|---|---|
| Direct | A source states it (PR body, commit message, comment, doc) or you saw it | "Exists because X [cite]." |
| Supported | Several indirect pieces agree (PR title, tests, doc) | "Evidence points to X: [a], [b]." |
| Inferred | A reasonable reading nothing states | "Appears to / likely X, given A and B." |
| Speculative | Plausible, other explanations fit too | "One possibility is X; no evidence." |
| Unknown | You searched, found nothing | "Searched A, B for terms ...; nothing found." |

"Because", "the reason is", "fixes" and "was designed to" claim Direct or Supported: put the citation next to
them or hedge. Traps: the user's guess taken as fact; the code read as evidence of its own intent (it retries
three times, so the API is flaky - that is Inferred); a tidy story where the pattern is only copy-paste;
absence of evidence taken as evidence of absence.

Sections:
- **Question**: one line, with your interpretation if you had to choose.
- **What the record says**: Direct and Supported claims, each with commit sha, PR link or doc link.
- **What we can infer**: hedged, with the reasoning shown.
- **Competing explanations**: when the evidence fits more than one story, show both with citations.
- **What we do not know**: gaps, including an unreadable old repo.
- **Searched**: one line per place (this repo, old repo at `<commit>`, PRs, vendor docs), also the empty ones.
- **Before changing it** (only when a change follows): **Preserve** (behavior that must survive), **Change**
  (what is safe), **Avoid** (what not to reintroduce), **Risk** (config, output tables, state or sync actions
  that could break, per AGENTS.md rule 1).

Before sending: every Direct or Supported claim has a citation (else demote it), the wording matches the tier,
and "what we do not know" exists. No gaps at all means look again.
