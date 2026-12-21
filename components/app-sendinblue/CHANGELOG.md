# Changelog

## Unreleased

- The logger and logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Image builds again on Debian 9 without apt (its archive keys have expired): every library has the version of the released image 0.2.9. New test: the component starts.
