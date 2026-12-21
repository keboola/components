---
name: move-ci-secrets
description: "Move existing secrets from CI to 1Password: a component folder's test credentials in its ci-<folder> environment, a test configuration or a local .env, found, identified, stored and proven. Use for \"move the CI secrets of X to 1Password\", and when preparing a release of X whose ci-X environment has no secret_sources. Needs a human who unlocks 1Password. For one new credential: store-in-1password; for replacing one: rotate-credential."
argument-hint: <folder>
---

# move-ci-secrets: one folder's CI secrets get their source in 1Password

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/` whose tests need credentials: in a GitHub
environment `ci-<folder>`, or only outside GitHub (a test configuration in a Keboola test project, a local `.env`).
The rules: `docs/testing.md`, "Where CI secrets come from"; the decision: ADR-0006. The team's private CI secrets
doc lists the test projects, the old vaults and whom to ask.

**When.** Before a release of the component, if its folder has a `ci-<folder>` environment and no
`ci.secret_sources` yet, or if its tests need credentials that no 1Password item of the folder holds. Not as a
campaign over all folders: a folder nobody releases is left alone. Only with a human who unlocks 1Password: an
autonomous release author skips the move and says in the PR that it waits (ADR-0006, addendum).

**Why.** Nobody knows which credential CI really uses, and `set` replaces it for good. So the move finds and
proves each credential first, stores it, and only then copies it back to CI and proves it live.

## Authorization

Only a human present in the session invokes it (it needs 1Password unlocked); an autonomous session never does.
Invoking this playbook **is** the human's request to: read secret *names*, token and job metadata and login history;
edit the folder's `component.yml` and `CHANGELOG.md`; back up the environment's secrets
(`tools/component secret-sources backup`: an encrypted file, nothing changes); open a draft PR.

It does **not** authorize, each needs the human's yes in this session: running `op` (agents are denied it; the human
lifts that for a batch and unlocks 1Password), creating or changing 1Password items, creating a token, running
`tools/component secret-sources set` or `restore`, building a new test environment (an account, a cloud resource),
deleting anything old. Never: print, log or store a secret value; run the component or its tests locally (live
tests run in CI, jobs in the platform; a local run of a live-test folder downloads the whole image and cannot
pass).

**Stop and ask the human** when a step would change something others use (a shared user, a shared token, a key
slot that is taken), when you cannot tell which credential a secret is, or when the way back after `set` is not
clear. A wrong guess here breaks other people's CI and cannot be undone from GitHub.

## 1. Find and identify

Read `agents/playbooks/credentials/find-credentials.md` now and follow it: every secret of `ci-<folder>`, every
credential outside GitHub, each tied to its system and proven, or handed to renewal.

Done when its three "Done when" hold, and every credential that cannot be proven is either renewed
(`agents/playbooks/credentials/renew-at-source.md`) or named as blocked.

## 2. Store

`store-in-1password` for the folder's credentials: one item per folder, a field per credential, the credentials
outside GitHub included. Old items stay untouched until step 4.

Done when every credential from step 1 is in the folder's item, `filled`.

## 3. Copy to CI and prove

`set-ci-secret <folder>` for the secrets of `ci-<folder>` (none when the folder has no environment). A credential
outside GitHub is proven by one job of its test configuration that ends with success, or by the manual test the
folder documents; its states are "in the item" and "proven by a job".

Done when every secret is `live verified` or `uploaded, not verified` with its blocker, and every credential outside
GitHub is "proven by a job" or named as not proven.

## 4. Finish

- The old credentials (items in other vaults, tokens and keys the folder no longer uses) can go when every secret
  has a source, the checks pass and the full CI run passed. Propose the list; the human deletes or says yes. Keep
  what another folder still uses.
- Update the folder's row or note in the team's private CI secrets doc with what you found, also when nothing
  was moved: what exists, what is gone, who owns it, what is still to do. Delete a note only when its folder has
  a complete row.
- Report: the state table, what was created (item, token with its rights), the credentials outside GitHub and
  where they are used, what is left (unused secrets, old credentials, copies outside GitHub).
- **Improve the playbooks in the same task** (a kit PR): a case that was not in
  `agents/playbooks/credentials/cases.md`, a step that was wrong or missing, a check that would have caught your
  mistake. The next folder starts from what you learned.
