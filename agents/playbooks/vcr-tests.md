---
name: vcr-tests
description: Take a Python component that calls an HTTP API from no recordings to committed, checked VCR cassettes - coverage matrix, tests/setup/configs.json, sanitizers, recording only through the keboola.datadirtest scaffolder, the cassette check and a judgment review. Also turns a failed platform debug job into a regression test, and points PHP components to the recording proxy. Use for "add VCR tests to X", "record cassettes for X", "regression test from this failed job".
argument-hint: <folder> [from-job <job-id>]
---

# vcr-tests: from no recordings to checked cassettes

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/`. `from-job <job-id>` builds a regression test from
a failed platform job instead (last section). Tiers and sub-agents: `agents/README.md`. What to test and why:
`docs/testing.md`.

**Why.** A cassette can be green and worthless: it leaked a secret, it holds a real person's data, or it recorded an
error (`401`, an empty answer) that the test then calls a pass. Nothing is red. So the work is split: the agent
prepares, a human with credentials records, the scaffolder is the only thing that writes a cassette, and a fresh
reader judges the result before it is committed.

## Authorization

Invoking this playbook **is** the human's request to: edit the component's tests, `component.py` (the sanitizer
list), `pyproject.toml` and `.gitignore`; run the scaffolder in `--no-record` mode and `tools/component` commands.

It does **not** authorize: recording (live calls) without credentials a human handed over; reading, printing or
copying `secrets.json` or `.env` (the scaffolder reads them itself); writing or editing a cassette, `logs.json` or
`expected/` by hand; a `version` change; committing a secret.

## 1. Frame

```bash
tools/component info <folder>
```

Work in `components/<folder>/` and in its own toolchain; run the commands below from there with `uv run`.

- No HTTP calls (a pure transformation or database component): stop. Datadir and unit tests are enough
  (`docs/testing.md`, *Writing tests*).
- Cassettes already exist (`tests/functional/*/source/data/cassettes/`): skip to step 8 and check them.
- A PHP component with datadir tests: follow `docs/testing.md`, *PHP components: the recording proxy*, instead of
  steps 2 to 7 (sanitizers go in `tests/vcr.json`, recording runs in the folder's compose stack). Steps 8 and 9 apply.
- Any other stack: stop and report.

## 2. Coverage matrix

Read `src/component.py` (the entry point and every sync action), `src/configuration.py` (required fields, `#`
secrets, modes), `component_config/` (dropdowns fed by sync actions, conditional fields) and the API client (every
endpoint, every response shape). Write down what to exercise:

- **Sync actions:** one passing case each; a failing case for each that needs a parent selection.
- **Run modes:** every mode and load type the configuration offers, not only the default. Edge cases the endpoints
  return: empty result, special characters, nulls, several pages. A writer: at least one case that writes rows.
- **Each extractable object** its own case. Objects that look alike can return different response shapes.
- **Failures:** missing credential, a malformed required field (empty string, wrong type, `base_url: "not-a-url"`),
  missing context for a dependent action, every API error the component handles on purpose (rate limit, not found).

Then read the code once more and ask which endpoint, mode or error branch has no case. A deliberate gap gets a line
in the PR description, with the reason.

## 3. `tests/setup/configs.json`

The scaffolder builds `tests/functional/` from this file (default path). Use the wrapped format, a zero-padded number
in every name (`01_`, `02_`) so the order is stable, and put likely-to-fail cases last: the scaffolder stops at the
first fatal error. The `description` says the intent, success or deliberate failure: step 8 judges the recording
against it.

```json
[
  {"name": "01_testConnection", "description": "valid credentials -> success",
   "config": {"action": "testConnection", "parameters": {"#api_key": "DUMMY_KEY"}}},
  {"name": "20_full_sync", "description": "full extraction of one resource -> non-empty tables, exit 0",
   "config": {"action": "run", "parameters": {"#api_key": "DUMMY_KEY", "resource_id": "<real id>"}}},
  {"name": "90_run_empty_key", "description": "empty key -> must fail, exit 1",
   "config": {"action": "run", "parameters": {"#api_key": "", "resource_id": "<real id>"}}}
]
```

- Credentials in this file are dummies. The real ones go in `secrets.json`, which the scaffolder deep-merges in at
  record time. OAuth: a dummy `authorization.oauth_api.credentials` here, the real one in `secrets.json`.
- Resource, table and base IDs and a public instance host are not secrets: use real ones so the recording hits real
  data. Ask the human for one you cannot infer.
- A missing credential only fails when the key is **not** in `secrets.json`; the merge would put it back and the
  case would run live and unbounded. Trigger the failure with an empty or wrong-type value that the merge cannot
  undo, and check in step 8 that the case really failed.
- Keep each recording small and committable: a narrow absolute date window and a small page size that still gives
  two or three pages. A filter the API silently ignores does not bound the pull; check the row count afterwards.
- A writer lists its input in `storage.input.tables[].destination`; put the CSVs in `tests/setup/input_files/` and the
  scaffolder copies them into each case.

## 4. Sanitizers

A sanitizer cleans what is written to the cassette. Add `VCR_SANITIZERS` at module level in `src/component.py` (the
scaffolder finds it) when the component authenticates, returns expiring URLs or handles personal data. A public API
with static answers and no secrets needs none; do not add one by reflex. API: https://github.com/keboola/datadirtest
(`keboola.vcr`).

```python
from keboola.vcr import BodyFieldSanitizer, DefaultSanitizer

VCR_SANITIZERS = [
    DefaultSanitizer(additional_sensitive_fields=["cursor", "session_id"]),  # first
    BodyFieldSanitizer(fields=["email", "fullName", "comment"], scrub_before_read=True),  # only if personal data
]
```

| Need | Sanitizer |
|---|---|
| Tokens, passwords, secrets in URLs, bodies, headers (first) | `DefaultSanitizer`; add each `#` field, cursor, session id |
| Expiring or signed URLs in responses (CDN, media) | `ResponseUrlSanitizer(dynamic_params=..., url_domains=...)` |
| Signed parameters in requests (`Signature`, `Expires`) | `QueryParamSanitizer(parameters=[...])` |
| Named fields in JSON bodies | `BodyFieldSanitizer(fields=[...])` |
| Exact known values, URL patterns, one-off logic | `TokenSanitizer`, `UrlPatternSanitizer`, `CallbackSanitizer` |

Rules that decide whether a recording is safe and still replays:

- A sanitizer by default changes only the cassette. While recording the component still gets the **real** answer, so
  personal data reaches the output tables and the committed `expected/` snapshot. `scrub_before_read=True` redacts
  before the component reads, so the output comes out clean. Tag a separate `BodyFieldSanitizer` with it, never
  `DefaultSanitizer` (it also strips response headers the component may need to page). It needs `keboola-vcr` 0.7 or
  newer in the lock.
- Tag only terminal personal data the component reads and writes out. Never tag a value it sends back to the API
  (a token, job id, cursor, locator): the next request would carry `REDACTED` and fail.
- Redact values, keep the structure. A sanitizer that drops keys or replaces a record can remove the field a branch
  of the component depends on, and replay then proves nothing about that branch.
- A public host is not a secret: keep it in `configs.json` and let it replay as recorded.

## 5. Runner and wiring

- A component scaffolded from the template already has the runner (`tests/test_functional.py`: one test per case,
  replay when the case has `source/data/cassettes/`, never records) and the `config.secrets.json` line in
  `.gitignore`. Check both and move on. A component scaffolded before that has the plain runner: copy the
  template's `tests/test_functional.py` over it (not `get_test_cases()`: it lists only cases with cassettes and
  would skip the plain ones). A component with moving date parameters adds a request matcher there.
- `pyproject.toml` dev group: `keboola.datadirtest>=2.3.0`; then `uv lock` and `uv sync`.
- `.gitignore` must contain `secrets.json`, `tests/functional/*/source/data/config.secrets.json` and
  `tests/functional/*/source/data/out/`. Input tables and input state in `source/data/in/` are fixtures: keep them
  tracked, never ignore them.
- The test image copies `tests/` (the template's Dockerfile does) and runs `python -m pytest`.
- `secrets.json`, for an authenticated API only, as a skeleton with placeholders that the human fills in:
  `{"parameters": {"#api_key": "<put the real key here>"}}`. Never write a real value.

## 6. Dry run and hand-over

Prove the preparation without a live call:

```bash
uv run python -m keboola.datadirtest scaffold --no-record
```

It creates the case folders from `configs.json` and records nothing. Delete `tests/functional/` again (it is
generated; do not commit a skeleton). Where recording credentials come from, and what the vault says about them:
`docs/testing.md`, "Test access" (in an interactive session look there with the human first; if the vault does
not hold them or does not say how to get them: `store-in-1password` after the first good recording). Without credentials, do not record: hand the human the exact recording command
(step 7) with the list of keys `secrets.json` needs, and say that nothing was recorded. The change itself still goes on
to its PR, marked untested, with this command as how a human records it (`docs/testing.md`, "Test access").

## 7. Record (a human with credentials, or you when handed them)

Flags of the scaffolder (`keboola.datadirtest` 2.3, `python -m keboola.datadirtest scaffold --help`):

| Flag | Meaning |
|---|---|
| `--secrets secrets.json` | real credentials, deep-merged at record time; any authenticated API |
| `--chain-state` | forward `out/state.json` to the next case (OAuth token refresh) |
| `--regenerate` | delete all cassettes and record everything again |
| `--freeze-time <ISO time>` | pin the clock for date-dependent cases |
| `--no-record` | folder structure only |
| `--definitions`, `--output`, `--component`, `--input-files` | non-standard paths (defaults match the template) |
| `--db-driver {oracledb,auto,none}` | database recording; `none` for HTTP-only components |

```bash
tools/component record <folder> --secrets secrets.json            # first recording
tools/component record <folder> --secrets secrets.json --regenerate   # after any fix
```

`tools/component record <folder> [scaffolder flags]` builds the folder's test image, runs the scaffolder in it as
your user (only `tests/` and, read-only, `secrets.json` are mounted) and returns the scaffolder's exit code; an
`--output` outside `tests/` is refused. A folder without an `AS test` stage in its Dockerfile is refused (exit 2);
there record locally with `uv run python -m keboola.datadirtest scaffold ...`, and if a failure case must be
recorded, first add a test stage (copy it from `templates/python-component/Dockerfile`, as its own change). Keep the
production stage last: a release without a `build.target` builds the last stage, and the production image must not
change.

A failure case saves its Python traceback in `logs.json`, with absolute paths of the machine that records it. In the
test image these are container paths (`/usr/local/...`, `src/...`), with the same Python and libraries as replay;
on your machine they would hold your home directory and OS user name (`/home/<user>/...`), and
`tools/component cassettes` fails on them in a new or changed file. Keep `secrets.json` in the folder: only that file
is mounted, so `--secrets` takes no other path.

A case that already has a cassette is skipped. To redo one case, delete its folder and run again. Never edit a
cassette, `logs.json`, `sync_action_result.json` or `expected/` by hand: fix the source (`configs.json`, a
sanitizer, the component) and record again. Then `uv run python -m pytest` must pass.

**After any scaffolder error or interruption, first delete the affected `tests/functional/<case>/` folders** (or
restore their `source/data/config.json` from `configs.json`), before anything else. The scaffolder writes the merged
real credentials into each case's `source/data/config.json` and puts the dummies back only after a successful
record; on an error the real values stay in the file.

**Do not `git add` or commit cassettes or anything under `tests/functional/` until step 8 returns PASS and
`tools/component cassettes <folder>` passes.**

## 8. Validate

```bash
tools/component cassettes <folder>
```

It fails on secrets (including the literal `#` values from the local `secrets.json`) and personal data it can match.
It also fails on an absolute home path with an OS user name (`local-path`), only in new or changed files: a
recording already on `main` is not flagged. Fix: delete the case folder and record it again with
`tools/component record` (step 7; an existing case is skipped), or fix the source of a path that is not in a
traceback; never edit the file.
It does not scan `source/` yet (a follow-up, #60, extends it), so also check by hand, without printing values, that
no `tests/functional/*/source/data/config.json` holds a real `#` value: each must equal the dummy from `configs.json`.
It cannot tell a real person from a made-up one, nor a failed recording from a good one. That is the judgment
review. Start a fresh read-only sub-agent at tier `standard` (or do it yourself in a separate, deliberate pass, not
right after recording): it opens the files and does not trust a grep. For each case, read the first interactions of
`requests.json` (URL, status, a slice of the body) and the header and first rows of each expected CSV.

- **Real people.** Names, emails, addresses, phone numbers, free text, internal ids in `expected/` and in response
  bodies. Obviously synthetic data (a public demo set) is fine; when you cannot tell, flag it. Fix: a
  `scrub_before_read` sanitizer, then re-record.
- **Intent.** Success cases: data calls returned `2xx` with real payloads (not `[]`, not `{"error": ...}`), exit
  code `0`, non-empty tables where extraction is the point. Failure cases: the failure they claim, a non-zero
  `expected_status.json` and an empty `expected/`; a failure case with data ran live. Sync actions: a sensible
  `sync_action_result.json`. A recording that is an error or empty is invalid: fix the account or the case, record
  again.
- **Leftovers.** Signed or expiring URL parameters (`Signature`, `Expires`, `_nc_*`), cookies, tokens in
  `requests.json`; `logs.json` frames that do not match the current code (re-record, never hand-edit); a case that
  pulled far more rows than intended.

The reviewer returns one line per case, `clean` or `PROBLEM: <what, file, status or field>`, and an overall PASS
or FAIL, and never fixes. Fix at the source, record again, and repeat steps 8 and 9 until PASS. A secret that
already reached a commit is a security incident, not a re-recording: report it, the history needs a human.

## 9. Verify and hand over

```bash
tools/component format --changed
tools/component verify <folder>
tools/component cassettes <folder>
```

All three must pass, and only now may cassettes and `tests/functional/` be staged.
Add a line under `## Unreleased` in the folder's `CHANGELOG.md`; `version` stays as it is. In
the PR description say how many cases were recorded, against which account type (never a customer name), what was
left uncovered and why, and that the cassettes passed the judgment review.

## From a failed platform job (`from-job <job-id>`)

For a bug that shows only on a real run. The platform's debug mode stores the job's data folder (`config.json`,
output tables, `state.json`) as a file in Storage tagged `debug`. A human downloads it with their own token (UI or
API) and gives you the path to `stage_output.zip`; you never receive or use a token, and you never run the job.

1. The component must record its HTTP calls in a debug run: `VCRRecorder.record_debug_run(...)` from `keboola.vcr` in
   `component.py`. Without it the zip holds no `vcr_debug_*.json`; add it in a separate PR first, and the human reruns
   the debug job.
2. Create the case `tests/functional/<name>/{source/data,expected/data/out/tables}` and copy in: the config (the
   platform replaces secrets with a bare `[hidden]`, which is not valid JSON: quote it and use a dummy value; an OAuth
   `#data` must stay a JSON-encoded string), the cassette as `source/data/cassettes/requests.json`, the output tables
   and manifests as `expected/data/out/tables/`.
3. If the output bucket is derived from the configuration id, set it explicitly in the case config so the manifests
   match. Add the case to `tests/setup/configs.json` with dummy credentials.
4. Run `uv run python -m pytest -k <name>`; the case must reproduce the failure before the fix and pass after it.
5. This case is real production data. Run steps 8 and 9 on it with full strictness, especially the personal-data
   review: a debug cassette passes only the sanitizers the component
   gave `record_debug_run`. Never commit the zip; keep it in a git-ignored path.
