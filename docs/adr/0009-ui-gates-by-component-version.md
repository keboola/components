# ADR-0009: A custom UI form gates new options by component version; Devin Review guards the order

- **Status:** Proposed
- **Date:** 2026-11-26
- **Ticket / PR:** to be filled when the PR is opened
- **Supersedes:** none

## Context

Some components have a custom form in `keboola/ui`; the component ships from this repo. A new option needs a PR in
both repos, and the two merge at different times. In one case the UI PR waited for the component release, the
`keboola/ui` stale workflow closed it after 8 days without activity, and nobody noticed: the new version went
live with no field to turn the option on. Nothing reminded anyone; nobody tried to get around a rule.

Stacks sync a new tag from the Developer Portal at different times, and a configuration can pin an older version
or `latest`. So "merge the UI right after the release" is never right on every stack at once.

## Decision

- The custom form shows a new option only when the effective version of the configuration (the raw editor
  override, else a pinned semver tag, else the component's tag on the stack) is newer than the base version: the
  app's version when the component PR merged. Missing or non-semver: hide. A hidden option is not saved and an
  existing value is kept. Details: [UI changes](../ui-changes.md).
- With that check the UI PR is safe to merge before the release, and it is merged first.
- The component PR names the UI PR in a `Depends on: <full PR URL>` line of its description; the release PR
  copies the lines of the PRs it releases. Devin Review reports a dependency that is not merged, or a change that
  needs another PR and names none (`REVIEW.md`). Its open thread keeps the PR from being marked ready
  ([ADR-0008](0008-devin-review-finds-bugs-bot-approves.md)).
- The guard is against forgetting, not against someone who tries to get around it.

## Considered and rejected

- **Version check in the UI alone:** the UI PR no longer waits, but it can still be forgotten or merged weeks
  after the release, and users get a version they cannot use.
- **Link in `CHANGELOG.md`:** it holds release notes for users and the repo will be public; an internal
  dependency does not belong there.
- **A script in `merge-pr.sh` or the gate that parses `Depends on:`:** a parser of PR text is fragile, and it
  checks only lines someone remembered to write; Devin can also report the missing line.
- **A rule in the `keboola-pr-reviewer-bot` profile:** another repository, and the bot has no tool that reads
  the state of a PR.
- **A field in `component.yml`:** an internal dependency in a public file, and state that must be cleaned up.
- **Resolve a pinned `latest` through the Developer Portal:** non-public apps are not readable without a vendor
  login; the stack tag is a safe lower bound.
- **Exempt waiting UI PRs from the stale workflow:** a change in `keboola/ui` that keeps the PR open but not
  merged; with the version check it need not wait.

## Consequences

- The `keboola/ui` team owns the version helper; the first UI PR that needs it adds it with tests. Their
  agreement is needed before this ADR is Accepted.
- Devin must be able to read the state of a `keboola/ui` PR; not verified yet.
- A release waits for its UI PRs to merge, and the UI team's review time becomes part of the release time.
- Old configurations pinned to an older version keep the old form; the checks stay in the UI code.
