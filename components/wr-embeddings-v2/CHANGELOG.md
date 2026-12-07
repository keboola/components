# Changelog

## Unreleased

- CI runs the lint and tests of every app again (it ran none), and the images build again: the test library `datadirtest` comes from GitHub (same version, same commit), because Bitbucket changed the archive.
- Released from this repo again: the three writers are no longer held, and each keeps its own version, equal to its live tag (pgvector 0.0.15, Pinecone 0.0.7, Qdrant 0.0.13, as in their `VERSION` files). The old repo built all three live tags from its git tag 0.0.22, which is the code in this folder, so nothing new was waiting. This change releases nothing. (CFTL-1062)
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
