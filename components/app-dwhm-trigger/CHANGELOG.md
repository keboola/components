# Changelog

## Unreleased

- Removed the committed local data folder (it is now gitignored). No change to the component.
- Fixed the sample configuration: it showed the parameters of a different component.
- Build fix: the base image is now `python:3.7-slim` (was `python:3.7.2-slim`, whose Debian 9 package sources no longer work), so the image builds again. Not released by this change.
- Build fix: the Storage client library is pinned to 0.10.0, the last version that supports Python 3.7.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
