---
name: set-ci-secret
description: "Copy a credential from 1Password into a folder's CI (ci-<folder>) and prove it live. Use for \"add secret sources to X\", \"CI of X should use this credential\", and after a credential's value changed in 1Password."
argument-hint: <folder> [<SECRET>...]
---

# set-ci-secret: a credential in 1Password becomes a CI secret

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/` with a GitHub environment `ci-<folder>`; the
secret names are optional (default: every secret with a source). Rules of `secret_sources`, `backup`, `set` and
`restore`: `docs/testing.md`, "Where CI secrets come from". Used on its own, and as a step of `move-ci-secrets` and
`rotate-credential`.

**Why.** `set` replaces the value in GitHub for good: GitHub never shows a secret or gives it back. So the value
is proven before `set`, the old one is backed up, and the new one is proven by a live run after.

**Start only with:** the credential in the folder's item in the vault (`store-in-1password`), and known to be the
credential the tests need: proven at its system (`move-ci-secrets`), issued for this purpose
(`rotate-credential`), or one the human just got and saw work. Without that, stop: a wrong value in CI breaks the
tests of everyone. No `ci-<folder>` environment: a human creates it first (`set` never creates one).

## Authorization

Invoking it **is** the request to edit the folder's `component.yml` and `CHANGELOG.md`, run `backup` and open a
draft PR. Each needs the human's yes in this session: `set`, `restore`, `--no-backup`. Never print, log or store a
value.

## 1. Sources

Add `ci.secret_sources` to the folder's `component.yml`: one line per secret of `ci-<folder>`, the reference by
vault and item ID, a short comment without internal names. Add the `CHANGELOG.md` line.

Done when every secret the tests read has a line, and `tools/component secret-sources check <folder>` names no
secret without a source.

## 2. Backup, prove, set

- **The tool must be the one on `main`.** `backup`, `set` and `restore` refuse to run when the tool differs from
  `main`. Run them from a clean checkout of `main` with `--from <branch>`; do it that way from the start when the
  branch was prepared by another agent or person: a tool rewritten on purpose would not check itself. Never pass
  `--changed-tool` (it is for testing the tool itself; a human decides it).
- **Back up:** `tools/component secret-sources backup <folder>`. It is the only way back.
- **Prove the value before `set`** where you can: a token by one job of the test configuration, started in the
  platform with the value from 1Password.
- Tell the human which GitHub values get replaced. Then `tools/component secret-sources set <folder> <SECRET>`, one
  secret at a time.

Done when every secret is `uploaded`, and each one was proven before or is named as not provable before `set`.

## 3. Live proof

- **CI secrets:** open the draft PR (`scripts/ship-pr.sh`; the local gate cannot pass for a live-test folder, say so
  in the PR). Its `verify (<folder>)` must pass.
- **Platform secrets** (only the platform test of `test-image` reads them, usually `KBC_STORAGE_TOKEN`):
  `test-image` builds only when the folder's code changes; a PR with only `component.yml` skips it. Push a
  throwaway branch with a one-line code comment in the folder, wait for its `test-image` run, then delete the
  branch.
- **A folder with its own workflow** (live or record mode) reads the environment too: run it.
- A failure after `set` means the environment holds a broken value. Put the old one back at once
  (`tools/component secret-sources restore <folder> <SECRET>`), then find out what was wrong.

Done when every secret is `live verified`, or `uploaded, not verified` with the blocker named (tests that already
fail for another reason), and `tools/component secret-sources check <folder> --vault` is in the PR.

## 4. Finish

- Delete the backup file when the full CI run passed; until then it is the way back. It holds what GitHub had
  before this run began, not a value written in between. A backup made before a credential was renewed at its
  source holds a value that no longer works: delete it too.
- The PR goes the normal way: draft, reviews, `scripts/ready-pr.sh`, merge after the approval.
- State per secret in the PR and the report: mapped, uploaded, live verified.
