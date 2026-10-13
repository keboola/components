# Testing

Every component keeps its own toolchain. `tools/component` runs the right commands for a folder, so you never guess
them. Verify a change by running the real thing; add a test when the logic is hard to verify by running it.

## What runs where

| Check | Command | When |
|---|---|---|
| A component's own lint + tests | `tools/component verify <folder>` (or `--changed`) | every change to a component |
| Autofix (ruff on uv components) | `tools/component format --changed` | before every commit; the gate runs it |
| The commands a folder will run | `tools/component info <folder>` | before you change anything in it |
| Image builds | `tools/component build <folder>` | changes to `Dockerfile`, dependencies |
| Gate before a PR | `scripts/ship-gate.sh <worktree> '<verify>'` | every PR (rebase, format, AGENTS.md check, verify) |
| No internal markers in public content | `tools/public-check` (`--all` for the whole tree) | every change; the gate runs it |
| No secrets or personal data in recordings | `tools/component cassettes <folder>` (`--changed`, `--all`) | every change to cassettes, expected outputs or functional test input configs; the gate runs it |
| No breaking schema change, no secret in the added lines | `tools/component compat --changed` | every change; the gate runs it. A deliberate break needs a line in `tools/compat.allow` naming the deciding issue |
| Standards score | `tools/component audit <folder>` | upgrades ([standards](component-standards.md)) |
| In the platform | push the branch, then run a test configuration with `runtime.tag` = `tools/component test-tag` | behavior that depends on Keboola (state, storage, sync actions); test images are planned |

## Public-content check

This repo is public, so a change must not add customer names, internal hostnames, stack names, chat channel IDs or
internal repository names. `tools/public-check` fails with `<path>:<line>: <category>` and never prints the match.
The marker list is secret and lives outside this repo; point `PUBLIC_CHECK_PATTERNS` at it. Without it the check
skips with a notice (so outside contributors are not blocked); CI sets `PUBLIC_CHECK_REQUIRED=true` to make a
missing list an error. Accepted exceptions go in `tools/public-check.allow` (`<path-glob> <category>`, no pattern text).
Exit codes: 0 clean or no patterns, 1 hits, 2 error (bad pattern file, git failure, `REQUIRED` without patterns).

## How `verify` picks commands

`commands.verify` in the folder's `component.yml` wins. Otherwise, by profile:

| Profile | Detected by | verify |
|---|---|---|
| `python-uv` | `uv.lock` | `uv sync --frozen`, then `uv run --frozen`: `ruff check`, `ty check` (only if its own CI runs it), pytest or unittest; `format` runs ruff on the changed files only |
| `python-docker` | compose service `test` | `docker compose build` then `docker compose run --rm test` (its `build_n_test.sh`) |
| `php-docker` | `composer.json` with a `ci` or `tests` script | `docker compose run --rm <app or dev> composer ci` |
| `generic-extractor-template` | `release: template` | every JSON file parses |
| `docker-only` | only a `Dockerfile` | `docker build` |
| `none` | nothing to run | skipped; add `commands.verify` |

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
  `tests/` and `scripts/`.
- Run the suite as `python -m pytest`: `unittest discover` cannot find parametrized pytest tests and reports
  "Ran 0 tests".

### VCR or a platform run

| Question | Use |
|---|---|
| Does the component handle the API's real answers (shape, paging, errors)? | VCR cassette, replayed in `verify` |
| Does a request change reach the API correctly? | re-record that one case against the live API |
| Does it work with the platform (state, storage, UI sync actions, OAuth)? | platform run with `runtime.tag` |

A cassette matches a request on method, scheme, host, port, path and query, not on body or headers. After a change
to what the component sends (a body field, a header), the old cassette still replays green. Re-record the failing
case and check for a `2xx` with real rows before you call the fix done.

Recording needs live credentials that a human holds in the component's `secrets.json` or `.env`, never committed.
**Only the scaffolder records** (`python -m keboola.datadirtest scaffold`); a hand-written or hand-edited cassette
drifts from the real API and gives a green test that proves nothing. Fix a stale recording by re-recording.
The procedure, from no recordings to checked cassettes, is `agents/playbooks/vcr-tests.md`. Published reference:
https://github.com/keboola/datadirtest.

## Rules

- Tests that need live credentials or paid services stay out of `verify`. Use VCR cassettes
  (`agents/playbooks/vcr-tests.md`) or a platform run.
- Never weaken or skip a check to get green. A component that fails `verify` on `main` gets a `triage` issue.
- No customer data in tests, cassettes or fixtures.
