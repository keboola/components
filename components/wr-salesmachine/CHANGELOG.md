# Changelog

## Unreleased

- Removed the committed local data folder (it is now gitignored). No change to the component.
- Build fix: the base image is now `python:3.7.17-slim-bookworm` (was `python:3.7.2-slim`, whose Debian 9 package sources no longer work), and every dependency is pinned to the version in the live image 0.0.3, so the image builds again. Compared with the live image only Python (3.7.2 -> 3.7.17) and the OS (Debian 9 -> Debian 12) differ; all libraries are the same. Not released by this change.
- Before the next release: verify in the platform (base image moved from Debian 9 to Debian 12; not verified, no Salesmachine test account; it is a writer, use a test account, never a customer one).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
