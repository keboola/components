# Testing

Every component keeps its own toolchain. `tools/component` runs the right commands for a folder, so you never guess
them. Verify a change by running the real thing; add a test when the logic is hard to verify by running it.

## What runs where

| Check | Command | When |
|---|---|---|
| A component's own lint + tests | `tools/component verify <folder>` (or `--changed`) | every change to a component |
| Autofix (ruff on uv components) | `tools/component format --changed` | before every commit; the gate runs it |
| The commands a folder will run, and its test access | `tools/component info <folder>` | before you change anything in it ([test access](#test-access)) |
| Image builds | `tools/component build <folder>` | changes to `Dockerfile`, dependencies |
| Gate before a PR | `scripts/ship-gate.sh <worktree> '<verify>'` | every PR (rebase, format, AGENTS.md check, verify) |
| No internal markers in public content | `tools/public-check` (`--all` for the whole tree) | every change; the gate runs it |
| No secrets or personal data in recordings | `tools/component cassettes <folder>` (`--changed`, `--all`) | every change to cassettes, expected outputs or functional test input configs; the gate runs it |
| No home path with an OS user name in new recordings | `tools/component cassettes --changed` | every new or changed recording (record with `tools/component record`); files already on the base stay as they are |
| No secret in the added lines | `tools/component secrets --changed` | every change; the gate runs it ([below](#secret-scan-of-added-lines)) |
| Record VCR cases | `tools/component record <folder> [scaffolder args]` | new or changed recordings: runs the scaffolder in the folder's test image, so logs hold container paths; folders without a test stage are refused |
| Standards score | `tools/component audit <folder>` | upgrades ([standards](component-standards.md)) |
| In the platform | push the branch, then run a test configuration with `runtime.tag` = `tools/component test-tag` | behavior that depends on Keboola (state, storage, sync actions); the `test-image` workflow pushes the image |

## Test access

Before you change a component, answer: **how will this change be validated, and what access is missing?** Start
with the `tests:` line of `tools/component info <folder>`. It shows facts, not a verdict: whether `ci-<folder>`
exists (`unknown` when GitHub did not answer: find out, do not assume), how many of its secrets have a source in
1Password, and in how many test cases VCR cassettes are.

| What the folder has | What it validates |
|---|---|
| `ci-<folder>` with secrets | a signal that CI tests log in: check that the folder's `verify` (and the platform test of `test-image`) really exercises what you change. Secrets without a source in 1Password: remind the human (housekeeping, done when the component is released: `agents/playbooks/move-ci-secrets.md`); it does not block the change |
| VCR cassettes | the recorded calls. By default replay matches the URL, not the body or headers: a changed URL fails it, a changed body or header passes unchecked, unless the component's tests add matchers (check them; [VCR or a platform run](#vcr-or-a-platform-run)). A new or changed request needs a new recording, so credentials |
| No external system, or tests against a local emulator or container | `verify` is the test |
| An external system and none of the above | nothing live: see below |

When CI covers the change, the PR's own CI run is the validation, also in an autonomous session: nothing else to
do, the PR goes the normal way. The rest of this section is only for a change that nothing covers.

- **Autonomous session** (no 1Password): run what you can (`verify`, the platform test of `test-image` where the
  folder has one) and go on to the PR; missing test access never stops the change, so a support fix does not wait
  for a human. In the PR's section `After release` write what stays untested and why ("untested: no credentials
  for X"), and how a human tests it: record cassettes with credentials (`agents/playbooks/vcr-tests.md`), or run
  the branch image (`tools/component test-tag`) in a test project. In your report name the missing access and how
  a human can provide it (a credential in the vault, a `ci-<folder>` environment). The merge releases nothing; only
  a release a human asks for ships it, and its release summary shows the note to that human.
- **Interactive session:** with the human. The agent runs `tools/component secret-sources list <folder>` after the
  human unlocks 1Password, and reads what the items say: a guide, a linked shared account, a credential that may
  have expired. The human does what needs 1Password or the vendor: opens a linked item in another vault, gets or
  renews the credential, saves it and the notes the agent drafts in the [standard
  format](#where-ci-secrets-come-from-cisecret_sources) (`agents/playbooks/store-in-1password.md`; also for access
  the human hands over during other work, as soon as it works); recording uses it as `agents/playbooks/vcr-tests.md` says.
  Only the human may decide that it cannot be obtained; the agent drafts `Status: unobtainable (who, date, why)`
  for the folder's item, so the next agent reads it first (a human may revisit it). The change goes on only if the
  human wants it untested: the PR says "not tested" and how to test it (record cassettes with credentials, or run
  the image of the branch, `tools/component test-tag`, in a test project or in the customer's project with the
  customer's consent), and the human decides the merge.

## Public-content check

This repo is public, so a change must not add customer names, internal hostnames, stack names, chat channel IDs or
internal repository names. `tools/public-check` fails with `<path>:<line>: <category>` and never prints the match.
The marker list is secret and lives outside this repo; point `PUBLIC_CHECK_PATTERNS` at it. Without it the check
skips with a notice (so outside contributors are not blocked); CI sets `PUBLIC_CHECK_REQUIRED=true` to make a
missing list an error. Accepted exceptions go in `tools/public-check.allow` (`<path-glob> <category>`, no pattern text).
Exit codes: 0 clean or no patterns, 1 hits, 2 error (bad pattern file, git failure, `REQUIRED` without patterns).
PR titles, bodies and comments go to GitHub without passing through a file, so `tools/public-check --text -` scans
text from stdin: `scripts/ship-pr.sh` runs it on the title and body (repositories in `SHIP_PUBLIC_REPOS`), and the
Claude Code hook `.claude/hooks/public-text-check.py` runs it before a gh command sends text to a repository in
`SHIP_PUBLIC_REPOS` (`gh pr|issue create|edit|comment|review|merge|close`, `gh release create|edit`). The hook scans
the text flags, heredoc bodies and body files, not paths, and blocks when it cannot read the text (`--body-file -`
from a pipe, a missing file, a shell variable in the text, a gh call it cannot parse). It does not cover `gh api`;
the hook's docstring lists the other accepted gaps.

## Secret scan of added lines

`tools/component secrets --changed` scans only the lines a branch adds and prints `<path>:<line>: <category>`, never
the value. How strict it is depends on the file:

- **Data files outside `tests/`** (json, yaml, env, ...): every key or header value that is not a placeholder is a
  finding, the same rule as the cassette check.
- **Source code anywhere and test data** (py, php, js, md, ..., and any other file under `tests/`): only a value that
  looks real. A value that is shorter than 12 characters, made of words and short numbers (`password=password`,
  `secret-1`, `clientId`), a placeholder (`XXXXX-TOKEN`, `<token>`), names a dummy (`fake`, `example`, `mock`, ...),
  points at a local or reserved host (`mongomock://localhost`) or is base64 of such text is a test dummy, not a
  secret. In a URI only the password is judged; a Basic credential's password counts unless it is short, a
  placeholder or names itself (`clientSecret`). Code is also checked for quoted assignments (`password = "..."`,
  `'api_key' => '...'`).
- **Everywhere:** a PEM or PGP private key with a body, a JWT and the literal `#` values of the folder's
  `data/config.json`.
- **Not a secret:** the GitHub Actions permission `id-token: write` (or `none`) in a workflow file
  (`.github/workflows/*.yml`). It lets a job ask GitHub for an OIDC token; it is a permission level, not a token.
  Only that exact line is left out: another value, quotes, a comment after it or another file is still a finding.

A real-looking value is a finding even in a test: generate test keys at run time instead of committing them. The
cassette check keeps the strict rule for cassettes, expected outputs and functional test input configs. There is no
allowlist: a finding that is not a secret is a scanner bug, fixed in a kit PR. The scan's own tests:
`uvx pytest tools/tests` (CI runs them).

## How `verify` picks commands

`commands.verify` in the folder's `component.yml` wins. Otherwise, by profile:

| Profile | Detected by | verify |
|---|---|---|
| `python-uv` | `uv.lock` | in the component's image, as its old CI did, first match: the compose service `test` starts other services (a mock server, FTP; read by `docker compose config`) → `docker compose run --rm test` in its own compose project (`<folder>-verify`, so the cleanup never touches services a developer runs), then `docker compose down`; the Dockerfile has a `test` stage → build it, run the kit's `ruff check`, then run it without a command (its own `CMD`); `scripts/build_n_test.sh` → the kit's `ruff check`, then `docker run` the script in the built image; else the kit's `ruff check`, then `ty check` (only if its own CI runs it), pytest or unittest (`-t .` when `tests/__init__.py` exists) in the image through `uv run --no-sync`. The kit's `ruff check` runs when ruff is configured and locked in `uv.lock`: the image's ruff on the whole folder, mounted read-only, as the runner did before (a script or stage may lint only with flake8 or only `src/`; deleting its lint line cannot switch the lint off). verify fails unless the output shows at least one test that ran and was not skipped (pytest `N passed`, unittest `Ran N tests` + `OK`), also with `commands.verify`. Without a Dockerfile: the same steps with `uv run --frozen` on the runner. `format` runs ruff on the changed files only, on the runner |
| `python-docker` | compose service `test` | `docker compose build` then `docker compose run --rm test` (its `build_n_test.sh`) |
| `php-docker` | `composer.json` with a `ci` or `tests` script | `docker compose run --rm <app or dev> composer ci` |
| `generic-extractor-template` | `release: template` | every JSON file parses |
| `docker-only` | only a `Dockerfile` | `docker build` |
| `none` | nothing to run | skipped; add `commands.verify` |

### Test settings (`ci:` in `component.yml`)

Tests that reach a real database or API read their settings from environment variables. The public ones (host,
user, database, warehouse, API URL, the database version to test) live in the folder's `component.yml`, so a PR
shows them and any agent can run the tests the way CI does:

```yaml
ci:
  env:
    DB_HOST: "kebooladev.snowflakecomputing.com"
    DB_USER: "snowflake_writer"
  secrets:
    DB_PASSWORD: SNOWFLAKE_DB_PASSWORD   # the name the test reads: the secret's name in ci-<folder>
```

- `verify` exports `env` before it runs the tests, and copies each `secrets` source to the name the test reads.
  In the image (`python-uv`), `docker run -e <name>` passes each of these names into the container.
  A value already set (the `ci-<folder>` environment in CI, your shell locally) wins.
- **CI passes only the secrets the file names:** each one `secrets` points at and each key of `secret_sources`,
  under its own name. A secret the tests need under its own name gets an entry `NAME: NAME`. A new secret in
  `ci-<folder>` reaches no test until it is named here. The workflows look each name up on its own (at most 16 per
  folder, `tools/release secret-names <folder>` lists them): GitHub holds every run of a public repository that
  takes all secrets at once. The variables of `ci-<folder>` still all reach the tests.
- Secret values stay in the GitHub environment `ci-<folder>`; never put one in `component.yml`
  ([where they come from](#where-ci-secrets-come-from-cisecret_sources)). A folder with only
  public settings needs no environment.
- A change to `ci:` or `commands:` makes CI verify the folder again, although `component.yml` is otherwise metadata.

### Where CI secrets come from (`ci.secret_sources`)

The value of every CI secret lives in 1Password, in the vault `Component Factory CI` (ID
`aunaey3g5isrfynnjn77khwpa4`); the GitHub environment `ci-<folder>` holds a copy for the tests. The folder's
`component.yml` names the source of each secret:

```yaml
ci:
  secret_sources:        # the secret's name in ci-<folder> -> the 1Password reference of its value
    SNOWFLAKE_DB_PASSWORD: op://aunaey3g5isrfynnjn77khwpa4/<item id>/password   # test login
```

- **Reference by ID:** `op://<vault id>/<item id>/<field>` (in 1Password: the field's menu, "Copy Secret
  Reference", then replace the names of the vault and the item with their IDs). Titles change, IDs do not. Add a
  short comment that says what it is, without internal names. Two folders may point at the same field, each under
  its own secret name.
- **The items** (the standard format; what an agent looks for in [test access](#test-access)):
  - **Tag `component:<folder>`** on every item a folder uses or may use, also when no secret points at it. A folder
    is the key, not an app ID. `tools/component secret-sources list <folder>` shows all of a folder's items.
  - **One item per folder** for its CI secrets, a field per credential. Secrets go into concealed fields, never
    into notes.
  - **`ci:never`** on an item CI must never copy: an admin login that only renews other credentials, a token
    used only to record cassettes, a guide without a stored credential. It still belongs in this vault: without
    it nobody can record or renew again. `set` copies no field of it.
  - **Notes, in plain words:** `Used by:` (the folders; `Potentially used by:` while nobody has checked; whoever
    needs it checks), `How to get / renew` (also when nothing can be stored: "each developer uses their own
    account, created like this"; every copy outside GitHub; the access a person needs first), `Whom to ask` (a team
    or a group; a person may be named next to it, but people leave; also whoever gives the access a person needs:
    a shared admin login, a colleague with access to a restricted resource), `Created by` (who issued the
    credential and when, if known: while they are still in the company, they can tell what nobody wrote down),
    `Account / project`, `History` (date, what changed, why: a rotation, a new field), and
    `Status: unobtainable (who, date, why)` once a human decided that. Write them in Markdown, which 1Password
    renders: a bold label per part, a heading and numbered steps for `How to get / renew`, so a person can follow
    them in the app.
  - **A field nobody can fill yet gets a placeholder,** `REPLACE-WITH-<WHAT>` (e.g. `REPLACE-WITH-APPID`), when
    an agent prepares the item: an empty field may not show in the 1Password app, so there is nowhere to paste the
    value. The human overwrites it there, so the value never passes a shell. Whatever reads the field refuses the
    placeholder.
  - **One account for several folders:** the account as one item tagged for each folder. If it must stay in a
    vault that other teams use, tag it there and link it from an item in this vault: `list` and the tools look
    only here. Name a linked item by its title and its item ID (titles change), and by its vault when it is not
    this one.
  - **Credentials outside GitHub belong there too:** what a test configuration in a Keboola test project holds,
    what a developer needs in a local `.env` to test by hand, what recording needs. No `secret_sources` line
    points at them; the folder's tag finds them.
  - `op item edit --tags` replaces the whole tag list: read the tags first and pass all of them.
- **Renew a secret:** change the value in 1Password, then `tools/component secret-sources set <folder> [<SECRET>...]`
  (`agents/playbooks/set-ci-secret.md`; replacing a credential at its source: `agents/playbooks/rotate-credential.md`).
  It copies the value from 1Password into `ci-<folder>` of the repository it runs in, and prints only names. It
  writes nothing when the read fails or the value is empty. It refuses a reference into any other vault, an item
  without the tag `component:<folder>` (another folder's credentials; it lists the folder's items by tag and
  never opens any other), an item tagged `ci:never` and a name that is not upper case (the form
  GitHub stores). Needs
  `op` and `gh` signed in by a human.
- **A Keboola Storage token belongs to one folder:** named `CI <folder>`, with the least rights its test needs
  (the folder's components, the buckets it reads or writes; no bucket management). Never share a token between
  folders: a leaked one is then renewed in one place. Keep it as a field of the folder's item.
- **`backup`, `set`, `restore` and `list` run only with the tool as it is on `main`.** They compare
  `tools/secret_sources.py`, `tools/component` and `tools/cassette_check.py` with `main` (fetched just now) and
  stop on any difference: the checks above live in those files, and a branch that adds a folder's sources could
  change them too. From a clean checkout of `main`, `--from <branch>` reads the folder's `component.yml` from its
  branch.
- **Back up before `set`:** `tools/component secret-sources backup <folder>` saves the current secrets of
  `ci-<folder>`: a one-off job on a temporary branch encrypts them, the file lands in `.dev/secret-backups/`
  (git-ignored), and only the key in the vault opens it (the certificate it is encrypted for sits in the same item,
  so `backup` needs 1Password unlocked too). `tools/component secret-sources restore <folder>
  [<SECRET>...]` writes them back. Delete the file when the new values are proven.
- **`set` refuses without a backup that still holds the old value.** Next to each backup is a record of when
  every secret was last changed (names and times, no values). `set` goes ahead when nobody but this tool changed
  the secret since: so a second try after a mistake works, and a secret a colleague changed in the meantime is
  never lost. A secret that is not in GitHub yet needs no backup. `--no-backup` skips the check: a human's
  decision, never an agent's.
- **Prove a value before `set`:** `set` replaces the value in GitHub, and GitHub never gives the old one back. Check
  first that it is the credential the tests really use (for a token: run one job of the test configuration with
  it), and set one secret at a time.
- **Agents never read a value.** They run `tools/component secret-sources`, never `op` itself (denied in
  `.claude/settings.json`). `list` prints titles, IDs, tags, field labels and notes, never a field value; it
  withholds an item whose notes or labels look like a secret (best effort: the rule is still that notes hold none;
  a key followed by prose, "Token: see the item X", is a guide and is shown). This is a guardrail, not a
  guarantee: the human who unlocks 1Password stays responsible.
- **Is the move complete?** `tools/component secret-sources check <folder>` compares the secrets of `ci-<folder>`
  with the sources and names what is missing (`--vault` also checks the items in 1Password). The release warning
  only tells started from not started.
- **One person renews a folder at a time.** `set` stops when a secret changed in GitHub while it ran, but GitHub
  cannot write "only if unchanged", so two people at once can still lose a value.
- An OAuth refresh token is stored like any other value; its item notes say when it expires and how to authorize
  again.
- A backup is the baseline of one move or renewal: `restore` brings back what GitHub held before it began, not a
  value written in between, and only helps while the provider still accepts that value.
- A folder without `secret_sources` is not migrated yet. It moves when it is released, not before: do it as part
  of preparing the release ([release](release.md)); an autonomous author (no 1Password) leaves it for a human
  ([ADR-0006, addendum](adr/0006-ci-secrets-sources-in-1password.md)). When you add sources, add one for every secret of
  `ci-<folder>`. A secret counts as verified only after a test that really logs in with it passed; a replayed
  recording proves nothing about the credential.
- **Delete the old credentials** (items in other vaults, tokens and keys the folder no longer uses) when every
  secret has a source, the checks pass and a full CI run of the component passed with the values from 1Password.
  Keep one that another folder still uses.
- Moving a folder's secrets step by step: `agents/playbooks/move-ci-secrets.md`.
- Decision and rejected alternatives: [ADR-0006](adr/0006-ci-secrets-sources-in-1password.md).

## Writing tests

Three levels, in this order. Add a test only where running the component does not already prove the behavior.

1. **Functional (datadir) tests** are the main method. Each folder `tests/functional/<case>/` holds `source/data/`
   (`config.json`, `in/` tables and state) and `expected/data/out/` (tables, manifests, `state.json`). The runner
   points `KBC_DATADIR` at the case, runs the component and compares the output, as the template does. A case with
   `source/data/cassettes/` replays it and never records; a case without runs plain. Use fake
   credentials (`DUMMY_KEY`); never a real one.
2. **Unit tests** for logic that is hard to reach through a run: transformations, validation, parsing.
3. **VCR tests** (functional tests with recorded HTTP) for every component that calls an external API. A cassette
   replays the real answers in CI without credentials. Prefer it to a mock: a mock only repeats what you assumed.

What the cases must cover: every sync action (one that passes, one that fails for each that depends on a
selection), every run mode and load type, the missing-credential failure (exit code 1, `UserException`), the
zero-rows case, and for each extractable object its own response shape (objects that look alike can return
different shapes).

Unit tests and mocks:

- Assert behavior, not calls. A test that still passes when the code returns `None` (only `assert_called`,
  `is not None`, a constant restated, the fixture asserting itself) proves nothing; rewrite it or delete it.
- Build a mocked response from the vendor's published examples (all fields, nested objects and arrays), not from a
  few hand-picked fields. A thin mock hides the bugs of nested data until the first real run.
- A test that reads `component_config/` must skip when the file is absent: the test image copies only `src/`,
  `tests/` and `scripts/`. `verify` mounts the folder's `component_config/` and `README.md` read-only into the
  container (not in the compose branch), so these tests run in CI.
- Run the suite as `python -m pytest`: `unittest discover` cannot find parametrized pytest tests and reports
  "Ran 0 tests".

### VCR or a platform run

| Question | Use |
|---|---|
| Does the component handle the API's real answers (shape, paging, errors)? | VCR cassette, replayed in `verify` |
| Does a request change reach the API correctly? | re-record that one case against the live API |
| Does it work with the platform (state, storage, UI sync actions, OAuth)? | platform run with `runtime.tag` |

By default a cassette matches a request on method, scheme, host, port, path and query, not on body or headers
(a component's tests may add matchers, for example the body of a GraphQL call). After a change to what the component
sends (a body field, a header), the old cassette then still replays green. Re-record the failing
case and check for a `2xx` with real rows before you call the fix done.

Recording needs live credentials that a human holds in the component's `secrets.json` or `.env`, never committed.
**Only the scaffolder records** (`python -m keboola.datadirtest scaffold`); a hand-written or hand-edited cassette
drifts from the real API and gives a green test that proves nothing. Fix a stale recording by re-recording.
A failed case stores its Python traceback in `cassettes/logs.json`, with the paths of the machine that records it:
record with `tools/component record <folder>` (the scaffolder runs in the component's test image), so they are
container paths and not your home directory (`/home/<user>/`). A folder without a test stage records locally
with `uv run`.
The procedure, from no recordings to checked cassettes, is `agents/playbooks/vcr-tests.md`. Published reference:
https://github.com/keboola/datadirtest.

### PHP components: the recording proxy

PHP datadir tests run the component as a separate process, so no in-process VCR library can reach it. Instead a
proxy sits next to the test container: `keboola.vcr.proxy` ([python-vcr-tests](https://github.com/keboola/python-vcr-tests),
mitmproxy) records the HTTPS traffic and replays it offline, in the same cassette format and with the same
sanitizers as Python. The PHP side is [php-vcr-tests](https://github.com/keboola/php-vcr-tests): one trait that
starts and stops the cassette of each case. The component's `src/` and `Dockerfile` do not change
([ADR-0005](adr/0005-php-http-tests-recording-proxy.md)). Example folder: `components/ex-onedrive`.

| Piece | Where |
|---|---|
| Cassette of a case | `tests/datadir/<case>/source/data/cassettes/requests.json` |
| Cassette of a test method (no datadir cases) | `<test class dir>/cassettes/<Class>/<method>[@<data set>].json` |
| Secrets to redact, sanitizers, matching rules | `tests/vcr.json` (the proxy reads it; replaces `VCR_SANITIZERS`) |
| Hook | `use VcrDatadirTestTrait;` in the datadir test class (`keboola/php-vcr-tests`, dev dependency) |
| Hook for in-process tests | `use VcrTestCaseTrait;` in the test base class (php-vcr-tests 0.2+); example `components/wr-aws-s3` |
| Proxy and test services | `vcr` and `tests-vcr` in the folder's `docker-compose.yml` |
| CI | `.github/workflows/<folder>.yml`: pull requests replay offline; `live` and `record` only by hand |

Everything runs in the folder's Docker Compose stack: the component's own image (its PHP version and extensions)
and the proxy next to it. Python VCR records in-process, so it needs neither the proxy nor a trusted CA.

```bash
docker compose run --rm tests-vcr                    # replay: offline, no secrets (also what CI runs)
VCR_MODE=record docker compose run --rm tests-vcr    # record: credentials in the folder's git-ignored .env
```

**Record locally** when you hold the credentials: put them in the folder's `.env` (names in `.env.dist`), run record
mode, then `tools/component cassettes <folder>` and the `component-developer:vcr-cassette-validator` agent, then
commit. The proxy refuses to write a cassette that still holds a value of a `secret_env` variable. To redo one case,
delete its cassette and add `--filter 'testDatadir@<case>'` to the phpunit command.

**Record in CI** only when the credentials exist just as secrets of the GitHub environment `ci-<folder>` (copied
there during the migration, unreadable to anyone): run the folder's workflow with `mode: record`. It sanitizes inside
the job, fails if a secret value is still in `tests/`, and uploads only the cassettes as an artifact. Check them as
above before you commit.

**Not supported: recording a platform debug job.** The proxy is a second container, and a platform job runs only the
component image. A failed job cannot become a PHP regression test yet (Python components can: `record_debug_run`).

Test set-up that calls the API from the PHPUnit process (fixture uploads) runs outside any case and is not recorded:
make it read a committed snapshot in replay (ex-onedrive: `tests/fixtures/vcr-fixtures-catalog.json`). With
`VcrTestCaseTrait` the cassette wraps `setUp()` and `tearDown()`, so per-test set-up and clean-up are recorded too;
`$this->vcrSkipInReplay('reason')` keeps a test live-only.
The proxy does not freeze time: a request that carries today's date will not match on replay. `DefaultSanitizer`
keeps only three response headers: add the ones the client reads (`etag` for S3 multipart, `location` for async
polls) with `additional_safe_headers`. XML answers (AWS STS) need `BodyPatternSanitizer` (keboola.vcr 0.9+).

### Emulators instead of recordings

When the vendor ships an official emulator, run the tests against it in the folder's Docker Compose stack instead of
recording: no credentials, and set-up writes (fixture uploads) work too. Pin the emulator image to an exact version
and run CI on an internal network. Example: `components/ex-azure-storage-table` (Azurite for Azure Table storage,
service `tests`). Where the emulator differs from the real service, fix the test input or expected output and say
why in the PR; never change `src/` for it.

## Rules

- Tests that need live credentials or paid services stay out of `verify`. Use VCR cassettes
  (`agents/playbooks/vcr-tests.md`) or a platform run.
- Never weaken or skip a check to get green. A component that fails `verify` on `main` is reported to the human as a follow-up.
- No customer data in tests, cassettes or fixtures.
