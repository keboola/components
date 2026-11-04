# ADR-0005: PHP components test HTTP APIs through a recording proxy

- **Status:** Proposed
- **Date:** 2026-11-04
- **Issue / PR:** pilot PR for `components/ex-onedrive`
- **Supersedes:** none

## Context

About 30 PHP components test against live HTTP APIs. Their tests need OAuth tokens and API keys that expire (the
ex-onedrive CI token dies about every 90 days), cannot run on pull requests from agents, and cannot run offline.
Python components already replay recorded traffic (`keboola.vcr` cassettes, `keboola.datadirtest`), and the
cassette check and the cassette validator agent work on that format.

PHP datadir tests (`keboola/datadir-tests`) run the component as a separate `php src/run.php` process. An in-process
VCR library cannot see that traffic. Hard rule 1 (backward compatibility) and hard rule 5 (each component keeps its
toolchain) also argue against changing component code only to make it testable.

## Decision

- A record/replay HTTPS proxy, `keboola.vcr.proxy` (a mitmproxy addon in keboola/python-vcr-tests), runs as a
  sidecar container. It writes and reads the keboola.vcr cassette format and runs the keboola.vcr sanitizers.
  Replay is offline: no upstream connection, and a request without a recorded answer fails the case.
- The PHP side is keboola/php-vcr-tests, a dev dependency with one trait for the datadir test class. It starts the
  cassette of each case (`<case>/source/data/cassettes/requests.json`) and stops it after the component ran.
- Per folder: `tests/vcr.json` declares the secret env vars and the sanitizers; `docker-compose.yml` adds the `vcr`
  and `tests-vcr` services. `src/` and `Dockerfile` do not change.
- Pull requests replay offline with no secrets. A developer with credentials records locally in the folder's
  compose stack. Where the credentials exist only as GitHub environment secrets (`ci-<folder>`, a migration
  leftover), a `workflow_dispatch` job records instead, sanitizes inside the job and uploads only the cassettes.
  Live tests run only by hand; no scheduled live runs.

## Considered and rejected

- **php-vcr (in-process VCR for PHP):** cannot reach the component subprocess without a wrapper in the component's
  entry point, cannot redact response bodies (php-vcr issue 503), and supports PHP 7.4 only on an old line. Several
  components still run PHP 7.4.
- **Hand-written mocks or WireMock stubs:** they repeat what the author assumed, not what the API returns, and they
  bring a second format the cassette checks do not read.
- **Hoverfly or WireMock in record mode:** they work as proxies, but they store their own formats, so the
  sanitizers, the cassette check and the validator would need a second implementation.
- **Keep live tests on every pull request:** needs secrets on agent pull requests, fails when tokens expire, and
  makes CI depend on third-party uptime.
- **Port every PHP component to Python first:** the long-term direction, but 1 to 3 days per component and risky
  without a safety net. The proxy cassettes recorded from the PHP version are that safety net: a port must replay
  them with identical output.

## Consequences

- An agent can change and fully test a PHP HTTP component without credentials.
- Each further component needs: the dev dependency, the trait, `tests/vcr.json`, the two compose services, a CI
  workflow, and a snapshot for any test set-up that calls the API from the PHPUnit process (fixture uploads).
- Limits: an HTTP client must honour `HTTPS_PROXY` and use the system CA store (an SDK that sets its own `proxy` or
  pins a CA needs a test-side workaround); the proxy does not freeze time, so date-dependent requests need pinned
  test configs; binary bodies are stored as they are, without sanitizing.
- Database components (Snowflake, Redshift, Teradata) are not HTTP and stay on live tests run by hand.
- A platform debug job cannot be recorded: the platform runs only the component image, without the proxy.
- Follow-ups: release keboola.vcr and php-vcr-tests and pin those versions; move the per-folder workflow into the
  unified component CI; extend `tools/component cassettes` to scan `tests/datadir/*/expected/`.
