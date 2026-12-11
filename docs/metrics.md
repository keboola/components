# Metrics: the repo's health over time

`tools/component metrics` measures today's state of the repo it runs in (its `components/`) and prints one data
point as flat JSON: one key per number. It takes about two minutes, most of it GitHub calls; no Docker, no test run.

**Run it on a full, fresh checkout of the default branch.** A shallow clone (`--depth`, the CI default) has no
history, so `unreleased_oldest_days` is `null` there; another branch measures that branch, not the repo.
The GitHub numbers need a `gh` logged in with read access to the repository's metadata, environments (variable
values and secret names) and Dependabot alerts.

**Aggregates only.** The output holds counts and averages, never a folder name or a usage number, so it may be
published anywhere. A test checks that every number is a count or an average. Where the points are collected and
charted is not part of this repo.

**Unknown is not zero.** A key is `null` when its source did not answer (`gh` missing, or a call failed three
times); the rest still counts.

## Key contract

Charts outside this repo read the keys, and a chart compares points across months. So:
- a new metric is a new key; older points simply do not have it, and its chart starts on the day it appears;
- a key never changes its meaning; a changed definition gets a new key, or a dated line under
  [Changes](#changes) when the change is small and the chart may jump once;
- a key is never renamed or removed while a chart reads it.

| Key | What it counts | How |
|---|---|---|
| `date`, `repo`, `commit`, `folders` | when (UTC), which repository and commit, how many component folders | git, `gh repo view` |
| `audit_avg_pct`, `audit_max` | average `tools/component audit` score in % of the maximum | % because a new audit check raises the maximum; `audit_max` shows when it did |
| `audit_pct_<band>` | folders per score band (`90-100`, `80-89`, `70-79`, `60-69`, `50-59`, `lt50`) | same audit |
| `tests_d0` .. `tests_d3` | folders per test confidence level (below); template folders are not counted; all levels are `null` when the platform test lookup fails (a D3 folder would land in a lower level) | static census of the test roots and the `ci-<folder>` environment |
| `tests_sufficient` | folders with sufficient tests: D2 or D3, or D1 with at least 10 tests | same |
| `folders_template` | `release: template` folders (no code, so no test level) | `component.yml` |
| `unreleased_folders`, `unreleased_lines` | folders with entries under `## Unreleased` in `CHANGELOG.md`, and how many entries | a line starting with `-` or `*` in that section |
| `unreleased_oldest_days` | age of the oldest such entry, in days | commit time of the line (`git blame`); a line not committed yet, or blame failing, counts as today |
| `old_python`, `old_php` | folders whose Dockerfile image is Python older than 3.9 or PHP older than 8.1 | first `python:X.Y`, `php:X[.Y]` or `base-phpXY` in the Dockerfile; `php:8` (8.0 or newer) and no version found are not counted; only `<folder>/Dockerfile`, not the Dockerfiles of apps in subfolders |
| `dependabot_prs_open`, `dependabot_prs_merged` | Dependabot pull requests open now, and merged ever | GitHub search |
| `dependabot_alerts_open_<severity>` | open Dependabot alerts by severity (`critical`, `high`, `medium`, `low`) | Dependabot alerts API |

Secret-scanning alerts are deliberately not read: their API returns the secret value.

## Test confidence levels

A folder gets the highest level it reaches.

| Level | The folder has | What it proves |
|---|---|---|
| D0 | no test | nothing |
| D1 | at least one test (unit or datadir) | the code does what its author thought |
| D2 | VCR cassettes (a `cassettes` directory with a file) | the code works with real API answers |
| D3 | a platform test: `ci-<folder>` has the variable `KBC_TEST_PROJECT_CONFIGS` and the secret `KBC_STORAGE_TOKEN` (what the `test-image` workflow needs to run it) | the component runs as a real job |

The census is static. Test roots are `tests/` and, in a multi-app folder, `components/<app>/tests/`. A test is a
Python `test_*` function (read with Python's parser, so a test inside a string does not count) or a PHP
`function test*` there, plus each datadir case: a directory with an `expected/` child. It does not
prove that `verify` runs them (running `verify` on every folder takes hours of Docker); it is a coarse measure of a
folder, not proof that its tests cover a given change. Only secret names are read, never a value.

`## Unreleased` counts every entry, also copy-only and repo-wide housekeeping lines; a changelog does not say which
entry came from a support ticket. Lines that came with the move into this repo carry the date of the move, because
the old history was not imported.

## Changes

- 2026-12-10: first point.
