# ADR-0006: Each CI secret names its source in 1Password

- **Status:** Accepted (by the repo owner in chat, 2026-11-24: asked "do you confirm ADR-0006 as Accepted?", he
  answered "ano")
- **Date:** 2026-11-19
- **Ticket / PR:** CFTL-892, keboola/components#289 (the tool, the playbook and this record), keboola/components#290
  (the first folder, `ex-db-snowflake`)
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
  holds a copy. Every CI secret has its value there, OAuth tokens too: a secret in a GitHub environment is a fixed
  value that CI reads and never writes back, so a token that worked only once could not work in CI at all. A
  refresh token in CI is a credential that expires (`ex-onedrive`: about every 90 days); the vault holds the same
  value as GitHub, and the item notes say when it expires and how to authorize again.
- A folder's `component.yml` maps each secret of `ci-<folder>` to the 1Password reference of its value:
  `ci.secret_sources`, `<SECRET>: op://<vault id>/<item id>/<field>`, by ID. Items and folders are many-to-many.
- Every item a folder uses carries the tag `component:<folder>`, also items no secret points at. The key is the
  folder, not the app ID. "The folder uses this item" and "this value may go to CI" are two things: an item that
  only renews other credentials (an admin login) also carries the tag `ci:never`, and `set` refuses every field
  of it.
- A Keboola Storage token is never shared: each folder has its own, named `CI <folder>`, with the least rights
  its test needs, stored as a field of the folder's item. Shared items stay for credentials that are shared by
  nature (an admin login that renews the others).
- Item notes start with `Used by:`, then `How to renew`, `Whom to ask` (a team or a group, not one person),
  `Account / project`.
- The folder's item also holds the credentials its tests need outside GitHub: those of a test configuration in a
  Keboola test project, or of manual tests. Nothing in the repository points at them; the tag does. (In 2026-11
  a component without any CI secret lost all three of its test environments: one was made by a colleague who had
  left, one sat in a deleted cloud account, and nothing said who could issue new credentials.)
- `tools/component secret-sources set <folder>` copies values from 1Password into `ci-<folder>` without printing
  them. It accepts only references into this vault (the vault ID is fixed in the tool) and only
  items tagged for that folder and not tagged `ci:never`, and never the key that opens the backups: a pull
  request cannot point it at another secret. Agents use it and never run `op` (denied in `.claude/settings.json`).
- These checks are code in the kit, and `set` is run on the folder's branch before its merge. So `backup`, `set`
  and `restore` refuse to run unless the tool's files equal the default branch, fetched at that moment; the
  folder's `component.yml` may come from its branch (`--from`). This stops a branch that changed the tool, by
  mistake or as a side effect. A tool rewritten on purpose would drop the check as well: a branch prepared by
  someone else is run from a clean checkout of `main`, and the person who unlocks 1Password looks at where the
  command runs.
- Before `set` replaces anything, `tools/component secret-sources backup <folder>` saves the environment's current
  secrets: a one-off job on a temporary branch encrypts them for a certificate, and `restore` writes them back
  with its private key. Both halves are fields of one item in the vault (the item is fixed in the tool, the
  certificate is not in the code): they change together, so a backup can always be opened, and renewing the pair
  needs no code change. GitHub never returns a value, so this is the only way back. The
  job is handed the environment's secrets one by one, by name; it never gets the whole `secrets` context, which
  also holds the repository's and the organization's.
- **What a backup promises:** it is the baseline of one move or one renewal: the values GitHub held before it
  began. `set` refuses to replace a secret unless the folder's backup still holds its value: nobody but the tool
  changed it since the backup (GitHub tells when a secret was last changed). So tries within one move reuse the
  backup, and `restore` brings back the baseline, not a value written in between. When the new values are proven,
  the backup file is deleted, and the next renewal starts with a new one. "Fresh" is not an age: an old backup of
  an untouched secret is good, a new one made before a colleague's change is not. `set` looks at the time twice,
  before it reads from 1Password and right before each write, and stops when it moved. GitHub has no "write only
  if unchanged", so a gap of a moment remains: **one person renews a folder at a time.** A restored value works
  only while its provider still accepts it. `--no-backup` skips the check when nothing can be lost (the old value is
  known to be dead); a human decides it, never an agent.
- Migration is progressive: a folder without `secret_sources` has not started; a folder with some must have one
  for every secret of its environment. A reference no secret uses is allowed.
  `tools/component secret-sources check <folder>` compares the names and says what is missing.
- **A folder moves when it is released, not before.** There is no migration of all folders: a day spent on a
  component nobody releases for five years returns nothing. Whoever prepares a release of a component whose
  folder has a `ci-<folder>` environment moves its secrets first (`agents/playbooks/move-ci-secrets.md`), so every
  released component has tidy credentials and its next release is easy.
  The release rules of `ci-ok` warn when a release PR of such a folder has not started the move (not one
  source); a warning, so an urgent release is never blocked. They cannot tell a started move from a complete one:
  that is what `check` is for.
- Each secret has a state: **mapped** (it has a source), **uploaded** (`set` copied the value), **live verified**
  (a test that logs in with it passed). Only the last one proves the value.
- The old credentials of a folder can be deleted when all of this holds: `secret-sources check` passes (every
  secret of `ci-<folder>` is mapped), every secret is live verified or named as unused (no test reads it, or
  its value is dead: an expired access token, a password the provider no longer accepts), and a full CI run of the component (build, tests, and its platform test where it has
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
  names check (`secret-sources check`) runs locally with the GitHub API; a scheduled run can follow.
- **Rely on the provider instead of a backup** (keep the old credential valid while the new one is tried): the
  better way where it exists, and the playbook asks for it (a second key slot, a second token). It does not help
  when the mistake is on our side while the old credential is still valid at its provider: the wrong credential
  picked, or the right one in a form the tests cannot read (both happened on the first folder). The backup covers
  exactly those. Neither covers a password changed at its provider: the old one is gone there, and restoring its
  bytes in GitHub restores nothing.
- **The backup certificate in the code:** a renewed key in the vault with the old certificate still in the code
  would make backups that look fine and cannot be opened, found out only at a restore. And every renewal would
  need a pull request.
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
- Secrets outside folders (release, repository level) are stored in the vault once, in items tagged `ci:repo`,
  and renewed by hand; no tool handles them ([release](../release.md#credentials)). Follow-up work: moving
  folders as they are released. A token that is valid only once would need CI to write the new one back: a new design, not a move.
- Credentials outside GitHub have no check: nothing compares a test configuration with the vault. The playbook
  asks for them by name (test configurations in a Keboola test project first).
- The tracer (`ex-db-snowflake`, 2026-11-19) showed that an old 1Password item can hold another credential than
  the one in GitHub, or the right one in a form the tests cannot read. A value is proven against the system it logs
  in to before `set`, and by a live test after.
- An item's fields are all or nothing for CI: a renewal-only credential must sit in its own item tagged `ci:never`,
  never as a field of the folder's CI item.

## Addendum 2026-12-11: an autonomous author does not move secrets

- **Status:** Accepted (by the repo owner, 2026-12-11: asked "do you accept this addendum as Accepted?", he
  answered "Ano, Accepted")
- **Ticket / PR:** CFTL-1166

**Context.** An autonomous session (the Component Factory Bot or any agent without a human) has no 1Password: an
agent never runs `op`, a human unlocks it. "Whoever prepares a release moves the secrets first" would stop such an
author at every release of a folder that has not moved, so a support fix would wait for a human.

**Decision.**
- An autonomous author of a release PR does not move the folder's CI secrets. The PR says that the move waits; the
  `ci-ok` warning says the same. A human moves them later: the next human release author, or a separate tidy-up.
  A human release author still moves them first, as above.
- No check fails a PR because a CI secret has no source in 1Password; at most it warns. A fix may need a new
  secret, and an author without 1Password cannot add its source. This holds for every future check too, also a
  score that may not drop: a drop caused only by a missing source is a warning.

**Considered and rejected.**
- **Give autonomous sessions 1Password:** an agent would read secret values (hard rule 4), and nobody would look at
  where the command runs.
- **The autonomous author stops and asks a human:** the support fix waits; the warning already exists so that an
  urgent release is never blocked.

**Consequences.** Released folders can stay without sources longer. The PR note and the warning keep it visible.
