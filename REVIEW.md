# REVIEW.md

Review rules for automated PR reviewers (Devin Review reads this file on every pull request) and for humans.
How we build is in [AGENTS.md](AGENTS.md) and `docs/`; this file says what a review reports and how.
Decision behind it: [ADR-0008](docs/adr/0008-devin-review-finds-bugs-bot-approves.md).

## How to review

- **All real bugs in the first run.** Every run costs the author a push and a wait. Read the whole pull request
  against its base branch on every run, report every bug you find, and do not hold one back for a later run.
- **One finding per root cause**, listing every place where it occurs in the diff.
- **Only lines the pull request adds or changes.** A problem in code the diff does not touch is a suggestion at
  most, unless the diff makes it reachable.
- **A concrete scenario for every bug:** which input, configuration or state leads to which wrong result.
- **No style findings:** naming, formatting, refactoring ideas and what a linter catches are not findings.
- This is a monorepo of about 530 components on different stacks (Python with uv, legacy Python, PHP, Generic
  Extractor templates, Docker only). Judge a component by its own stack and toolchain. Never ask to migrate a
  component's toolchain (flake8 to ruff, pip to uv, a newer Python) in a pull request that does something else.

## Report as a bug

Everything listed under *Report only these* in [the reviewer role](agents/roles/reviewer.md): wrong behaviour,
broken backward compatibility (configuration, output tables, state, sync actions), secrets, data loss, an empty
`{}` configuration schema, an unrequested `version` change. Also:

- **Docs out of sync:** README, help text, schema descriptions or examples that no longer match what the code
  does (a copied example that silently does nothing is a bug).
- **Performance regression** with an unchanged configuration: a whole table or API response loaded into memory
  where it was streamed, an API call per row where there was a batch, pagination or batching removed, an
  unbounded retry loop. Not speculative micro-optimisations.
- **Errors a user cannot read:** in component code (`components/`), a problem the user can fix (wrong
  credentials, a missing table, an invalid value) must end as the stack's user error (`UserException` in Python
  and PHP) with a message a person understands from the job log. A stack trace for a user mistake is a bug.
  Does not apply to `tools/` and `scripts/`.
- **Logging:** a new log line per processed row or record at info level or higher; leftover `print()`,
  `var_dump()` or `console.log()`; row data or secrets logged at any level. `logger.debug` is fine: the platform
  turns debug logging on per job.
- **Tests that hide failures:** a new `skip`/`skipif`, or a test that skips when an environment variable or a
  secret is missing.
- **Missing from the production image:** a package imported in the component's runtime code (`src/`) that
  `pyproject.toml` lists only in a dev dependency group; a file the code reads at runtime (configuration,
  template, data) that the `Dockerfile` does not copy into the image. Tests can pass anyway, because the test
  container mounts the source folder.
- **Checks that silently stop running:** deleting `uv.lock`, renaming or removing the `test` service in the
  compose file, or another change of the files that decide how `tools/component verify` tests the folder.
- **Missing recorded HTTP tests (VCR)** in a new component, or for new HTTP calls in a component that already
  has recordings (a `cassettes/` folder under `tests/`, usually `tests/*/<case>/source/data/cassettes/`; PHP
  components record through a proxy, [ADR-0005](docs/adr/0005-php-http-tests-recording-proxy.md)). When the
  section `After release` says the new calls are untested because the author had no access, and how a human
  records them, report it as a suggestion ([test access](docs/testing.md#test-access)).

- **`After release` that does not fit the diff:** the section `After release` of a description says what a
  component change does in production once released
  ([ADR-0010](docs/adr/0010-production-effect-change-states-release-owns.md)). Report it when it says nothing changes
  while the diff changes what a job does or what the image holds, when "this PR releases nothing" is its reason, or
  when it is a general sentence that would fit any pull request.
- **A release summary that does not fit the release:** a PR that raises `version` answers every item of its
  `Release summary` ([release](docs/release.md#release-summary)). Report "verified" with nothing that shows it, the
  same sentence under every item, and "nothing changes" for a listed change that alters what the image holds.

- **Recordings that are not anonymized:** a pull request that adds or changes recordings (cassettes, recorded
  logs, expected outputs) must not bring real data of the recorded account into the repository. Clearly made-up
  values are fine; report a value when you cannot tell. Also report an absolute home path with an OS user name
  (`/home/<name>/`, `/Users/<name>/`, `C:\Users\<name>\`) in a new or changed recording.

## Report as a suggestion, never as a bug

- Missing VCR or other tests in a component that has none, when the pull request adds no new HTTP calls.
- Gaps against [the component standards](docs/component-standards.md) in code the pull request does not change.
- A weaker `commands.verify` in `component.yml`: say what no longer runs; the author decides.

## Do not review

- Generated tool adapters: `.claude/agents/`, `.claude/skills/`, `.codex/`, `.agents/`.
- Lock files and recorded cassettes, except for secrets, personal data or values that are not anonymized in them.
- Vendored API specifications (`api-spec.json` and similar).
- Release mechanics: the root CI publishes on a raised `version`; a human asks for every release. What a change
  does after its release, and what a release PR answers in its `Release summary`, is not release mechanics: see
  *Report as a bug*.
