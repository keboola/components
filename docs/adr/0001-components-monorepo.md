# ADR-0001: One monorepo for all keboola and kds-team components

- **Status:** Accepted
- **Date:** 2026-10-12
- **Issue / PR:** setup of this repository
- **Supersedes:** none

## Context

Components lived in about 500 separate GitHub and Bitbucket repos with different CI systems (GitHub Actions,
Travis, Bitbucket Pipelines), different toolchains and copies of the same instructions. Agents worked well in a
repository where all rules, goals and instructions are in the repo itself (the hackathon setup,
`kuchari/agentic-dev-flow`). Instructions and guardrails had to be repeated per repo and drifted.

## Decision

All active Developer Portal apps of the vendors `keboola` and `kds-team` live in `keboola/components`, one folder per
former source repo under `components/<prefix>-<slug>/` ([migration](../migration.md)). Each component keeps its own
toolchain; `tools/component` runs it. Instructions, guardrails and the agent workflow are written once, at the root.
Each component is still released on its own ([release](../release.md)).

## Considered and rejected

- **Keep separate repos and share instructions through a plugin:** instructions still drift per repo, guardrails
  (branch rules, required checks, release credentials) must be set up 500 times.
- **Normalize every component to one toolchain during the import:** months of work and a high risk of breaking
  working components; replaced by the ratchet in [standards](../component-standards.md).
- **Import with full git history:** 21 GB of free disk at import time and slow merges of 500 histories; the snapshot
  records the source commit in `catalog.json`, the old repos keep the history.

## Consequences

Agents and humans find every component and every rule in one place. CI must work per folder, not per repo.
Old repos must be archived when their component's CI moves here, so two pipelines never deploy the same app.
