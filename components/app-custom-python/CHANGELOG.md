# Changelog

## Unreleased

- Python packages are installed from the package index set in `pip_repositories` (image parameters or configuration parameters, the same keys as Python Transformation) instead of public PyPI. Inline packages, `requirements.txt`, `uv sync` and the script run all use it. Without `pip_repositories` nothing changes (CFTL-993).

## 0.3.17

- Git sources can be cloned over SSH from Bitbucket's new SSH host `ssh.bitbucket.org` (Bitbucket stops accepting SSH on `bitbucket.org` after 2026-12-10); its host key is now trusted next to `bitbucket.org` (SUPPORT-18181).
- Catch-up: the folder now holds the code of the live tag 0.3.16 (GitHub App authentication for git sources, selected with git.authType organization). Version set to the live tag; nothing new is released.
