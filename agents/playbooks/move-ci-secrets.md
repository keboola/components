---
name: move-ci-secrets
description: Move the test credentials of one component folder to 1Password, CI secrets and those kept outside GitHub (a test configuration in a Keboola test project, a local .env) - find how each secret is really used, prove which credential it is against the system it logs in to, store it in the folder's item in the vault Component Factory CI, add ci.secret_sources, copy the values to GitHub with tools/component secret-sources set and prove each one live. Do it when a release of the component is prepared, not for folders nobody touches. Use for "move the CI secrets of X to 1Password", "add secret sources to X", "rotate the CI secret of X", and before "release X" when X has a ci-X environment without secret_sources. Only with a human who unlocks 1Password; an autonomous session never runs it.
argument-hint: <folder>
---

# move-ci-secrets: one folder's CI secrets get their source in 1Password

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/` whose tests need credentials: in a GitHub
environment `ci-<folder>`, or only outside GitHub (a test configuration in a Keboola test project, a local `.env`). The
rules this playbook applies: `docs/testing.md`, "Where CI secrets come from"; the decision: ADR-0006. The team's
private CI secrets doc lists the test projects, the old vaults and whom to ask.

**When.** Before a release of the component, if its folder has a `ci-<folder>` environment and no
`ci.secret_sources` yet, or if its tests need credentials that no 1Password item of the folder holds; and whenever
one of its credentials has to be renewed. Not as a campaign over all folders:
a folder nobody releases is left alone. Only with a human who unlocks 1Password: an autonomous release author
skips the move and says in the PR that it waits (ADR-0006, addendum).

**Why.** GitHub never shows a secret, so nobody can compare a 1Password item with what CI uses. The old items are
named after neither the folder nor the secret, and some hold another credential than CI, or the right one in a form
the tests cannot read. `set` replaces the value in GitHub for good. So every value is proven twice: against the
system it logs in to before `set`, and by a live test after.

## Authorization

Only a human present in the session invokes it (it needs 1Password unlocked); an autonomous session never does.
Invoking this playbook **is** the human's request to: read secret *names*, token and job metadata and login history;
edit the folder's `component.yml` and `CHANGELOG.md`; back up the environment's secrets
(`tools/component secret-sources backup`: an encrypted file, nothing changes); open a draft PR.

It does **not** authorize, each needs the human's yes in this session: running `op` (agents are denied it; the human
lifts that for a batch and unlocks 1Password), creating or changing 1Password items, creating a token, running
`tools/component secret-sources set` or `restore`, building a new test environment (an account, a cloud resource),
deleting anything old. Never: print, log or store a secret value; run the
component or its tests locally (live tests run in CI, jobs in the platform; a local run of a live-test folder
downloads the whole image and cannot pass).

## 1. Inventory

- Names: `gh api repos/<repo>/environments/ci-<folder>/secrets --jq '.secrets[].name'`; variables the same way.
  A 404 means the folder has no environment and no CI secret: skip to "Credentials outside GitHub" below; steps 5
  and 6 then have no `secret_sources`, no `set` and no backup. The archived source repository of the folder (its
  old workflow names it) can still tell whether a platform test ever ran: look at the names of its secrets and
  at `KBC_TEST_PROJECT_CONFIGS` in the old workflow; empty means none did. Secrets named in the old workflow kept in the folder
  (`.github/workflows/`) were the old repository's own (Docker Hub, Developer Portal): they are not this folder's.
- For each secret, find who reads it: grep the folder (tests, `docker-compose.yml`, the old workflow kept in the
  folder), `ci:` in `component.yml`, the root workflows. Sort each into: **CI** (a test logs in with it in
  `verify`), **platform** (only the platform test of `test-image` and the release uses it, usually
  `KBC_STORAGE_TOKEN` with `KBC_TEST_PROJECT_CONFIGS`), **unused**.
- Note the form the reader needs: `getenv` straight into a client needs the raw value (a PEM key with its line
  breaks); a value put into a JSON template needs the escaped form. Never guess it.

Report an unused secret to the human; do not map or delete it on your own.

**Credentials outside GitHub.** A folder without `ci-<folder>` can still depend on credentials, and those are the
ones that get lost: nothing lists them, and they die with the account of whoever made them. Look for them every
time, also when the folder has an environment:

- **Test configurations in a Keboola test project.** Ask which project and configurations the component is tested
  in (the team's private CI secrets doc, the README, the human); list the folder's configurations there
  (`kbagent --deny-writes config list --project <alias> --component-id <app id>`) and the names of their
  encrypted parameters (`#...`): each one is a credential of some external system. Read names only, never a
  value. A project that is not registered in kbagent needs the human (a login in the browser): ask, do not guess
  another project from its name. "No configurations found" means none only when `kbagent project list` shows that
  project as connected; otherwise it says nothing.
- The configuration model and schema of the component (`src/configuration.py`, `component_config/configSchema.json`):
  every `#...` parameter is a credential a test configuration can hold, and names the external system. Often the
  only evidence in the folder.
- The README and `docs/` of the folder ("to test, you need ..."), `.env.dist`, `tests/` fixtures with dummy values
  that stand for a real account, `deploy.sh` and scripts. `component_config/sample-config/` is a leftover of the
  component template in many folders: it is not evidence of this component's credentials.
- A component with several ways to log in (a token or a service principal, three storage backends) does not need
  a test account for each. Name them all in the report; which ones need a working test environment before the
  release is the human's decision (as a rule: what the release changes, and what the existing test uses).
- The team's private CI secrets doc and its per-folder notes (a table row per folder, some with a linked note
  of their own). In a session of this repository they are in the private instructions cache
  (`agents/README.md`, "Private instructions"). They hold names only (accounts, workspaces, projects, owners): no
  secret value and no customer data. Read them before you conclude that nothing is known. If your session still may not read it (the human's data rules, no
  access), do not guess: say so and ask the human, or hand that part to a session that may.
- For each one: which system, which account or workspace, whether it still works, who can issue a new one.

They go into the folder's item like CI secrets do (steps 2 to 4). There is no `ci.secret_sources` line for them,
because no GitHub secret holds them; the tag `component:<folder>` is how they are found. In the report, list them
apart from the CI secrets. Their proof is one job of the test configuration in the platform that ends with
success (or the manual test the folder documents); their states are "in the item" and "proven by a job".

**Nothing found, or nothing left.** If the folder has no environment, and no test configuration or test account
can be found or the ones found no longer work, there is nothing to move. Do not build a new test environment on
your own: evaluate one and propose it to the human. The proposal says:

- what the tests need from it (from the configuration model: which system, which resources, which rights), and
  the test configuration that will use it (in which Keboola test project, with test data only);
- where it can live: a team-owned account, a free tier, a vendor sandbox or trial, an account we already pay for;
- what it costs per month, and who owns it and pays for it (a team, not a person);
- how it is recreated and how its credentials are renewed;
- the risks: no customer data in it, ever; what breaks when the trial or free tier ends.

The same proposal fits one way to log in that has no test environment, in a folder that has others.

The human decides. Only after a yes: build it in a team-owned account, store its credentials in the folder's
item with the recreate and renew steps in `How to renew`, and name the owning team in `Whom to ask`. Then create
the test configuration with that credential and prove it by one job ("proven by a job" above); if you may not
write to the test project, hand that step to the human and report the environment as built, not verified. Example of
what worked: a cloud storage extractor had no credentials anywhere; it got a new storage account in a team-owned
cloud subscription, in a resource group of its own named after the folder, so it is easy to find and to delete.
The private CI secrets doc names the team's accounts; never copy their names into this repository.

## 2. Which credential is it

Ask the system the secret logs in to, not the titles in 1Password:

| System | Where the truth is |
|---|---|
| Keboola Storage token | job history of the test configuration (the description of the token that ran it); the project's token list (rights, creator, dates; no values) |
| Snowflake user | `DESC USER` (key fingerprints, when each was set); `snowflake.account_usage.login_history` (who logs in, from where, with a key or a password, with success) |
| Anything else | its own audit log, key list or "last used" data; if there is none, say so and let the live test decide |

Login history also tells who else uses the account: many cloud addresses are CI runners, a few fixed ones with the
same client are platform jobs, one steady client is a human or a service to find before anything is changed.
A secret may have copies outside GitHub (a key stored in a platform test configuration): list them.

## 3. The value

- **A Keboola Storage token:** create a new one for this folder, never reuse a shared one: named `CI <folder>`,
  access to the folder's components only, read or write only on the buckets the test configuration uses, no bucket
  management. The value goes from the creating command straight into the 1Password item.
- **Anything else:** find the candidate in the old vaults by title, then prove it without reading it: a key by its
  fingerprint (the item's key against the system's), a token by a verify call that prints only its id and
  description. If nothing matches, the credential is renewed at its source (a new key in a free slot, so the old
  one keeps working), never guessed.
- Pipe values, never print them: `op read --no-newline <ref> | <consumer>`; item JSON through `jq` that keeps only
  labels and types. An empty pipe is a failed unlock, not a result.

## 4. The item

Store every credential in the standard format: `docs/testing.md`, "Where CI secrets come from", "The items" (tags,
`ci:never`, notes, one account for several folders, links by title and item ID). A new item is created as in
`agents/playbooks/add-1password-item.md`, steps 2 to 4 (the command with placeholders, the human fills it). Old items
stay untouched until step 7.

## 5. Sources, then `set`

- Add `ci.secret_sources` to the folder's `component.yml`: one line per secret of `ci-<folder>`, the reference by
  vault and item ID, a short comment without internal names. Add the `CHANGELOG.md` line.
- Before `set`, prove the value where you can: a token by one job of the test configuration, started in the
  platform with the value from 1Password.
- **The tool must be the one on `main`.** The checks that keep a branch from pointing `set` at another secret
  (the vault, the folder's tag, the backup key) live in `tools/secret_sources.py` and `tools/component`, and a
  branch can change those too. `backup`, `set` and `restore` therefore refuse to run when these files differ
  from `main`. A folder's branch does not touch them, so it passes. If the tool refuses, do not pass
  `--changed-tool` (it exists only for testing a change of the tool itself, and a human decides it): run from a
  clean checkout of `main` with `--from <branch>`, which reads only the folder's `component.yml` from the branch.
  When the branch was prepared by another agent or person, run it that way from the start: a tool rewritten on
  purpose would not check itself.
- **Back up first:** `tools/component secret-sources backup <folder>`. A one-off job in the folder's environment
  encrypts its current secrets; the file lands in `.dev/secret-backups/` (git-ignored) and only the key in
  1Password opens it. It is the only way back: GitHub never returns a value. `set` refuses when no backup holds
  the value it would replace (someone changed the secret since: back up again). Never pass `--no-backup` on your
  own; ask the human and say what would be lost.
- Tell the human which GitHub values get replaced. Then `tools/component secret-sources set <folder> <SECRET>`,
  one secret at a time.

## 6. Live proof

- **CI secrets:** open the draft PR (`scripts/ship-pr.sh`; the local gate cannot pass for a live-test folder, say so
  in the PR). Its `verify (<folder>)` must pass.
- **Platform secrets:** `test-image` builds only when the folder's code changes; a PR with only `component.yml`
  skips it. Push a throwaway branch with a one-line code comment in the folder, wait for its `test-image` run
  (image, platform test with the token from the environment), then delete the branch.
- A failure after `set` means the environment holds a broken value. Put the old one back at once
  (`tools/component secret-sources restore <folder> <SECRET>`), then find out what was wrong; do not leave the
  environment broken while you look.

State per secret in the PR and the report: mapped, uploaded, live verified. Run
`tools/component secret-sources check <folder> --vault` and put its output into the PR: it is the proof that no
secret of the environment was left without a source.

## When the folder is different

This playbook was written from one folder (a Snowflake key pair and a Storage token). Other folders will not look
like it. What holds for every folder are the principles; the steps above are one way to follow them:

1. Know how a secret is used before you look for its value.
2. Identify a credential at the system it logs in to; a title or a valid login proves nothing about which one it is.
3. A value never reaches a screen, a log or a file.
4. Back up, then prove before `set`, one secret at a time; prove live after.
5. Renew at the source rather than guess; add next to the old credential, never replace it, until the new one is
   proven.
6. Least privilege, and nothing shared that does not have to be.

Cases to expect, none of them tried yet (when you meet one, add what worked to the table in a kit PR):

| Case | What changes |
|---|---|
| OAuth refresh token | an ordinary credential that expires: CI reads a fixed value and never writes one back, so the token in the environment is one that survives repeated use; store its value like any other, and write into the notes when it expires and how to authorize again. An OAuth **access** token (valid about an hour) in an environment is dead or unused: report it as unused |
| Cloud key (AWS access key, GCP service account JSON, Azure service principal) | the provider lists the keys by ID and last use: that is the identity check; create a second key instead of touching the first; scope it to the test resources |
| Database password on a test server | no fingerprint to compare: a new user or a new password proven by the live test; check who else logs in first |
| No audit log, no key list | say so; only the live test can decide, so plan for a quick way back |
| The account belongs to a vendor, a partner or a person outside the team | do not renew anything; ask the owner, write the owner into `Whom to ask` |
| The system behind a secret is gone (host does not resolve, account closed) | the secret is dead: report it, do not map it |
| A credential only in a test configuration of a Keboola test project (no GitHub secret at all) | the configuration is its only copy and nobody can read it back: issue a new credential at its system, store it in the folder's item, then put it into the configuration; write the project and configuration into `How to renew` |
| The test environment was made by a person who left, or lives in an account that was deleted | nothing to recover: evaluate and propose a new one ("Nothing found, or nothing left" above); build it only after the human's yes |
| The test environment is alive but belongs to another team (only our access or our credential is gone) | do not build a second one: ask its owner for access and a new credential, and write the owner and the access a person needs into the notes |
| A way to log in that never had a test environment | name it in the report; it does not block the release by itself. If the release changes it, propose a test environment for it the same way ("Nothing found, or nothing left" above) |
| Tests already fail for another reason | "live verified" cannot be reached: state "uploaded, not verified" and name the blocker |
| One account used by several folders | one shared item with a tag per folder; `set` for every folder in `Used by`; renew only with all of them in view |
| A folder with several apps | still one item and one tag for the folder; the token gets access to each of its apps |
| A folder with its own workflow (live or record mode) | that workflow reads the environment too: run it as part of the live proof |
| A folder in a repository that holds this kit as `public/` | run everything from that repository's root; its folder names stay out of this repository |

**Stop and ask the human** when a step would change something others use (a shared user, a shared token, a key
slot that is taken), when you cannot tell which credential a secret is, or when the way back after `set` is not
clear. A wrong guess here breaks other people's CI and cannot be undone from GitHub.

## 7. Finish

- The old credentials (items in other vaults, tokens and keys the folder no longer uses) can go when every secret
  has a source, the checks pass and the full CI run passed. Propose the list; the human deletes or says yes. Keep
  what another folder still uses.
- Delete the backup file when the full CI run passed; until then it is the way back. It is the baseline of this
  one move: `restore` brings back what GitHub held before you began, not a value you wrote in between. The next
  renewal makes its own backup. A backup made before a
  credential was renewed at its source holds a value that no longer works: delete it too.
- The PR goes the normal way: draft, reviews, `scripts/ready-pr.sh`, merge after the approval.
- Update the folder's row or note in the team's private CI secrets doc with what you found, also when nothing
  was moved: what exists, what is gone, who owns it, what is still to do. Delete a note only when its folder has
  a complete row.
- Report: the state table, what was created (item, token with its rights), the credentials outside GitHub and
  where they are used, what is left (unused secrets, old credentials, copies outside GitHub).
- **Improve this playbook in the same task** (a kit PR): a case that was not in the table, a step that was wrong
  or missing, a check that would have caught your mistake. The next folder starts from what you learned.
