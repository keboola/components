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
| No secrets or personal data in recordings | `tools/component cassettes <folder>` (`--changed`, `--all`) | every change to cassettes or expected outputs; the gate runs it |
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

## Rules

- Tests that need live credentials or paid services stay out of `verify`. Use VCR cassettes
  (`component-developer:generate-vcr-tests`) or a platform run.
- Never weaken or skip a check to get green. A component that fails `verify` on `main` gets a `triage` issue.
- No customer data in tests, cassettes or fixtures.
