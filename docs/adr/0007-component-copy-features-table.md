# ADR-0007: Every connector describes itself with one fixed Features table

- **Status:** Proposed
- **Date:** 2026-11-24
- **Ticket / PR:** PRDCT-586
- **Supersedes:** none

## Context

Users choose and configure components from three texts in the UI: `shortDescription` on the card in Add New
Component, `longDescription` in the facts box of the component and configuration pages, and
`configurationDescription` above the form. Each was written by a different author in a different shape. On
2026-11-24, of the 230 public extractors and writers in the two monorepos, 96 did not say in their long description
whether loading is incremental, and 33 READMEs had a Prerequisites section, none with the same items. Two
components cannot be compared without reading both READMEs.

Product management pointed at Fivetran's connector docs as the model. Checked live on 2026-11-24
(HubSpot and PostgreSQL connectors): every connector page opens with a Features table with the same twelve rows,
then fixed sections (supported products, setup guide, sync overview, schema, release notes), and every page has a
Markdown twin for agents.

The UI already renders Markdown tables in `longDescription` (for example `kds-team.wr-hubspot`), and shows the
release stage as a badge.

## Decision

- Every public extractor and writer carries the eight-row Features table defined in
  [component copy](../component-copy.md), in `component_long_description.md` and in the README. Same rows, same
  order; a missing feature is written as `No`, never dropped.
- READMEs follow the section order in [component copy](../component-copy.md): Features, Prerequisites (five fixed
  items), Setup, Sync overview, Output tables, then the existing Configuration and Development content.
- `shortDescription` keeps the existing rule in [Developer Portal](../developer-portal.md#descriptions).
- Rows that the Developer Portal answers reliably (typed tables, development branches, OAuth) may be filled by a
  script; the other rows are written from the README and the code, and the owner confirms what those do not answer.
- `tools/component copy` checks the layout on every folder that has adopted it and drafts the table for the next
  one; a rule only in a doc is a wish (AGENTS.md). Running it in the root CI is a follow-up in
  `keboola/component-ci`.
- Rollout: `ex-hubspot-v2` as the worked example in this PR; then `ex-db-mssql` and `wr-google-bigquery-v2`, then
  by group, one component per PR.

## Considered and rejected

- **Fivetran's twelve rows as they are:** history mode, priority-first sync, Fivetran data models and column hashing
  describe Fivetran's product; `API configurable` is true for every Keboola configuration and tells nothing.
- **Free-form long descriptions with a checklist for authors:** what we have today; the checklist exists in
  [Developer Portal](../developer-portal.md#descriptions) and the texts still differ, because nothing makes the
  facts land in the same place.
- **The table only in the README:** the README is not shown in the UI; users open it only through the
  Documentation link.
- **The table in `configurationDescription`:** shown only after a configuration exists, so it does not help choose a
  component, and the field may be removed from the UI.
- **Badges or a comparison view in the UI instead of text:** the better end state, but it is a UI change outside this
  repo. The table is the data it would need; a UI change can read it later.

## Consequences

- Users and Kai can compare components on the same eight facts, from the facts box or the README.
- Writing the table needs the code, not only the README: some answers (for example that the BigQuery writer's
  incremental mode appends rows and its full mode recreates the table) are only in the code.
- The new text reaches the Developer Portal only with the component's next release.
- Follow-ups: the check in the root CI; drafting from the Developer Portal record (typed tables, branch flags, OAuth)
  for folders without a schema in the repo; a generated Output tables section.
