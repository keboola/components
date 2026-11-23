# Component standards

The repository holds components of every age: Python 3.6 to 3.14, PHP 5.6 to 8.5, flake8 or ruff, phpcs, phpstan,
some with no tests. We do not rewrite them all. We keep them working and move each one toward one target, one step
at a time, measured by `tools/component audit`.

## The rules

1. **Respect the component's own toolchain.** Run its own checks (`tools/component verify <folder>`); never apply
   another stack's linter or formatter to it.
2. **Ratchet, never regress.** A change must not lower the folder's audit score (`ci-ok` will enforce it; planned).
3. **Upgrades are their own PR.** Moving a component to the target (uv, ruff, Python 3.14, phpstan, tests) is a
   separate PR with its own CHANGELOG line, not a side effect of a feature or fix.
4. **New components start at the target**: `tools/component new <folder> --app <vendor>.<app-id> --type
   extractor|writer|application` scaffolds one from `templates/python-component/`.
5. **A component that cannot be rebuilt is broken.** `tools/component verify` fails when the base image's package
   mirrors are gone (for example `python:3.8.5-slim`). Fix the base image before any other change to it.

## Target: Python

Source of truth: [`templates/python-component/`](../templates/python-component) (follows the public
`cookiecutter-python-component`); `tools/component new` copies it. Deviations need a reason in the PR.

- `pyproject.toml` + `uv.lock`, `requires-python = "~=3.14.0"`, Docker base `python:3.14-slim`, uv in the image.
- `keboola-component` for the platform interface; typed configuration (pydantic).
- `ruff` (line length 120, `extend-select = ["I", "UP", "G"]`) for lint and format;
  `ty` for types (blocking in a new component).
- Tests: `pytest` with `keboola.datadirtest` functional tests in `tests/functional`; VCR cassettes for HTTP APIs.
- `scripts/build_n_test.sh`: `ruff check`, `ruff format --check`, `ty check`, then `pytest`. Compose services `dev`
  and `test`; the folder's `component.yml` sets `commands.verify` to build and run `test` in the image.

## Target: PHP

- A supported PHP 8.x image (8.2 or newer), `keboola/php-component`.
- `composer ci` = validate, `phpcs` (Keboola coding standard), `phpstan`, `phpunit`; it runs in the compose service.
- Supply chain: `composer.lock` committed and a Composer cooldown of at least 7 days, so `composer update` skips
  versions too young to have been caught if hijacked (Composer 2.11+; only `keboola/*` may be exempt). The
  `composer-cooldown` workflow checks every PHP component (`python3 tools/composer_cooldown_check.py [<folder>]`):
  `"config": {"policy": {"cooldown": {"period": "7 days", "ignore": {"keboola/*": "Our own packages"}}}}`.

## Everything else

- `component.yml` and `CHANGELOG.md` in every folder ([release](release.md)).
- A non-empty `component_config/configSchema.json` when the component has a configuration form (an empty `{}` wipes
  the live schema on deploy).
- No legacy CI files (`.travis.yml`, `bitbucket-pipelines.yml`); the root CI builds and releases.

## Upgrade

`tools/component upgrade <folder> [--python X.Y] [--dry-run]` does the mechanical part of moving a Python component
to the target. It plans in a scratch copy and changes the folder only when every step worked.

- Legacy (`requirements.txt`): writes `pyproject.toml` and `uv.lock`, the Dockerfile in the template's uv pattern
  (system package installs and other known steps stay), `scripts/build_n_test.sh`, the compose file, ruff config
  (flake8 config goes), `commands.verify` in `component.yml` and a CHANGELOG line. The Python minor of the Dockerfile
  stays unless you give `--python`.
- Same dependencies: specifiers are copied as written, test-only packages go to the `dev` group, and any version
  where uv would pick another than pip does today is held with `constraint-dependencies`.
- A uv component without ruff gets the ruff config, the `ruff` dev dependency and a formatting pass.
- Ruff findings that need a person are ignored by code in `pyproject.toml` and listed; fix them, then drop the code.
- It never touches `version` or another folder. A shape it cannot map (other base image, unknown Dockerfile step,
  `setup.py`) stops it with exit code 1 and no change. A second run changes nothing.
- It reports, but does not do: unittest to pytest, missing datadir tests, `ty` errors.

After it runs: `tools/component verify <folder>`, check the audit score rose, then open one PR for that folder
(rule 3).

## Audit

`tools/component audit <folder>` (or `--all`, `--json`) scores a folder on these points:

- Release and stack: release metadata, changelog, Python on uv, ruff, ty, Python 3.14+, PHP 8.2+, phpstan, tests,
  datadir tests, non-empty config schema, no legacy CI.
- Schema ([config-ui](config-ui.md)): `schema-valid` (parses, `type: object` with `properties`), `schema-required`
  (every `required` key is in `properties`, array form), `schema-secrets` (`#` keys have `format: password`),
  `schema-conditions` (`options.dependencies`, not `oneOf` / `allOf` / `dependencies`), `schema-enums`
  (`enum_titles` as long as `enum`, no `enumNames`), `schema-selects` (async select has `format: select`, `enum`,
  array `autoload`), `schema-row-keys` (root and row schema share no key), `schema-tooltips` (no bare `<x>`),
  `schema-actions` (each async action name appears in the source).
- `component_config/`: `config-descriptions` (filled, not the old scaffold text), `config-urls` (documentation and
  license URL filled), `config-files` (only files the sync reads, [developer-portal](developer-portal.md)).
- Image and source: `docker-no-secrets`, `python-consistent` (Dockerfile minor fits `requires-python`),
  `fixtures-tracked` (`.gitignore` does not hide cassettes), `no-legacy-typing`, `no-print` (both in `src/`),
  `ruff-up` (ruff selects `UP`).

Points that do not apply to a stack or to a folder without the file count as met. The checks are code in
`tools/audit_checks.py`; `--reasons` (or `reasons` in `--json`) says why a check failed; judgment items stay with the reviewer. The score is a direction, not a gate for old code.
