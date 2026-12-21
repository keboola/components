# Changelog

## Unreleased

- When the Money S3 server cannot be reached or rejects the login, the error names only the server host and the error type; the AppId is no longer in the error, the job log or the debug log.

## 0.0.3

- The Money S3 AppId can come from the encrypted image parameter `#app_id`; the image parameter `app_id` is still read when `#app_id` is not set.
