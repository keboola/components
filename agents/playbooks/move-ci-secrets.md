---
name: move-ci-secrets
description: Move the CI secrets of one component folder to 1Password - find how each secret is really used, prove which credential it is against the system it logs in to, store it in the folder's item in the vault Component Factory CI, add ci.secret_sources, copy the values to GitHub with tools/component secret-sources set and prove each one live. Use for "move the CI secrets of X to 1Password", "add secret sources to X", "rotate the CI secret of X".
argument-hint: <folder>
---

# move-ci-secrets: one folder's CI secrets get their source in 1Password

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/` with a GitHub environment `ci-<folder>`. The
rules this playbook applies: `docs/testing.md`, "Where CI secrets come from"; the decision: ADR-0006. The team's
private CI secrets doc lists the test projects, the old vaults and whom to ask.

**Why.** GitHub never shows a secret, so nobody can compare a 1Password item with what CI uses. The old items are
named after neither the folder nor the secret, and some hold another credential than CI, or the right one in a form
the tests cannot read. `set` replaces the value in GitHub for good. So every value is proven twice: against the
system it logs in to before `set`, and by a live test after.

## Authorization

Invoking this playbook **is** the human's request to: read secret *names*, token and job metadata and login history;
edit the folder's `component.yml` and `CHANGELOG.md`; open a draft PR.

It does **not** authorize, each needs the human's yes in this session: running `op` (agents are denied it; the human
lifts that for a batch and unlocks 1Password), creating or changing 1Password items, creating a token, running
`tools/component secret-sources set`, deleting anything old. Never: print, log or store a secret value; run the
component or its tests locally (live tests run in CI, jobs in the platform; a local run of a live-test folder
downloads the whole image and cannot pass).

## 1. Inventory

- Names: `gh api repos/<repo>/environments/ci-<folder>/secrets --jq '.secrets[].name'`; variables the same way.
- For each secret, find who reads it: grep the folder (tests, `docker-compose.yml`, the old workflow kept in the
  folder), `ci:` in `component.yml`, the root workflows. Sort each into: **CI** (a test logs in with it in
  `verify`), **platform** (only the platform test of `test-image` and the release uses it, usually
  `KBC_STORAGE_TOKEN` with `KBC_TEST_PROJECT_CONFIGS`), **unused**.
- Note the form the reader needs: `getenv` straight into a client needs the raw value (a PEM key with its line
  breaks); a value put into a JSON template needs the escaped form. Never guess it.

Report an unused secret to the human; do not map or delete it on your own.

## 2. Which credential is it

Ask the system the secret logs in to, not the titles in 1Password:

| System | Where the truth is |
|---|---|
| Keboola Storage token | job history of the test configuration (the description of the token that ran it); the project's token list (rights, creator, dates; no values) |
| Snowflake user | `DESC USER` (key fingerprints, when each was set); `snowflake.account_usage.login_history` (who logs in, from where, with a key or a password, with success) |
| Other | its own audit log or key list; if there is none, say so and let the live test decide |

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

One item per folder in the vault `Component Factory CI`, a field per credential, tag `component:<folder>`. A
separate item only for something shared by nature (an admin login), with one tag per folder. Secrets go into
concealed fields, never notes. Notes: `Used by`, `How to renew` (with every copy outside GitHub), `Whom to ask`,
`Account / project`. Old items stay untouched until step 7.

## 5. Sources, then `set`

- Add `ci.secret_sources` to the folder's `component.yml`: one line per secret of `ci-<folder>`, the reference by
  vault and item ID, a short comment without internal names. Add the `CHANGELOG.md` line.
- Before `set`, prove the value where you can: a token by one job of the test configuration, started in the
  platform with the value from 1Password.
- Tell the human which GitHub values get replaced and that they cannot be restored. Then
  `tools/component secret-sources set <folder> <SECRET>`, one secret at a time.

## 6. Live proof

- **CI secrets:** open the draft PR (`scripts/ship-pr.sh`; the local gate cannot pass for a live-test folder, say so
  in the PR). Its `verify (<folder>)` must pass.
- **Platform secrets:** `test-image` builds only when the folder's code changes; a PR with only `component.yml`
  skips it. Push a throwaway branch with a one-line code comment in the folder, wait for its `test-image` run
  (image, platform test with the token from the environment), then delete the branch.
- A failure after `set` means the environment holds a broken value: fix it at once (the other form of the value,
  the reference), do not leave it for later.

State per secret in the PR and the report: mapped, uploaded, live verified.

## 7. Finish

- The old credentials (items in other vaults, tokens and keys the folder no longer uses) can go when every secret
  has a source, the checks pass and the full CI run passed. Propose the list; the human deletes or says yes. Keep
  what another folder still uses.
- The PR goes the normal way: draft, reviews, `scripts/ready-pr.sh`, merge after the approval.
- Report: the state table, what was created (item, token with its rights), what is left (unused secrets, old
  credentials, copies outside GitHub), and anything this playbook did not cover, so it can be fixed here.
