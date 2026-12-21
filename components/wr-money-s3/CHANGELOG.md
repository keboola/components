# Changelog

## Unreleased

## 0.0.5

- When the Money S3 server cannot be reached or rejects the login, the error names only the server host and the error type; the AppId is no longer in the error, the job log or the debug log.

## 0.0.4

- The Money S3 AppId can come from the encrypted image parameter `#app_id`; the image parameter `app_id` is still read when `#app_id` is not set.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
