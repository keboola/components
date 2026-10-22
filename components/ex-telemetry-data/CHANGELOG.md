# Changelog

## Unreleased

### Removed

- **Snowflake password authentication for the telemetry database.** Snowflake is deprecating username/password
  logins, so the component now connects only with a key pair (`#privateKey` in `image_parameters.db`); a stack
  whose image parameters still carry only `#password` fails with `"privateKey" must be set.` The credentials are
  Keboola-managed image parameters, not user configuration, so no customer configuration changes (DMD-873).
