# Blind baseline of the `After release` check

180 pull request descriptions with the verdict each one should get. They test `tools/pr_description.py`, the
check behind the `After release` rule ([ADR-0010](../../../docs/adr/0010-production-effect-change-states-release-owns.md)).
The test is `tools/tests/test_pr_description_baseline.py`.

## Why they exist

The check is a fixed program, but its input is text written by people and language models, in every shape they
come up with. Test data written by the author of the check only shows the shapes the author thought of. So this
data was written blind ([testing](../../../docs/testing.md#checks-on-text-written-by-a-language-model)):

1. Four agents, each on a different model, got only the rule of the ADR. The check did not exist yet. Each wrote
   45 descriptions (15 with the section, 10 without, 20 edge cases of their own invention) and, in a separate
   file, what the check should say: `pass`, `fail`, or `unclear` when the rule does not settle it.
2. The check was written from the rule alone, by an author who had not seen the data.
3. One set at a time: run, write down the counts, only then open the set and fix the check. Each fix was
   measured on the next set nobody had opened.
4. The last set (`set-4`) ran once, on the finished check, with no fix after it.

| Round | Set (model that wrote it) | Passed wrongly | Stopped wrongly | Fixed after the set was opened |
|---|---|---|---|---|
| 1 | `set-2` (Sonnet) | 0 of 20 | 1 of 19 | a heading with an emoji is accepted |
| 2 | `set-3` (Haiku) | 4 of 18 | 4 of 22 | struck-through text, a section inside collapsed `<details>`, `TODO`, `&nbsp;` in the heading |
| 3 | `set-1` (Opus) | 1 of 18 | 0 of 22 | quoted text is not a statement |
| 4 | `set-4` (Fable) | 0 of 18 | 3 of 25 | nothing: this is the result |

Only round 4 is a blind number. On the finished check, all four sets together: 73 of 74 descriptions without a
statement are stopped, 82 of 88 with one pass, and 16 of the 18 `unclear` ones are stopped.

## What the numbers do not say

- **One description passes that should not** (`set-3/018`): the section holds a leftover instruction sentence.
  No program tells an empty sentence from a statement. The repository has no PR template with visible guidance,
  and the reviewer reads the section against the diff.
- **Six good descriptions are stopped**, all for their form: the section inside a collapsed `<details>` block
  (three times, on purpose: the effect in production must be visible without a click), a two-word statement, the
  heading "After the release", a description that is raw HTML, a description pasted as one quote. Each gets a
  message that names the line to change.
- The labels were written by models and the edge cases are what models imagine. Real authors can still surprise
  the check.

## Files

- `set-N/cases/NNN.md`: one description, byte for byte (some have Windows line ends, one is empty).
- `set-N/labels.tsv`: what its writer expected, the kind of author imitated, and one line on why.
- `verdicts.tsv`: what the check says today. The test fails when any verdict changes.
- `BRIEF.md`: the task the generators got, to make a new set the same way.

## Changing the check

Run the test. If a verdict changed and the change is right, write the new verdicts
(`PR_DESCRIPTION_BASELINE=write uvx pytest tools/tests/test_pr_description_baseline.py`) and say in the PR which
cases changed and why. These sets are opened, so they no longer measure anything blind: a change of the rules
that goes beyond a bug fix needs a new set, written by another agent from the rule, run once before it is opened.
