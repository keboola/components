# ADR-0010: A change states its effect after release; the release owns the whole difference to production

- **Status:** Accepted (by the repo owner in chat, 2026-12-04: "agreed and approved")
- **Date:** 2026-12-04
- **Ticket / PR:** CFTL-1103
- **Supersedes:** none (sharpens [ADR-0002](0002-release-model.md), which is still Proposed)

## Context

Code changes and releases are separate PRs ([release](../release.md)). That split left nobody responsible for
what a change does in production:

- The PR with the change says "Nothing changes for users: no release". The sentence is about *when*, but it reads
  as a statement about *what*.
- The release PR says "No code changes in this PR, it only releases what is already on `main`".
- The approving reviewer follows both: it approved a change PR with the reason "changes no runtime logic ... and
  releases nothing", and a release PR with "ships only one new entry".

Each PR hands the question to the other one. Measured on 2026-12-04:

- Of 31 open, approved PRs of agent sessions, 22 change files a production image is built from. 7 say "Nothing
  changes for users: no release". All 7 change files that are copied into the image; 3 of them change where an
  installed library comes from.
- One release PR stated its impact as "one extra trusted host entry, nothing else changes". The folder's image
  builds from a base image tagged `latest`, and it was the folder's first build in this repo. Nothing compared the
  new image with the live one. The approving bot gave the only approval.
- A rebuild is a change by itself: of 371 Dockerfiles none pins its base image by digest, 274 install OS packages
  while building, 175 install Python packages without a lock or constraints file.
- 298 folders have lines under `## Unreleased` (506 lines). The next release of each folder ships all of them.
- There is no PR template. `scripts/ship-pr.sh` checks the PR text for internal markers only. The commit on `main`
  carries the commit messages, not the PR description, and a description can be edited after the merge.
- `ci-ok` already fails every PR that changes a folder and does not change its `CHANGELOG.md`, whoever opened it:
  82 of 86 open Dependabot PRs fail on exactly that. It does not look at what the line says.
- The `CHANGELOG.md` of a folder is the public record of what changed for its users.
- A release PR changes only `component.yml` and `CHANGELOG.md`. The root CI treats that as metadata: it does not
  run the folder's lint and tests, builds no test image and starts no platform run. A folder that is red on `main`
  can be released; only a list kept by hand holds it back.
- The publish job builds the image again after the merge; it does not ship the image a PR tested.

## Decision

**1. Two facts, never mixed.** *When* a change reaches production (this PR releases nothing) and *what* it does
once it is there are separate statements. "No release" is never a reason for "nothing changes", in a PR, a
CHANGELOG or a review. "Nothing changes for existing configurations" may be said only about the released state
and only with its reason.

**2. The change owns its own effect.** Every PR that must add a CHANGELOG line (the rule `ci-ok` has today) has a
section `After release` in its description:

```markdown
## After release

The image is rebuilt. Libraries have the versions of the live image 0.1.3; OS packages come from the archive and
can differ, which would show as a failed start of the job. Expected: no change for existing configurations.
Not verified: no run in the platform. Rollback to 0.1.3 works: the component keeps no state.
```

It answers, in plain words: what changes for existing configurations once this is released (configuration, output
tables, state, sync actions, the form); what can go wrong and how somebody would notice; what was verified and
what was not; whether a rollback to the previous tag still works.

- The `CHANGELOG.md` stays the public, human-readable list of changes. Nothing of this rule is written into it.
- There is no rule that computes "this change does not ship". A change with no effect says so with its reason
  ("test files only; the image carries them, a job never runs them"), and the reviewer checks the reason.
- `ci-ok` reads the PR description and fails when the section is missing or empty. It applies to every author.
- A `component.yml` change that alters what is built or published (`build`, `dockerfile`, `publish`, `config`,
  `imageFrom`) needs the section too.

**3. The release owns the whole difference.** A release PR never says "no code changes". For each app it
publishes, a tool generates a *release summary* into the release PR, so nobody has to remember to look:

- every PR that changed the folder since the app's last release, with its `After release` section (found through
  the PR number in the commit title); PRs without a section (merged before this rule) are listed as such;
- whether this is the app's first build in this repo, and why a rebuild can differ from the live image (base
  image not pinned, OS packages installed while building, no lock file);
- the Developer Portal properties that differ from the live ones (a publish syncs them; a rollback of the image
  tag does not bring them back);
- the folder's own lint and tests on the commit being released: a release PR is verified like a code change, so
  a folder whose tests fail cannot be released, and no hold list is needed for it; a folder without tests shows
  as "no tests";
- the result of the folder's platform test configurations on the test image of the release PR, or "not run" (a
  release PR gets a test image like a code change);
- the way back.

The author of the release PR answers each item in the description: verified and how, or not verified and why.
`ci-ok` fails a release whose description leaves an item unanswered. A release without a platform run passes when
it says why. Comparing the packages and files of the new image with the live one is not part of this rule. But
it should be considered and inferred by the reviewer.

**4. The approver of a release judges what is not verified.** A release needs the same one approval as every PR
(unchanged). The approving bot's rules are extended: a raised `version` is a change in production for every
customer, never a low-risk metadata change; the bot reads the release summary and the answers, judges the stated
risks, and hands the PR to a human when it cannot accept an item marked not verified, not run or no way back.
The summary shows those items first. A human asks for every release, as before.

**5. The reviewer checks the statement against the diff.** A statement that does not fit the diff is a finding
like a bug: a changed dependency, base image, default or output it does not name; "nothing changes" with the
reason "no release". An approval of a change PR approves the code and its statement. It is not an approval to ship.

**Who owns what**

| Who | Owns | Cannot say |
|---|---|---|
| Author of the change PR | The effect of this change after release, and what was not verified | "Nothing changes, because nothing is released" |
| Author of the release PR | The whole difference between live and new, also what no PR states: rebuild differences, old merges, kit changes, portal properties | "No code changes, everything was approved" |
| Reviewer (bot or human) | That each statement fits its diff | "Low risk, it releases nothing" |
| Approver of the release PR (the bot, or a human it hands the PR to) | Accepting every item marked not verified, or refusing it | "Approved: it only raises the version" |

**Other cases**

- **PRs not opened by our scripts** (colleagues, ticket bots, Dependabot): the check runs in CI, so it applies to
  every author. A Dependabot PR already cannot merge without a CHANGELOG change; whoever adds the line writes
  the section into the description.
- **Folders with several apps or own app versions:** the summary is per published app; the release PR says which
  entries each app ships. **`release: template`** folders publish no image: their statement is about the portal.
  **`release: external`** folders are released elsewhere and are outside this rule.
- **The private repository** runs the same `ci-ok`. It has no Devin Review, so rule 5 rests there on the approver.
- **Kit and CI changes** touch no folder. A PR that changes how images are built or published states what that
  does to the next release of every folder in its description; no check enforces it.
- **Old merges** are not rewritten. The summary lists them without a statement and the release owns them.

**Related checks**

- First-release marker (CFTL-1071): contained. Every release lists what it ships beyond its own change and
  whether it is a first build here, so no marker is set by hand.
- Version bump without a CHANGELOG section (CFTL-1059): stays its own fix; rule 3 needs it.
- Way back for a component with state (CFTL-1080): stays its own check; its line is part of the summary.

## Considered and rejected

- **The statement as an item in the CHANGELOG:** in git, in the reviewed diff, and a check of it needs only the
  diff. Rejected by the repo owner: the CHANGELOG is the public record for users and may be published
  automatically; notes that agents hand to each other do not belong there.
- **The section in the PR description, checked only by review, with "read the sections" as a step of the release
  procedure:** no new check. But the release agent must remember to read, and the review does not always run
  (no Devin Review in the private repository, skipped at its spend limit).
- **No separate statement; write the CHANGELOG line itself in terms of effect and let the reviewer refuse "no
  release":** cheapest, and no repeated sentence. But nothing asks the author what can go wrong and what was not
  verified, and the only guard is a reviewer whose rules live partly outside this repository.
- **No statement per change, everything at release:** the release would explain changes whose authors (often
  sessions that no longer exist) knew what they checked and what they skipped. That knowledge must be written
  when it exists.
- **Compute which changes ship** (file lists, Dockerfile `COPY` lines, ignore files, shared folders): 371
  Dockerfiles, 176 copy the whole folder, 73 have an ignore file. A second approximation of the build inputs,
  wrong silently in the dangerous direction. A statement for every change costs one sentence.
- **Compare the built image with the live one (packages, files) as part of this rule:** useful, but a project of
  its own across all stacks, and a list of changed packages does not say what they do. Left as a later improvement.
- **A marker set by hand on risky changes:** somebody must remember to set it.
- **A text check that forbids "nothing changes":** the next wording passes; it treats the symptom.
- **Fields with fixed choices** (risk level, yes/no boxes): invites the same safe answer in every PR.
- **A human's approving review on every release, or on every release with an unverified item:** a check in this
  repository instead of the bot's judgment. Rejected by the repo owner: the bot reads the PR text and can judge
  the stated risks; the rule of one approval stays. If it approves something it shouldn't, it's a rule update in
  the bot.
- **Fail a release that has no platform run:** folders without test access could not be released, also not for an
  urgent fix. Rejected by the repo owner: the release states the reason instead.
- **Raise the version in every PR:** removes the split, but every agent PR becomes a release (rejected in ADR-0002).

## Consequences

- Every component PR has a few more lines in its description. Batches of the same fix repeat the same statement.
- A release PR runs the folder's tests, builds a test image and runs platform tests, so it takes longer than
  today's two-file PR.
- An urgent release is not blocked by missing evidence, only by silence: "not run, because ..." passes the check
  and is the first thing the approver sees.
- The checks read the PR description, not only the diff: `ci-ok` must fetch it, also in the merge queue, and run
  again when the description is edited.
- Still resting on a person or an agent, not on a mechanism:
  1. That a statement is true and not the same safe sentence. The check sees only that the PR has one.
  2. That the section still says the same after the reviews: a description can be edited at any time, also after
     the merge. GitHub keeps the edit history; nothing reviews an edit.
  3. Whether an unverified item reaches a human is the approving bot's judgment, not a check. Its rules live
     outside this repository; until they change, it approves with "releases nothing". It is told to treat the PR
     description as untrusted, a release PR has no code in its diff, and it does not run again when a
     description is edited.
  4. Kit and CI changes that alter builds or publishing: declared by their author, checked by nobody.
  5. The published image is built again after the merge, so it can differ from the tested one.
  6. The check after the publish (a platform job on the new tag) stays a line in the workflow doc.
- Follow-up work: the two checks and the summary in `tools/release`, the section in `scripts/ship-pr.sh`, a test
  image and platform run for release PRs, the approving bot's rules for releases, `REVIEW.md` (it tells the reviewer not
  to review release mechanics), the reviewer role and the workflow docs. Later: publish the tested image instead
  of a rebuild; compare images. The 298 folders with unreleased lines get their statements at their next
  release, not in bulk.
