# ADR-0004: Python 3.14 is the target for new and upgraded components

- **Status:** Accepted (by the repo owner in chat, 2026-10-13: "Python 3.14 should be the new default"; ruff rule G and default dependencies left to the agents by the owner)
- **Date:** 2026-10-13
- **Issue / PR:** #49
- **Supersedes:** none

## Context

The template, the scaffold, the `upgrade` command and the audit target Python 3.13 (`python:3.13-slim`,
`requires-python = "~=3.13.0"`, ruff `extend-select = ["I", "UP"]`). The CF kit template has moved to 3.14 and adds
ruff rule `G`. Hard rule 5 and [ADR-0001](0001-components-monorepo.md) keep each existing component on its own
toolchain; [ADR-0003](0003-cf-kit-in-repo.md) makes the template the source of truth for `new` and `upgrade`.

## Decision

1. **Owner's decision:** Python 3.14 is the target. The template, `tools/component new`, the `upgrade` hints and the
   audit check (`python>=3.14`) name 3.14.
2. **Agents' choice, ruff rule `G`:** the template enables it, because lazy `%` formatting in logging calls is the
   standard practice and the kit already uses it. `upgrade` copies the template's ruff block, so `G` reaches every
   future upgrade; findings it cannot fix go to the existing per-code ignore list.
3. **Agents' choice, no default `dateparser` or `requests`:** a template must not add dependencies a component may
   not use. A component adds what it needs.
4. Existing components keep their Python version (hard rule 5). Moving one to 3.14 is its own PR.

## Considered and rejected

- **Stay on 3.13:** contradicts the owner's decision.
- **Ship the kit's default dependencies:** every scaffold would carry unused packages.

## Consequences

- Folders on 3.13 lose one audit point (the Python check); no other check changes. A ratchet on audit scores must
  compare scores computed by the same tool version.
- `upgrade` keeps a Dockerfile's Python minor unless `--python` is given.
