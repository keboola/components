# Architecture

The architect agent triages every task against this page and the accepted ADRs. A change to these parts or their
boundaries updates this page and comes with an ADR.

## Parts

| Part | Responsibility | Owns (paths) | Talks to | Must not |
|---|---|---|---|---|
| Component | One Keboola component (one or more Dev Portal apps): code, tests, `component_config/`, `Dockerfile` | `components/<folder>/` | Keboola platform (Common Interface), its external API | import code from another component folder; change another folder |
| Release metadata | Version, release kind, apps and vendors of a component | `components/<folder>/component.yml`, `CHANGELOG.md` | root CI | change `version` unless a human asks |
| Component runner | Runs each component's own checks in its own container | `tools/component` | Docker, uv, GitHub API (read) | impose one toolchain on all components |
| Root CI | Test changed folders and `ci-ok` (`ci`); publish on version change (`publish`); test images on every branch push (`test-image`) | `.github/workflows/` | ECR, Developer Portal | publish from a branch other than `main` |
| Agent workflow | Roles, playbooks (triage, ship-task, reviews), ship scripts | `agents/`, `scripts/` | GitHub, ticket trackers (read) | merge without the approval and required checks |
| Migration record | Where each folder's code came from | `catalog.json` | — | change outside a migration |

## Data flow

A PR changes one component folder -> the gate runs `tools/component verify` for it -> merge queue -> on `main`,
a `version` change in `component.yml` publishes: image to ECR with the semver tag, tag and `component_config/`
to the Developer Portal ([release](release.md)). The platform runs the image for each configuration.

## Contracts

- Keboola Common Interface: `/data` folder, `config.json`, state file, manifests. A change to a component's
  configuration, output tables or state shape breaks existing configurations unless it stays backward compatible.
- `component_config/` -> Developer Portal properties (descriptions, schemas, URLs). Changed only in the repo.
- `tools/component metrics` JSON keys -> charts outside this repo. Keys are only added; a key never changes its
  meaning ([metrics](metrics.md#key-contract)).

## External systems

| System | What we use | Notes |
|---|---|---|
| Keboola Developer Portal | app properties, image tags | `kbagent dev-portal get <app>` reads the live state |
| AWS ECR (Developer Portal registry) | component images | tags are mutable; the publish job guards against reuse |
| Keboola platform stacks | running jobs, test configurations | test with `runtime.tag` on a test configuration |
