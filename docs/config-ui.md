# Configuration schema and UI

The configuration form of a component is generated from two files in `components/<folder>/component_config/`:
`configSchema.json` (settings of the whole configuration) and `configRowSchema.json` (settings of one row, for
components with rows). The files are the source of the form in the Developer Portal
([hard rule 3](../AGENTS.md); portal properties: [developer-portal.md](developer-portal.md)).

This page holds our conventions. The format itself is published; do not restate it, link it:
[configuration schema](https://help.keboola.com/extend/component/ui-options/configuration-schema/),
[UI options](https://help.keboola.com/extend/component/ui-options/),
[sync actions](https://help.keboola.com/extend/common-interface/actions/),
[encryption](https://help.keboola.com/overview/encryption/).

## Rules that protect users

A saved configuration keeps its keys for ever. Users' configurations run every day (hard rule 1), so:

- **Never rename or remove a schema key.** A saved configuration still holds the old key; the component and the
  form then ignore it or lose it, and the run changes or fails. Add a new key and keep reading the old one in code.
- **Never rename a `#` key or add or drop the `#`.** The saved value is encrypted under the old name; the new
  name finds nothing, and there is no way back.
- **A new field is optional with a default that keeps the old behavior.** Do not add it to `required`: existing
  configurations do not have it. Fail on a missing value only when the user turned the feature on.
- **Never change the type or the meaning of a key**, and do not change the value of an `enum` entry. Change the
  label in `options.enum_titles` instead.
- **The schema describes only the `parameters` node.** A key `query` is saved as `parameters.query`; the code reads
  it from `parameters`. Rows are merged into the root: the platform runs one job per row with root and row
  parameters together, so the two schemas share one key space. Do not use the same key in both.
- **Never commit an empty `{}` schema.** It shows a raw JSON editor and, on deploy, wipes the live schema. The
  portal may hold a newer schema than the repo: diff before you replace it.

`tools/component compat --changed` enforces removed or renamed keys, new required keys, narrowed types and
removed enum values against the base, also inside local `$ref`s, `allOf`, `oneOf` and `anyOf` (a removed option
counts); the gate runs it ([testing](testing.md)).
`tools/component audit` scores the schema as it is (`schema-*` checks). The rest the reviewer checks.

## Structure

- `type: object` at the root, with `properties`. Without `properties` the form shows an error.
- Required fields go in the parent `required` array (the standard form), never as `"required": true` on the field.
- Keep conditions flat: show a field with `options.dependencies`, not with `oneOf` / `allOf` / root `dependencies`
  (those create a switcher). This is about logic, not layout: group fields in named `type: object` sections.
- Past about 6 fields of different concerns, make sections such as `connection`, `source`, `destination`,
  `advanced` (last, with `options.collapsed`). Put each `test-connection` button inside the section it checks.
- `propertyOrder`: gaps of 10 between sections (10, 20, 30), so a field can be inserted without renumbering.
- Fields the user never needs (page size, timeout, retries) have defaults in code and stay out of the form, or go
  in the `advanced` section. Every field in the form must be read by the code; remove inert fields.
- A new configuration saves only what the user chose. A `dependencies` gate hides a field in the form but does
  not stop its default from being stored, so do not give hidden sub-options a default that is written anyway.

## Conditional fields

`options.dependencies` shows a field when another field has a value. A string or boolean matches exactly, an array
matches any of its values; several keys all have to match (AND). Booleans are `true` / `false`, not strings.

```json
{
  "type": "object",
  "properties": {
    "report_type": {"type": "string", "enum": ["simple", "detailed", "advanced"], "default": "simple"},
    "enable_filtering": {"type": "boolean", "default": false},
    "details": {
      "type": "string",
      "title": "Details",
      "options": {"dependencies": {"report_type": ["detailed", "advanced"]}}
    },
    "filter_expression": {
      "type": "string",
      "title": "Filter Expression",
      "options": {"dependencies": {"report_type": "advanced", "enable_filtering": true}}
    }
  }
}
```

The form does not grey out a field that another field makes useless, so say it in the tooltip
("Ignored when a preset period is selected") and name the winner when both can be set.

## Secrets

A key that starts with `#` is encrypted when saved. Add `format: "password"` so the form masks it.

```json
{
  "#api_token": {"type": "string", "title": "API Token", "format": "password"}
}
```

Encrypt only real secrets: passwords, tokens, private keys. A client key, token id, account id, username or host
is not a secret; leave it plain so the user can read and check it. Undoing a wrong `#` later is a breaking
rename (see above), so decide once.

## Fields and selects

| Need | Use |
|---|---|
| Fixed list | `enum` with `options.enum_titles` (same order and length) |
| Several of a fixed list | `type: array`, `format: "select"`, `items` with `enum`, `uniqueItems: true` |
| List the user may extend | `options.creatable: true` (one value) or `options.tags: true` (several) |
| Long text, code | `format: "textarea"` or `format: "editor"` with `options.editor.mode` |
| Hide a field | `options.hidden: true` |
| Short example of the format | `options.inputAttributes.placeholder` |

`enum_titles` is the only valid key for labels; `enumNames` is silently ignored. Labels are English and human:
`"full_load"` is shown as `Full Load`. Sort a long list A to Z by label (both arrays together). Keep a short list
whose order has meaning (`Full Load`, `Incremental Load`) in that order. Offer a closed `enum` only for a set the
source can never extend; otherwise make the select creatable.

```json
{
  "load_type": {
    "type": "string",
    "title": "Load Type",
    "enum": ["full_load", "incremental_load"],
    "default": "incremental_load",
    "options": {"enum_titles": ["Full Load", "Incremental Load"]}
  }
}
```

## Selects and buttons backed by sync actions

Use a sync action for a list that depends on the user's account or credentials (databases, tables, columns). A
list fixed in code is a plain `enum`: a sync action adds a round trip and shows stale values when the configuration
is pinned to an older image.

A select loaded by an action needs `format: "select"` and an `enum`, even an empty one; without both, the field
becomes a plain text input and `options.async` is ignored. `autoload` must be an array (`true` is ignored):
`[]` loads when the form opens, a list of keys loads once all of them are filled. Autoload the first select the
user has to fill, so the form is usable on open.

```json
{
  "database": {
    "type": "string",
    "title": "Database",
    "format": "select",
    "enum": [],
    "options": {
      "async": {"label": "Load Databases", "action": "listDatabases", "autoload": []}
    }
  }
}
```

A multi-select puts the empty `enum` inside `items`: `"items": {"type": "string", "enum": []}`. The select is one
control: the user can type a query into it (with `creatable` or `tags`) and pick the result, so do not add a
separate text field and button in front of it. Do not source a picker from the component's own output table: it
does not exist before the first run. Source options from the source system or the input mapping.

Buttons are `type: "button"`. `format: "test-connection"` always calls the action `testConnection` and shows the
result below the button; `format: "sync-action"` calls the action you name.

```json
{
  "test_connection": {"type": "button", "format": "test-connection"},
  "preview": {
    "type": "button",
    "format": "sync-action",
    "options": {"async": {"label": "Preview Data", "action": "previewData"}}
  }
}
```

What the action returns decides what the form shows:

| Used by | Response |
|---|---|
| Select (`options.async`) | A plain array: `[{"value": "id", "label": "Name"}]`, no wrapper |
| Button | `{"type": "success" / "info" / "warning" / "error", "message": "..."}` (message is Markdown) |
| Button | `{"type": "data", "data": {...}}`: shallow-merged into the top-level form values |

Rules for the code behind an action (the `@sync_action` decorator of the Python library):

- The component starts for every action with the values currently in the form, so a field filled by a later action
  is still empty. Do not make fields or credentials required in the model of an action that does not need them;
  check them where they are used and raise a `UserException` with a message the user can act on.
- A button that validates should show what it found (a preview of rows), not only "valid".
- A new action reaches the platform with the release; until then a branch image answers
  `Action "x" not defined`. Test it with a test configuration ([testing](#testing-a-schema)).

## Writing for the user

The form is the product. Write for a business user, not for the API.

- `title`: Title Case, no colon or period. `description`: one short line under the field, Sentence case, no period.
  When it needs a full sentence, it is too long: move it to `options.tooltip`. Never put the same text in both.
- `options.tooltip` is Markdown, HTML is stripped. Put placeholders such as `<id>` in backticks, or they vanish.
  Examples and how-to go there, multi-line samples in a fenced block. Link the source documentation there too.
  `description` is sanitized HTML: a link must be an `<a href>` tag, backticks and `[x](y)` are shown literally.
  `options.documentation` puts a docs link on a section header.
- Say where to get a value (the screen, the URL segment, a link), not only what it is. Keep each tooltip complete;
  do not spread one explanation over several fields.
- Name what the user chooses, not how the component fetches it: no protocol, client or API names in a label.
  Keep the machine value stable; the label can change.
- No raw source identifiers or encoding choices (epoch, cursor, prefixed field ids): pick them from a list of
  names and detect the rest in code. Translate native-language field names. Do not repeat the vendor name in
  every label of a single-source component.
- No free-text field that forwards its value to the API unguided. Give a list, or keep it out of the form. If a
  raw filter is needed, the tooltip shows an example with several clauses.
- Defaults are real defaults, never test or demo values; placeholders are neutral (`https://example.com`).

## Order of fields

Top to bottom: credentials (`connection`, with its test button), then what to read or write, then options, then
`advanced`. Inside a section the order is the order the user decides things. Use `format: "grid-strict"` with
`options.grid_columns` (for example 6 and 6) to put short fields next to each other.

## Testing a schema

1. Open the configuration in the platform and press Ctrl+D (Option+D on Mac) on the configuration page. The live
   editor renders the schema as you edit it, including sync actions that run a component image. This is the
   published way ([schema editor](https://help.keboola.com/extend/component/ui-options/configuration-schema/)).
2. For a branch that is not released, the schema and the action list are not in the portal yet. Run a test
   configuration with `runtime.tag` set to the output of `tools/component test-tag`
   ([testing](testing.md)), and paste the schema from the branch into the editor.
3. Check each pattern you used: change the controlling field and watch the dependent field appear and hide; a
   `#` field is masked and keeps its `#` when saved; a select loads on open and on click; a button shows its result.
4. Save a configuration, then open one created with the previous schema: the old values must still show and the
   old run must still work (hard rule 1).

Before the PR: every JSON file parses; keys are unchanged or only added; the `CHANGELOG.md` line under
`## Unreleased` says what the user sees.

## Pitfalls

| Symptom | Cause |
|---|---|
| Field shows as plain text input | `options.async` without `format: "select"` and `enum` |
| Select does not load on open | `autoload` is `true` instead of an array |
| Labels show raw values | `enumNames` used instead of `options.enum_titles` |
| Field shows even when its condition is false | root `dependencies` used instead of `options.dependencies` |
| Tooltip has a hole in a sentence | `<placeholder>` without backticks |
| Raw JSON editor instead of a form | the schema is `{}` |
| Saved value is not read by the code | schema key differs from the key the code reads under `parameters` |
