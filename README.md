# Keboola components

Source code of the Keboola Connection components (extractors, writers, applications and processors) of the
Developer Portal vendors `keboola` and `kds-team`. Each folder in `components/` is one component with its own code,
tests, `Dockerfile` and changelog, and each component is released on its own.

## Status

The components are moving here from their own repositories. Until a component's CI moves here, its old repository
still builds and deploys it, so a change merged here does not reach the platform yet
([migration](docs/migration.md)).

## Find a component

A folder is named after its main app ID without the vendor (`kds-team.ex-hubspot` is in `components/ex-hubspot/`).
One folder can serve more apps, so look the app ID up instead of guessing:

```bash
grep -l "<app-id>" components/*/component.yml
```

## Run and test a component

You need Docker: most components build and test in their own container.

```bash
tools/component info <folder>     # the component's stack and the exact commands
tools/component verify <folder>   # the component's own lint and tests, in its container
```

Credentials go only into the component's `.env` or `data/config.json`, which are never committed. What to run after
which change: [testing](docs/testing.md).

## Contribute

1. Work comes from the team's Linear or Jira tickets. Each task is triaged before anyone builds it
   ([workflow](docs/workflow.md)).
2. Change one component per pull request and add a line under `## Unreleased` in its `CHANGELOG.md`.
3. Keep existing configurations working: no breaking changes to configuration, output tables, state or sync
   actions.
4. Never commit secrets or customer data, also not in tests, recordings or logs.

Every pull request opens as a draft; after its first reviews it is marked ready, which starts the PR reviewer bot.
It needs one approval (the bot's, or a human's when the bot does not approve) and merges through the merge queue. A release happens only on request
([release](docs/release.md)).

## Documentation

| Topic | Where |
|---|---|
| Rules for coding agents (also the shortest summary for people) | [AGENTS.md](AGENTS.md) |
| Repository layout | [repository map](docs/repo-map.md) |
| How the parts fit together | [architecture](docs/architecture.md), [decisions](docs/adr/README.md) |
| How we build Python components | [developing Python](docs/developing-python.md), [platform basics](docs/platform-basics.md) |
| Target standard for a component | [component standards](docs/component-standards.md) |
| Configuration forms | [config UI](docs/config-ui.md) |
| Developer Portal properties | [Developer Portal](docs/developer-portal.md) |
