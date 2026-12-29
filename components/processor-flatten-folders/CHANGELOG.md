# Changelog

## Unreleased

- Image builds again with PHP 8.2.3, the PHP that `php:8-cli` gave when the released image 1.2.0 was built
  (2023-03-10), instead of the newest PHP 8. Libraries unchanged (same composer.lock).
- Copy only: shortDescription added, longDescription added from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
