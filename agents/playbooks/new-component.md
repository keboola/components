---
name: new-component
description: Take a new component from "we want one for system X" to a reviewed, unreleased component in components/. Researches the system's public API, writes the result as a spec the architect checks, scaffolds with `tools/component new`, builds through ship-task, reviews, and stops before any release. Use for "new extractor for X", "plan a writer for Y", "add a component for Z".
argument-hint: <system name> [ex|wr|app]
---

# new-component: from research to a reviewed component

Arguments: `$ARGUMENTS`. The first token is the system the component talks to; the optional second one is the type
(`ex` extractor, `wr` writer, `app` application). Tiers and sub-agents: `agents/README.md`.

**Why.** A build that starts coding from a scaffold meets its blockers late (credentials only an admin can mint),
narrows scope silently ("the high-value subset"), and writes API-shaped code that ignores how the platform runs
components. This playbook front-loads research, makes the scope a recorded decision, and reuses the repo's own
mechanisms for the rest: the spec, triage, `ship-task`, the gate, the reviewers and `tools/component audit`.
There is no separate build tracker: the spec in `.dev/tasks/<folder>/spec.md` and the ship plan are the state.

## Authorization

Invoking this playbook **is** the human's request to: research public documentation; write the spec; scaffold
and build through `ship-task` (its authorization applies to that part).

It does **not** authorize: creating the Developer Portal app (a human step, step 4); a `version` change in
`component.yml` (a release, step 7); live calls with a credential you were not handed; publishing anything.

## 1. Frame

- **Find out whether it exists.** `ls components | grep -i "<system>"`, open PRs (`gh pr list --search "<system>"`),
  and the public portal read `https://apps-api.keboola.com/apps/<vendor>.<id>` for both vendors. A component or an
  open PR for the system: stop and say where. A component of another team (`release: external`) is not yours.
- **Fix the identity** (a human confirms it; a wrong guess means a deleted app later):
  - vendor: `keboola` or `kds-team`. Never infer it from a sibling folder; the vendor fixes the app ID and the
    release credentials (`docs/release.md`).
  - app ID `<vendor>.<prefix>-<slug>` and folder `<prefix>-<slug>` (prefix `ex-`, `wr-`, `app-`;
    `docs/migration.md` has the rules). `tools/component new` refuses a clash.
  - type: extractor reads from the system, writer writes to it, application transforms.
- Python is the default stack (`docs/developing-python.md`). Another stack is a decision for the
  human, not a default.

## 2. Research the system

Research it yourself from the vendor's public documentation; ask the human only what the docs cannot answer.
Every fact carries its source URL; a fact without one is labelled an assumption. Read the vendor's OpenAPI or
Swagger file when there is one: endpoints, filters, field names, keys and date formats are public contract facts,
never "pending credentials".

Settle, in this order:

1. **Capability inventory.** The whole menu the system offers (extractor) or accepts (writer): every data family,
   object, endpoint or report type, with what it returns, how, and any quota or parameter quirk. Walk the full API
   reference, not the quickstart. You cannot offer a capability you never wrote down.
2. **API style and surface:** REST, SOAP, GraphQL, SQL, SDK; which one fits a component, and the API version
   policy (`docs/api-versions.md`).
3. **Auth** methods and the vendor's recommended one; whether credentials can be obtained **headlessly** or need
   an admin to register an app or mint tokens in the vendor's UI. Is a sandbox account available, and to whom?
4. **Pagination, rate limits, retry guidance, error model** (retryable vs fatal), bulk or async export.
5. **Fetch mode** (extractor): what the API can answer. "Changed since X" is `incremental_fetch`, "data for period
   X to Y" is `date_window`, neither is `full_fetch`. Name the parameter that proves it and the legal cursor fields
   (`docs/platform-basics.md`, extraction modes).
6. **Feasibility.** Anything that stops the build before code: no headless auth, no sandbox, per-account limits.
   Put it first in your summary to the human, not last. Only credential-dependent unknowns (live payloads, tenant
   values) count as blockers; contract facts do not.

A live call is optional and only with a credential the human handed you (sandbox, from `.env` or the component's
`data/config.json`, never committed); once it works, `store-in-1password` keeps it for the next person. Sample
payloads go into research only when sanitized.

## 3. Decide, then write the spec

**Sort every open question into three bins; only the last one goes to the human.**

- A platform or repo convention decides it: apply it and state it in one line so it can be overridden. Rows vs one
  configuration, `#` secrets, incremental state, test-connection action, errors, code structure
  (`docs/platform-basics.md`, `docs/developing-python.md`).
- The research answered it: do not ask.
- Only the human can decide it: **scope**, access, sequencing. Show the **whole** capability inventory with every
  sensible entry in scope by default, and let the human opt entries out, each with a reason. Never narrow to an MVP
  yourself: a silent cut becomes a follow-up build. Deferral is *order*, not exclusion; an excluded capability gets
  a row in the spec, not a code seam.

No human reachable: take full scope, record it as `Assumption (autonomous, proposal)`, and let the architect and
the reviewer see it.

**Write the spec** in the architect's template (`agents/roles/architect.md`, *Spec template*), so triage
can approve it unchanged. Where each part of the component goes:

- **Context:** system, source URLs, the ticket if there is one, ADRs.
- **Architecture fit:** folder, app ID, type, vendor; a new component touches no existing contract.
- **Scope:** the capability table (every inventory entry: In scope, or Excluded with the reason and who decided),
  the platform mapping, the configuration and UI shape.
- **Proposed approach:** auth and connection, pagination and limits, load type and fetch mode with the proof,
  state, output tables and keys, sync actions, code layout.
- **Done when:** observable results: tables produced, a bad credential gives a clear user error, a fresh
  configuration saves only what the user set.
- **Verify with:** `tools/component verify <folder>`, plus the real run that needs a credential (say who provides it).
- **Risk:** `security` when it handles credentials, `cost` for a paid API. **Size:** M, or L: split by capability
  family into parts of the spec, one component per PR.

The platform mapping in *Scope* names: source objects to output tables (or input tables to API writes); one
configuration or rows (what is one row); the `load_type` and `fetch_mode` pair, what `state.json` holds, and that a
full load with a filtered fetch gives a delta table on purpose; `#` secrets; sync actions; default bucket and table
names; native types. The configuration and UI shape follows `docs/config-ui.md`: for every field
say user-facing or internal, its default, and whether a new configuration saves it. A default hidden behind an
unset toggle must not land in a fresh configuration. Pick the widget per user-facing field and keep fetch mode
and load type as two pickers.

Plan the tests in the same place: one case per in-scope object and run mode, every sync action, the missing-
credential failure (exit code 1), and the zero-rows case (`docs/testing.md`). HTTP goes through
cassettes, not mocks.

**Check the spec before it is filed.** Start a fresh read-only sub-agent at tier `standard` with the spec text and
the docs `platform-basics.md`, `config-ui.md` and `developing-python.md`. It opens each doc and returns one line
per doc: `correct` or `corrected: <what the spec got wrong and the fix>`. Probe for: sequential rows by default,
per-row state, native types, scratch files outside the output folder, `#` secrets, `UserException` exit codes,
a fetch mode the API cannot answer. Default to flagging when unsure. Fold every correction back in. Without
sub-agents, do the pass yourself in a separate, deliberate read; do not rely on memory.

**Save it** to `.dev/tasks/<folder>/spec.md` in the main checkout, with the research (inventory, facts with URLs) in
`.dev/tasks/<folder>/research.md`, and run `agents/playbooks/triage.md` on it with `slug=<folder>`: the architect gives the verdict. Build
only on Build. A dry run stops here.

## 4. Human step: the Developer Portal app

The app does not exist until a human creates it (vendor credentials, TTY confirmation:
`docs/developer-portal.md`, *Register a new app*). The build does **not** wait for it: scaffolding and code
need no app. The first platform test image does, because images go to the app's repository.

Stop here and ask once, when the spec has the verdict Build or before the first platform test, whichever is first. Give the
human the command to run and nothing else:

```bash
kbagent dev-portal create --vendor <vendor>   # payload: id <prefix>-<slug>, name, type
```

The name must not contain the words `extractor` or `writer`. Never try to get around the confirmation. After it:
`kbagent dev-portal get --app <vendor>.<id>` must show the app. Portal-owned values (`encryption`,
`defaultBucket`, icon) are set **after** the first release, because that release overwrites synced properties
(`docs/developer-portal.md`, *Order for a new component*); until then say so and move on.

## 5. Build

Scaffold and build through `agents/playbooks/ship-task.md` on the spec; the first slice is the scaffold.

```bash
tools/component new <folder> --app <vendor>.<id> --type extractor|writer|application
tools/component verify <folder>
```

`new` copies the Python template, fills it and locks the dependencies; it refuses a folder or app ID that exists.
The scaffold must pass `verify` untouched. Then, slice by slice (one component per PR, a line under `## Unreleased`
in the folder's `CHANGELOG.md`, `version` stays `0.0.0`):

1. client and configuration model, with the test-connection action;
2. one capability family at a time: extraction or write, output tables, state, cassette tests;
3. `component_config/` (schema, descriptions, `uiOptions`) and the README, as the spec's UI shape says. Never commit
   an empty `{}` schema (`docs/developer-portal.md`, *Schemas*);
4. when a test project and a test image exist: a real run with `runtime.tag` from `tools/component test-tag`, then a
   **fresh configuration made in the UI from scratch**: read its saved parameters back. Nothing the user did not
   set or cannot see may be there, and every select stores the value, not the label. This is the only check that
   sees what a user's first configuration looks like. Without a project, say it was not done.

Secrets stay in `.env` or `data/config.json`, never committed; cassettes are sanitized. In an interactive
session, every credential the new component needs for its tests or recordings, and how to get it, goes into the
vault in the standard format with the human (`docs/testing.md`, "Test access"): a credential only in a local
`.env` dies with it. Autonomous: name in the report what is missing.

## 6. Review

When the slices are merged or the PR is ready, in a fresh session:

- `tools/component audit <folder>`: no item may fail on a new component (it starts at the target standard).
- `agents/playbooks/review-component.md` on the folder, and fix its blockers and important findings. A new
  component has no old behavior to protect, so judge it against the spec: every in-scope capability is built, every
  Excluded row is really absent, and the form says what the code does.
- `agents/playbooks/review-loop.md` on the PR until it converges.

What answers which question:

| Question | Answered by |
|---|---|
| Is the spec complete and platform-correct? | step 3 spec check, architect triage |
| Does the scaffold build and test? | `tools/component verify` |
| Does the code follow the standard? | the reviewer on each slice, `tools/component audit` |
| Do tests cover the spec's cases? | step 6 review against *Scope* |
| Does it run in the platform, fresh configuration clean? | step 5, item 4 |
| Is the whole component healthy? | `review-component` |

## 7. Stop before the release

A release is a separate PR that raises `version`, and only when a human asks (`docs/release.md`).
Report instead: the PR URLs, the audit score, what the review found and fixed, what was not verified (live run, UI
check, sandbox), and what is left for humans: create the portal app if not yet done (step 4), ask for the first
release, then set portal-owned values and the icon. Never change `version`, never merge a PR you wrote.
