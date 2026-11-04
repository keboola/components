# Changelog

## Unreleased

- Build: install Debian packages from archive.debian.org, pin the PHP extension to `mailparse-3.1.3` (the last release for PHP 7.2) and install Composer 1 (the lock file needs it). The image did not build. Same PHP and Composer dependencies, so no change to the component.
- Tests: the functional tests replay recorded S3 and DynamoDB traffic offline through the recording proxy, so pull
  requests need no AWS credentials. With the proxy, `uniqid()` and `rand()` give fixed values per test (test code
  only), so a replay sends the same requests as the recording. Live tests and re-recording run only when started by
  hand. No change to the component.
