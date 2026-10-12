---
name: review-component
description: Read-only health review of one whole component on the judgment items `tools/component audit` cannot measure - architecture, error handling, secrets and logging, configuration model, output and state, sync actions, test quality, user docs. Produces one report with path:line findings and, on request, one triage issue per finding group. Use for "review component X", "is X healthy", "pre-release review of X".
argument-hint: "<folder> [issues] [reviewer=standard]"
---

# review-component: whole-component health on judgment items

Arguments: `$ARGUMENTS`. `<folder>` is a folder under `components/`. `issues` also files the issues of step 4.
`reviewer` is the tier of the sub-agents (see `agents/README.md`).

**Why.** `agents/roles/reviewer.md` judges one diff. A component that never changed in a PR, or that was moved here
as it was, is never judged at all. This playbook reads the whole folder once and says what a maintainer should fix.
Whatever a script can decide stays in `tools/component audit` (the ratchet); this playbook never repeats it.

## Authorization

Read-only on code: no edits, commits or pushes, no job runs on the platform. Without `issues` it writes nothing
outside the chat. With `issues` it creates `triage` issues (step 4) and nothing else.

## 1. Prepare

```bash
tools/component info <folder>
tools/component audit <folder> --json
```

`info` names the stack and the real commands. Read `components/<folder>/component.yml` for the release model and the
component type (extractor, writer, application, processor): skip the dimensions that do not apply to it. The audit
result is the list of items you must **not** report again: release metadata, changelog, uv, ruff, ty, runtime
versions, tests and datadir tests present, non-empty schema, no legacy CI, and the schema checks that `audit` adds.
A failing audit item goes in the report as one line "audit: <keys>", nothing more.

Compare the live Developer Portal state when a finding depends on it (`kbagent dev-portal get --app <app-id>`): it wins
over the repo. Read-only again.

## 2. Read, by dimension

When your tool allows, start one read-only sub-agent per group at tier `<reviewer>`, all at once; otherwise go
through the groups in order. Each reads the real files, not a diff, and returns findings as
`path:line | what is wrong | scenario | severity (blocker, important, nice)`. A missing part the dimension expects
is a finding (point at the file that should hold it). No finding without a `path:line` you opened.

**A. Architecture and errors** (`src/`)
- Clients are built once, not per call or inside `run()`; `run()` delegates and stays readable.
- Every pagination or polling loop has an explicit stop (bounded wait that raises `UserException`).
- Collections are guarded before indexing; large data is streamed to disk, and one page or batch is capped in size,
  not parsed whole (memory limit of the container).
- User-fixable problems raise `UserException` with a plain message; no bare `Exception`, no silent `except`, no
  swallowed final retry error. Exhausted retries are caught too (`RequestException`, not only `HTTPError`).
- Every outbound HTTP call has an explicit timeout. Success and retry accept the documented range of codes, not the
  one seen once. Retry uses a library, not a hand-rolled sleep loop.
- The entry point logs a `UserException` as an error and exits 1, not a traceback.

**B. Secrets and logging**
- No real credential in tracked files, fixtures or cassettes (`git grep` for key, token, secret, password; read
  each hit). Secret keys use the `#` prefix and are never logged, echoed in errors or written to output or state.
- No `print`; INFO is progress, diagnostics are DEBUG. Do not report `logging.debug` as dead code: the component
  library switches the level in debug mode. Hand-written level setup is the finding.

**C. Configuration model** (`src/configuration.py` or its equivalent)
- Typed model, no raw dict or `Any` for structured data, no `.parameters.get` scattered around; `extra` is set on
  purpose; secret aliases match the schema key exactly; validators survive empty input.
- Every field is read and every option is honored. A toggle that is read but changes nothing is a silent bug.
- Required values fail fast; a default must not hide a missing value.

**D. Output and state** (extractors and writers)
- Columns and primary key are explicit and stable between runs (a narrow incremental window must not drop columns).
  Primary-key columns are not nullable. The incremental flag follows the load type and has a primary key.
- Destination table names are fixed, not generated. Nested payloads are flattened to columns; an incidental array
  may stay one JSON column. Internal envelope and paging keys are not output.
- Native column types are used where the source gives them; numeric precision stays within the backend maximum.
- Header matches the manifest `has_header`; CSV and manifest are written together; zero rows give an empty table
  or a skip, never a malformed table or a failure.
- State: a watermark is saved only after a successful write; the first run (empty state) works; keys are stable.
- Writers: results and checkpoint tables are written even when the job fails; progress is saved per batch;
  rejected records are captured, not dropped.

**E. Sync actions and form** (skip when there are none)
- Every `options.async.action` in a schema has an `@sync_action` and the reverse; select actions return
  `[{"label": ..., "value": ...}]`; list actions page through the whole catalogue.
- Actions are read-only. A failing probe raises `UserException`; only a genuinely empty result returns `[]`.
- Prefill and reload actions merge into the form values, not overwrite them.
- Every action is registered in the Developer Portal (live state, step 1).
- Form wording: titles and descriptions say what a user needs to decide; defaults are the safe, old behavior
  (`docs/config-ui.md` when present, else the published
  [configuration schema](https://developers.keboola.com/extend/component/ui-options/configuration-schema/) page).

**F. Tests and user docs**
- A test must fail when the code returns `None`: none asserts only a mock call, `is not None`, a restated constant
  or data it built itself. HTTP is covered by cassettes that record a real success (2xx with rows) and the claimed
  failures, not an empty or error response. Fixtures are committed (check `git check-ignore`) and hold no secrets.
- The test breadth matches the code: each endpoint, mode, data type and incremental path has a case, writers
  exercise the write path, sync actions have one test. Duplicated cases are parametrized.
- A test that reads `component_config/` skips where that folder is absent (the CI test image omits it).
- `README.md` and the form describe what the code does today: every option, output table and its columns, limits.

## 3. Report

One report in plain words, at most 60 lines: component, stack, audit score (from step 1, not re-scored). Then
findings grouped by theme, blockers first. Each: `path:line`, what is wrong, the realistic scenario, the fix in one
sentence, severity. Drop what you could not confirm by opening the cited line; list guesses under *Unverified*.
Never include secret values (write "a credential at path:line") or customer names. End with the total per severity.

## 4. Issues (only with `issues`)

One `triage` issue per finding group, not per finding; check for open duplicates first.

```bash
gh issue create --label triage --title "<folder>: <theme>" --body-file <file>
```

Body: the findings with `path:line` and scenario, why it matters to users of the component, one component only
(one component per PR). Do not label `backlog`: the architect assesses it. Report the issue URLs.
