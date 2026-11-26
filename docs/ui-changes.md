# Changes that also need the Keboola UI

A component ships from this repo; its custom form in the Keboola UI ships from `keboola/ui`, at another time.
When the UI PR waits for the component release, it sits open and gets lost: `keboola/ui` closes a PR after 8 days
without activity, drafts too. Then the new version is live and users have no field to turn the feature on.

The goal: **the UI PR is merged before the release.** Two things make that possible
([ADR-0009](adr/0009-ui-gates-by-component-version.md)):

1. The UI shows the new part only when the version that runs the configuration has it, so the UI PR is safe to
   merge at any time and never waits.
2. The component PR names the UI PR in a `Depends on:` line, and Devin Review reports an unmet dependency
   (`REVIEW.md`), so nobody has to remember.

## 1. Does the change need the UI?

- **Form from the schema** (`component_config/configSchema.json`, `configRowSchema.json`,
  [config UI](config-ui.md)): usually no UI PR; the publish job sets the tag and syncs the schema in one run.
  Prefer this whenever the form allows it.
- **Custom form in `keboola/ui`:** search for the app ID in that repo
  (`gh search code '"<app-id>"' --repo keboola/ui`). A module under `apps/kbc-ui/src/scripts/modules/` may serve
  several apps, or an app with another name (`ex-google-sheets` serves `keboola.ex-google-drive`). When that
  form must show, save or check the new option, the change needs a UI PR, also when no UI code reads the parameter
  yet.

## 2. Order of work

1. **Component PR first, backward compatible** (hard rule 1): a new parameter is optional and its default keeps
   the old behaviour. It is a normal code change under `## Unreleased`; it releases nothing.
2. **Base version:** the app's version when the component PR merges (`apps[].version`, else the folder's
   `version` in `component.yml`). Every later release of that app contains the change. Write it into the UI PR.
3. **UI PR**, a separate task in `keboola/ui` by its rules, gated by the version (section 3). Its description
   links the component PR; the component PR gets `Depends on: <UI PR URL>` in its description.
4. **Merge the UI PR as soon as it is reviewed.** The release waits for it: the release PR copies the
   `Depends on:` lines of the PRs it releases, and Devin Review reports any that is not merged.

The ticket stays open until both PRs are merged and the component is released.

## 3. Which version runs the configuration

The UI decides by the effective version, the one a job of this configuration runs on this stack:

```
override from the raw editor (a deliberate test)  -> show
pinned runtime.tag or runtime.image_tag, semver   -> that version
pinned `latest`, or nothing pinned                -> the component's tag on this stack
missing or not semver                             -> hide
show when effective version > base version of the app
```

- **Stacks update at different times.** The tag on each stack is the semver the publish job set in the
  Developer Portal, once that stack has synced it. Until then the field stays hidden there; nothing breaks.
- **Pinned `latest`** runs the newest image right away, but the UI cannot tell its version (the Developer Portal
  answers only for public apps without a login). The stack tag is a safe lower bound: the field may appear a bit
  later than the version, never earlier.
- **Rollback** in the Developer Portal moves the stack tag back, so the field hides again.
- **Hidden means not saved, not deleted.** While the field is hidden, the form writes no default for it and
  keeps a value the configuration already has. The same check covers new sync actions and validations.
- The tag is part of the full component data, which the UI loads with the components a project has
  configurations of, not with the first stack index.

What `keboola/ui` has today: no shared helper. The first UI PR that needs the check adds one with tests, next to
`getComponentTag` (the raw editor override) in `modules/components/helpers.ts`, and later PRs reuse it. Keep the
check after the release: configurations may pin an older version for a long time.
