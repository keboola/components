# Changelog

## Unreleased

- Import: the folder now holds the code of tag 0.1.7, the version the platform runs for `kds-team.embed-lancedb`
  (chunking, batch embeddings, a linking table). The first import took the old repository's default branch, which
  lacks this tag. No change to the running component.
- Folder renamed from `app-embeddings` to `app-embed-lancedb` to match its only app, `kds-team.embed-lancedb`.
  `component_config/` now holds the live Developer Portal texts, so a release keeps them; the links point at this
  folder. The logger stays the template `gelf`; the first release changes the portal logger from `standard` to `gelf`.
- Sample configuration: template secret values replaced by `dummy`.
- Release metadata: removed `kds-team.app-embeddings`, an app that was never released. `kds-team.embed-lancedb` is
  unchanged.
