# ADR-0006: Each CI secret names its source in 1Password

- **Status:** Proposed
- **Date:** 2026-11-19
- **Ticket / PR:** CFTL-892
- **Supersedes:** none

## Context

Tests that reach a real database or API take their secrets from the GitHub environment `ci-<folder>` (50
environments with 141 secrets in the two monorepos, counted on 2026-11-18). GitHub never shows a value, so the
environment cannot be the source of truth. The values came from 1Password items whose names match neither the
folders nor the secret names: to renew a secret, a human searched and guessed. Nothing said how a credential is
renewed or whom to ask.

Forces:

- One account serves several folders under different secret names (a Snowflake password is `SNOWFLAKE_DB_PASSWORD`,
  `SNOWFLAKE_PASSWORD` or `DB_PASSWORD`).
- A folder needs several separate credentials, and some are never a CI secret: an admin login used only to renew
  the test login.
- 20 of 400 folders serve more than one app; 7 of them have CI secrets, and only one splits its secrets by app.
- An agent must never see a secret value (hard rule 4).
- A CI job cannot list the secrets of one environment: it sees environment, repository and organization secrets
  merged, and a pull request from a fork sees none.

## Decision

- The source of truth for CI secret values is one 1Password vault, `Component Factory CI`. The GitHub environment
  holds a copy.
- A folder's `component.yml` maps each secret of `ci-<folder>` to the 1Password reference of its value:
  `ci.secret_sources`, `<SECRET>: op://<vault id>/<item id>/<field>`, by ID. Items and folders are many-to-many.
- Every item a folder uses carries the tag `component:<folder>`, also items no secret points at. The key is the
  folder, not the app ID.
- A Keboola Storage token is never shared: each folder has its own, named `CI <folder>`, with the least rights
  its test needs, stored as a field of the folder's item. Shared items stay for credentials that are shared by
  nature (an admin login that renews the others).
- Item notes start with `Used by:`, then `How to renew`, `Whom to ask`, `Account / project`.
- `tools/component secret-sources set <folder>` copies values from 1Password into `ci-<folder>` without printing
  them. It accepts only references into this vault (the vault ID is fixed in the tool) and only
  items tagged for that folder, and never the key that opens the backups: a pull request cannot point it at
  another secret. Agents use it and never run `op` (denied in `.claude/settings.json`).
- Before `set` replaces anything, `tools/component secret-sources backup <folder>` saves the environment's current
  secrets: a one-off job on a temporary branch encrypts them for a certificate fixed in the tool, and `restore`
  writes them back with the key from the vault. GitHub never returns a value, so this is the only way back.
  `set` refuses to replace a secret unless the folder's backup still holds its value: nobody but the tool changed
  it since the backup (GitHub tells when a secret was last changed). "Fresh" is not an age: an old backup of an
  untouched secret is good, a new one made before a colleague's change is not.
- Migration is progressive: a folder without `secret_sources` is not migrated; a folder with some must have one for
  every secret of its environment. A reference no secret uses is allowed.
- **A folder moves when it is released, not before.** There is no migration of all folders: a day spent on a
  component nobody releases for five years returns nothing. Whoever prepares a release of a component whose
  folder has a `ci-<folder>` environment moves its secrets first (`agents/playbooks/move-ci-secrets.md`), so every
  released component has tidy credentials and its next release is easy.
  The release rules of `ci-ok` warn when a release PR skips it; a warning, so an urgent release is never blocked.
- A secret counts as verified only after a test that logs in with it passed.
- The old credentials of a folder can be deleted when all of this holds: every secret of `ci-<folder>` has a
  source, the checks pass, and a full CI run of the component (build, tests, and its platform test where it has
  one) passed with the values from 1Password. "Old" means the items in other vaults and the tokens, keys or
  passwords the folder no longer uses. One that another folder still uses stays until that folder has moved too.

Details for daily use: [testing](../testing.md#where-ci-secrets-come-from-cisecret_sources).

## Considered and rejected

- **One item per component, found by convention** (field label = secret name, no reference in the repo): breaks on
  shared accounts with different secret names per folder, and forces copies of one password into several items.
- **Reference by vault and item title:** readable, but a renamed item silently breaks the reference.
- **App ID as the key:** secrets belong to `ci-<folder>` and tests run per folder; a folder with three apps would
  need three tags that always go together. One folder of 50 would gain something.
- **Convention only in the private repository:** vault name and item IDs are useless without 1Password access, and
  the tool that uses them lives in this kit.
- **A check in every pull request:** the job cannot tell which secrets belong to the environment (see Context). The
  names check runs locally with the GitHub API; a scheduled run can follow.
- **A permanent backup workflow:** it would live in the shared CI repository with a caller in each monorepo (three
  pull requests), and leave a standing "export the secrets" button. A temporary branch that the tool creates and
  deletes needs one kit change, works in both monorepos and adds no new ability: whoever can push a branch can
  already run a job in an environment.
- **Migrating all 50 folders now:** most of them will not be touched for years, and each one needs its own
  detective work (the first took most of a day). The cost comes when a release is due anyway.
- **CI reads 1Password directly** (service account, no copies in GitHub): the right end state, but it changes every
  test job. Deferred until the sources are complete.

## Consequences

- Renewing a secret is two steps anyone can follow: change it in 1Password, run `set`.
- Vault and item IDs are visible in the repository. They are not secrets; comments next to them must not carry
  internal names.
- The deny rule is a guardrail: an agent inside a session a human unlocked could still reach 1Password through
  other programs. The human who unlocks it stays responsible.
- Follow-up work: the names check and the vault check (`secret-sources check`), sources for secrets outside folders
  (release, repository level), and filling the vault folder by folder.
- The tracer (`ex-db-snowflake`, 2026-11-19) showed that an old 1Password item can hold another credential than
  the one in GitHub, or the right one in a form the tests cannot read. A value is proven against the system it logs
  in to before `set`, and by a live test after.
- OAuth refresh tokens that change on use go stale in 1Password; their item notes must say how to authorize again.
