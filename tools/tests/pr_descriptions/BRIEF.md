<!-- The task the four generators got, word for word. `.scratch/` was the working folder of the session that
     wrote the check. To make a new set, give this text to an agent that has not seen tools/pr_description.py. -->

# Brief: blind test data for a pull request description check

You produce test data. Somebody else, who must never see your data before their work is done, writes a program
that checks pull request descriptions. Your data measures whether that program is reliable. You do not know how
the program works and you must not guess or look for it: do not read anything under `.scratch/` except this file,
and do not read `tools/`, `scripts/` or `.github/`.

## The rule being checked

Repository: `keboola/components` (this checkout). Read **only** the part "**2. The change owns its own effect.**"
of `docs/adr/0010-production-effect-change-states-release-owns.md` (and the Context above it if you want to know
why). In short: a pull request that changes a component has a section `After release` in its description, saying
what happens in production once the change is released. A check in CI reads the description and stops the merge
when the section is missing or empty. The check does not judge whether the text is true or good; a reviewer does.

## What you write

Pull request descriptions (the body text, as the GitHub API would return it), one per file, for this repository.
Base them on real changes so they read like real ones: use local git only (`git log origin/main`,
`git show --stat <commit>`, the files of the repo). Do not call GitHub.

Descriptions in this repository are written by many kinds of authors and tools, and you should write as each of
them really would, not in one uniform style: AI coding agents of several vendors that read the rule in the docs,
human colleagues (some careful, some in a hurry, some who never read the rule), a bot that opens PRs from support
tickets, a dependency-update bot, and review bots or people who edit a description after it was opened.

Write **45 descriptions**:

- **15 natural, with the section:** the author knew the rule and followed it, each in their own way.
- **10 natural, without it:** the author did not know the rule, forgot it, or thought it did not apply.
- **20 edge cases:** descriptions where a simple program is likely to get the answer wrong, in either direction:
  ones a person would accept but a program might reject, and ones a person would reject but a program might
  accept. Find these yourself. Think about how descriptions really get written, pasted, generated, templated and
  edited on GitHub, and about what Markdown and GitHub rendering do. Be inventive and be fair: every edge case
  must be something that can really happen, not nonsense.

## Labels

For each description decide what the rule's author would want the check to do at merge time:

- `pass`: a person who opens the PR on GitHub sees a section titled "After release" with some statement under it.
- `fail`: a person sees no such section, or sees it with nothing stated in it.
- `unclear`: the rule as written does not settle it and reasonable people would disagree. Use it honestly, not
  as an escape; say what the open question is.

Do not label by whether the statement is true, complete or well written.

## Output

Directory: the one given to you in the task (create it).

- `cases/001.md` ... `cases/045.md`: the description text and nothing else. No front matter, no label, no hint
  of the expected result in the file. Order them randomly: the number must not reveal the group or the label.
- `labels.tsv`: tab-separated, header `id	expected	group	author	note`; `id` like `001`; `expected` one of
  `pass`, `fail`, `unclear`; `group` one of `with`, `without`, `edge`; `author` the kind of author you imitated;
  `note` one line: what makes this case what it is.

## Your report back

Your final message is read by the person who must stay blind. It must contain **only**: the directory, the number
of cases per `expected` value, and "done". No example, no description of any case, no list of the edge-case ideas
you used, no advice about the check.
