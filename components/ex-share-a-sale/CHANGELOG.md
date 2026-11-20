# Changelog

## Unreleased

- Removed the committed local data folder (it is now gitignored). No change to the component.
- Build fix: the base image is now `python:3.7-slim` (was `python:3.7.2-slim`, whose Debian 9 package sources no longer work), so the image builds again. Not released by this change.
- Removed two data files from the component folder (`activity_details.csv`, `activity_summary.csv`); the component does not use them.
