# Changelog

## Unreleased

- Build: the image builds again. keboola/syrup-php-client (its GitHub repository was deleted) is installed from `lib/syrup-php-client`, the exact code of the locked commit; Debian packages come from archive.debian.org. No change to the component.
- Tests: the datadir tests replay recorded HTTP traffic offline through the recording proxy; CI runs them on pull requests.
- CI: test settings point at the shared CI test project 2703.
