# Changelog

## Unreleased

- Build: install Debian packages from archive.debian.org and pin `xdebug-3.1.6` (the last release for PHP 7.3). The image did not build. Same Composer dependencies, so no change to the component.
- Tests: the tests replay recorded Nominatim and Google Maps traffic offline through the recording proxy, so pull
  requests need no API key. The Nominatim assertions follow today's OpenStreetMap data (county empty, new region and
  country names); they failed live before. Live tests and re-recording run only when started by hand. No change to
  the component.
