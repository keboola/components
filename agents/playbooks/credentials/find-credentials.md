# Find a folder's credentials and identify each one

A building block, not a skill: `move-ci-secrets` reads it, `rotate-credential` reads "Which credential is it".
Cases that do not look like the steps below: `agents/playbooks/credentials/cases.md`.

**Why.** GitHub never shows a secret, so nobody can compare a 1Password item with what CI uses. The old items are
named after neither the folder nor the secret, and some hold another credential than CI, or the right one in a form
the tests cannot read.

## Inventory

- Names: `gh api repos/<repo>/environments/ci-<folder>/secrets --jq '.secrets[].name'`; variables the same way.
  A 404 means the folder has no environment and no CI secret: skip to "Credentials outside GitHub" below; `set-ci-secret`
  then does not apply. The archived source repository of the folder (its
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

They go into the folder's item like CI secrets do (`store-in-1password`). There is no `ci.secret_sources` line for them,
because no GitHub secret holds them; the tag `component:<folder>` is how they are found. In the report, list them
apart from the CI secrets. Their proof is one job of the test configuration in the platform that ends with
success (or the manual test the folder documents); their states are "in the item" and "proven by a job".

If nothing is found, or nothing found still works: `agents/playbooks/credentials/cases.md`, "Nothing found, or
nothing left".

Done when every secret of `ci-<folder>` is sorted (CI, platform, unused) with the form its reader needs, and every
credential outside GitHub is listed with its system, account and whether it still works.

## Which credential is it

Ask the system the secret logs in to, not the titles in 1Password:

| System | Where the truth is |
|---|---|
| Keboola Storage token | job history of the test configuration (the description of the token that ran it); the project's token list (rights, creator, dates; no values) |
| Snowflake user | `DESC USER` (key fingerprints, when each was set); `snowflake.account_usage.login_history` (who logs in, from where, with a key or a password, with success) |
| Anything else | its own audit log, key list or "last used" data; if there is none, say so and let the live test decide |

Login history also tells who else uses the account: many cloud addresses are CI runners, a few fixed ones with the
same client are platform jobs, one steady client is a human or a service to find before anything is changed.
A secret may have copies outside GitHub (a key stored in a platform test configuration): list them.

Done when each credential is tied to an account at its system, or named as not identifiable.

## The value

- **A Keboola Storage token:** never reuse a shared one; issue a new one for this folder
  (`agents/playbooks/credentials/renew-at-source.md`).
- **Anything else:** find the candidate in the old vaults by title, then prove it without reading it: a key by its
  fingerprint (the item's key against the system's), a token by a verify call that prints only its id and
  description. If nothing matches, the credential is renewed at its source
  (`agents/playbooks/credentials/renew-at-source.md`), never guessed.
- Pipe values, never print them: `op read --no-newline <ref> | <consumer>`; item JSON through `jq` that keeps only
  labels and types. An empty pipe is a failed unlock, not a result.

Done when each credential has a value proven to be it (a fingerprint, a verify call), or is handed to
`agents/playbooks/credentials/renew-at-source.md`.
