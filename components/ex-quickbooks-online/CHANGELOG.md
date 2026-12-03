# Changelog

## Unreleased

- An expired or revoked QuickBooks sign-in (`invalid_grant`) now fails the job as a user error that asks to authorize the account again, not as an internal error.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
