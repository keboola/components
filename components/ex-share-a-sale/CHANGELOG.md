# Changelog

## Unreleased

- The logger configuration in `component_config/` now equal the live Developer Portal, so the next release keeps the live value. Nothing changes for users.
- Before the next release: verify in the platform (base image moved from Debian 9 to Debian 12; not verified, no Share A Sale test credentials)
- Removed the committed local data folder (it is now gitignored). No change to the component.
- Build fix: the base image is now `python:3.7.17-slim-bookworm` (was `python:3.7.2-slim` on Debian 9, whose package sources no longer work), so the image builds again. pip, flake8 and every library are pinned to the versions in the live image 0.0.7; only Python (3.7.2 -> 3.7.17) and Debian (9 -> 12) differ from it. Not released by this change.
- Removed two data files from the component folder (`activity_details.csv`, `activity_summary.csv`); the component does not use them.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
