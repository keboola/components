# Developer Portal

The Keboola Developer Portal is where every component is registered and where the platform reads its image tag,
descriptions, schemas and flags. Public reference: [developers.keboola.com](https://developers.keboola.com/).
This page says which properties this repo owns and how to change the others safely.

Why it matters: a portal write changes a live record that customers' configurations depend on. Hard rules 1 and 3
in [AGENTS.md](../AGENTS.md) apply: stay backward compatible and never write an empty `{}` schema.
The release flow itself is in [release](release.md); this page does not restate it.

## Who owns which property

Three owners. Find the owner before you change anything.

| Owner | Meaning | Where you change it |
|---|---|---|
| Repo (synced) | Copied from `component_config/` each release. | A PR here; a portal edit is overwritten. |
| Portal | Nothing in this repo sets it. | The portal, after a human confirms the write. |
| Platform staff | Only Keboola portal admins can set it. | Ask the owners; a vendor account cannot. |

### Repo-synced (from `component_config/`)

The publish job syncs these files on every release ([release](release.md)). The mapping:

| File in `component_config/` | Portal property |
|---|---|
| `component_short_description.md` | `shortDescription` |
| `component_long_description.md` | `longDescription` |
| `configuration_description.md` | `configurationDescription` |
| `configSchema.json` | `configurationSchema` |
| `configRowSchema.json` | `configurationRowSchema` |
| `uiOptions.md` | `uiOptions` |
| `logger`, `loggerConfiguration.json` | `logger`, `loggerConfiguration` |
| `licenseUrl.md`, `documentationUrl.md`, `sourceCodeUrl.md` | `licenseUrl`, `documentationUrl`, `sourceCodeUrl` |
| generated from `@sync_action` decorators (Python) | `actions` (planned in this repo) |

Link values: `sourceCodeUrl` is the folder in this repo; `documentationUrl` is the help.keboola.com page when one
exists, else the folder README; `licenseUrl` is the folder's LICENSE file, else the root `LICENSE` (MIT), unless the
app links to other terms. This repo is public, so these links open for customers without a login.

### Links

The old repo of each component is archived since the move into this repo, so a link there shows old code. `ci-ok`
checks the links of every changed folder (`tools/release ci-check`; all folders: `tools/release links-check`) in
every file a publish syncs, also in the configuration directories of folders with several apps. A link to
`github.com/keboola/*`, `raw.githubusercontent.com/keboola/*` or `bitbucket.org/kds_consulting_team/*` must lead to:

- this repo: a file or folder on branch `main` that exists (issues, pull requests and releases are fine too);
- a repo still maintained outside it (`ACTIVE_REPOS` in `tools/portal_links.py`, e.g. `kbc-ui-templates`);
- in a private repo with the kit: that repo, a path that exists, only as `sourceCodeUrl` (customers cannot open it).

When the right link does not exist yet, `portal_links_exception: "<issue ID> <reason>"` in `component.yml` skips the
folder's links (CI warns on every change of the folder) and lets the audit (`config-urls`) accept a missing
`documentationUrl.md`. Remove it in the PR that closes the issue.

Missing files are skipped, not cleared. A file that exists is pushed, so:

- **Adding a synced file changes the portal on the next release.** That is a contract change
  (`component_config/` -> Developer Portal, [architecture](architecture.md)): do it in its own PR.
- **Do not add files for portal-owned properties** (for example `stack_parameters.json`). Some old folders have
  them; leave them as they are and do not copy the pattern.
- Synced values reach the portal only on a release. Until then the portal shows the old values, and a new sync
  action fails in the platform with `Action "x" not defined` because `actions` is not updated yet.

**When the portal is newer.** A description edited on the portal after it was copied here would be overwritten by
the older repo text on the next release. `tools/release portal-copy` lists the short, long and configuration
descriptions that differ from the live portal (exit 1 when any do); `--write` copies the portal text into
`component_config/` and adds a CHANGELOG line. It skips (and lists on stderr) folders with several apps, folders
whose `release` is not `image` (templates, external), apps with `publish: false`, and placeholder texts. Line
breaks and indentation count as a difference; only line endings, trailing spaces and blank lines around the text
do not. It keeps a description edited, deleted or emptied here after the last `version` change, and one with
uncommitted changes (a draft, untracked files included): that edit is meant for the next release. An earlier
`--write` copy counts as such an edit too, because git can't tell copied text from a hand edit in the same
commit; when the portal changes again before the release, compare the kept file by hand. A committed file is
also kept when no `version:` commit of the folder is found. It needs the full history and refuses a shallow
clone (exit 2): there, older commits all look like the boundary commit. A failed portal
request (5xx, network error, timeout) names the app and exits 2; only an app the reader cannot see (HTTP 403 or
404) is skipped. It never writes to the portal.

### Portal-owned (vendor can write)

| Property | Notes |
|---|---|
| `name`, `type` | Set at creation. `name` must not contain the words `extractor` or `writer`. |
| `encryption` | `true` when the configuration holds `#`-prefixed secrets. |
| `defaultBucket`, `defaultBucketStage` | `true` and `in` for an extractor writing bare table names. |
| `network` | `bridge` (default) or `none`. |
| `fees` | Extra fees implied by using the component. |
| `stagingStorageInput`, `stagingStorageOutput` | `local` for most; `s3` or `workspace-*` for database components. |
| `imageParameters`, `stackParameters` | Parameters the user cannot edit. Encrypted values only. |
| `emptyConfiguration`, `emptyConfigurationRow`, `createConfigurationRowSchema`, `testConfiguration` | Defaults. |
| `limits`, `permissions` | Free-text limits; restrict visibility to stacks or organizations. |
| `repository` | Set by the publish job. Never by hand, except to fix a broken deploy with a human present. |
| icon | Not a property: a 128x128 png, uploaded with `kbagent dev-portal upload-icon`. |

### Platform staff only

`forwardToken`, `forwardTokenDetails`, `injectEnvironment`, `requiredMemory`, `processTimeout`, `complexity`,
`categories`, `features`, `configurationFormat`. A vendor write of these does not work. If a task needs one, say so
and stop: do not send it and do not claim it was set.

Property names above are the keys of the live response of `kbagent dev-portal get --app <vendor>.<id>`.

## Never blind-write

For an existing app the order is fixed:

1. **Read** the live app: `kbagent dev-portal get --app <vendor>.<id>`. The portal wins over this repo; it may hold a
   newer value (many live schemas were patched out of band).
2. **Dry-run** the change: the same command with `--dry-run` shows current -> new for just the keys you change.
3. **A human confirms** and runs the real write in a terminal. Writes need a TTY confirmation by design; an agent
   shell has none and must not try to get around it.
4. **Read again** and check that only the intended keys changed.

Rules for the payload:

- Use a file: `--data <file>` for several properties, or `--property <name> --value-file <path>` for one.
  An inline `echo '{...}'` breaks on quotes and wrapped lines.
- JSON-typed properties (`configurationSchema`, `uiOptions`, `imageParameters`, ...) go as parsed JSON, not as a
  quoted string. `--value-file` and `--data` do that for you.
- Put all commands in one block in execution order, so the human copies once.

```bash
kbagent dev-portal get --app keboola.ex-foo
kbagent dev-portal patch --app keboola.ex-foo --property configurationRowSchema \
  --value-file components/ex-foo/component_config/configRowSchema.json --dry-run
# after the human reviewed the diff, the human runs the same command without --dry-run
```

Which write for which property:

- **Repo-synced property:** the durable fix is the PR. A portal patch is only a labelled preview (to look at a form
  or try a new sync action before release); say plainly that the next release overwrites it with the repo value.
  When you preview, patch all changed synced properties in one go and diff every `component_config/` file against
  a fresh `get`.
- **Portal-owned property:** patch the portal, never add a `component_config/` file for it.
- **Platform-staff property:** do not write.

Register a new app (`kbagent dev-portal create --vendor <vendor>`, payload with `id`, `name`, `type`) is a human
step, see the new-component playbook. The bare id is used on create (`ex-foo`); every later call uses
`<vendor>.<id>` (`keboola.ex-foo`). The vendor and app id of a folder are in its `component.yml` (`apps[]`).

Order for a new component: create the app, release once, then set portal-owned values. The first release (and every
later one) overwrites synced properties, so values set earlier are lost. Before the first release a test branch has
`uiOptions: []` (no UI) and no `defaultBucket`: set them on the portal as a temporary bridge, and the release
reconciles `uiOptions` from the repo file.

Publish and deprecate are reviewed flows, never a side effect. Publishing needs icon, name, type, repository, both
descriptions, `licenseUrl` and `documentationUrl`; the dry-run lists what is missing. Deprecate hides the app and
blocks new configurations: only on an explicit human request.

## Descriptions

The two descriptions answer different questions.

- **`shortDescription`: what the component does, in one sentence.** It is the row users scan in the component list.
  Not what the third-party product is. About 8 to 15 words, ends with a period, no marketing words.
  Pattern: `<Verb> <objects> <from/to> <System> [via the <API>].` The verb and `from`/`to` make the direction
  unmistakable (extractor reads from, writer writes to). Name the system; no pronouns.
  - `Extracts tables or query results from a Snowflake database.`
  - `Writes data to a Snowflake database.`
  - `Runs a dbt project against a remote Snowflake data warehouse.`
- **`longDescription`: the detail, in markdown, on the intro page.** Supported objects or endpoints, load types
  (incremental or full), authentication, limits, links to the docs. Do not repeat the product blurb here.
- **`configurationDescription`:** markdown shown on the configuration page; headings start at `h3`.

Update every description file after a design change, not only the schemas. A stale file ships wrong text and
overwrites a good portal value on the next release.

## uiOptions

`uiOptions` is an array of flags that decides which widgets the configuration page shows. It is synced from
`component_config/uiOptions.md` (a JSON array, for example `["genericDockerUI"]`). Edit that file; an older folder
without it may add it (that is a synced file, see above).

| Flag | Use |
|---|---|
| `genericDockerUI` | Form from `configurationSchema`, or a `parameters` editor. On almost every component. |
| `genericDockerUI-rows` | Per-row configuration. For components with `configurationRowSchema` and for writers. |
| `genericDockerUI-authorization` | OAuth "Authorize" button. Only with oauth-v2; needs `genericDockerUI`. |
| `genericDockerUI-tableInput`, `-tableOutput`, `-fileInput`, `-fileOutput` | Mapping editors for generic apps. |
| `genericDockerUI-processors`, `genericDockerUI-runtime` | Editors for the `processors` and `runtime` nodes. |
| `genericUI`, `genericTemplatesUI` | Older or template-driven UIs. Not for new components. |
| `appInfo.dataIn`, `appInfo.dataOut` | Badges: reads or writes data outside the network. |
| `excludeRun` | Hide the Run button. |
| `deprecated` | Set by the deprecate flow, never by hand. |

Defaults by shape:

| Component | `uiOptions` |
|---|---|
| Single-configuration extractor | `genericDockerUI` |
| Row-based extractor or writer | `genericDockerUI`, `genericDockerUI-rows` |
| OAuth component | add `genericDockerUI-authorization` (and `-rows` if row-based) |
| Generic application | `genericDockerUI` plus the editors you expose |
| Processor | none |

When unsure, read a comparable published component: `https://apps-api.keboola.com/apps/<vendor>.<id>` is a public
read.

## Schemas

How to write `configSchema.json` and `configRowSchema.json` is in [config-ui](config-ui.md). Portal rules:

- **An empty `{}` in `configSchema.json` is not neutral.** The sync guard checks only that the value is not empty,
  and `{}` is two bytes, so it passes and wipes a populated live schema on the next release. Commit a real schema or
  no file at all (the property then stays portal-owned). Never commit `{}`, `[]` or an empty file. The publish job
  must refuse to push them (planned, [release](release.md)).
- The portal is the source of truth for the live schema. Before you say a component has no schema, diff
  `component_config/` against `kbagent dev-portal get` and the configuration in Storage. If the portal holds a
  newer schema, bring it into the repo in a PR first, or the next release deletes it.
- A manual patch of a synced schema is overwritten on the next release. Fix it in the repo.

## Check

After a change that touches the portal contract, `get` the app and confirm: the synced properties equal the
`component_config/` files, portal-owned ones are untouched, and `actions` lists every `@sync_action`.
