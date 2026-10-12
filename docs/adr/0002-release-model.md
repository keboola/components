# ADR-0002: Per-component versions, publish on merge, human-approved releases

- **Status:** Proposed
- **Date:** 2026-10-12
- **Issue / PR:** setup of the agentic workflow
- **Supersedes:** none

## Context

In a monorepo, git tags and GitHub Releases per component would flood the tag list and the Releases page. Airbyte
(hundreds of connectors in one repo) keeps a version per connector in a metadata file and publishes on merge to the
default branch when that version changes; Prismatic publishes changed components on merge. The agentic workflow lets
agents merge their own PRs, but releases are an outward-facing action that needs a human. ECR tags are mutable.

## Decision

- Each folder has `component.yml` with `version`, `release` and `apps` ([release](../release.md)).
- A merge to `main` that changes `version` publishes that folder's apps. No git tags, no GitHub Releases.
- Code changes and releases are separate PRs. A code PR adds a line under `## Unreleased` in the folder's
  `CHANGELOG.md`; agents merge it themselves. A release PR raises `version` and moves those lines under it;
  `CODEOWNERS` requires an approval from `@keboola/component-factory` or `@keboola/team-components`.
- Test images (`<branch>-<sha>`, never semver) are pushed on every push for platform testing.

## Considered and rejected

- **Bump the version in every PR (strict Airbyte model):** `main` always equals what is live, but every agent PR
  becomes a release and needs a human approval, which removes agent autonomy for ordinary changes.
- **Prefixed git tags (`ex-meta/v1.2.3`):** thousands of tags in one list; the release intent is not visible in the
  reviewed diff.
- **Release by `workflow_dispatch` only:** no review of what is released; easy to release an unreviewed branch.

## Consequences

`main` can be ahead of what is live; `## Unreleased` shows by how much. `ci-ok` must check the CHANGELOG line and
that a new version is higher than every live Developer Portal tag. Every release has a named human approver.
