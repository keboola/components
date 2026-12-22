# Changelog

## Unreleased

- Links in the Developer Portal texts lead to this folder in keboola/components instead of the archived old repo (the portal gets them without a release).
- Released from this repo again: the writer `keboola.wr-kafka` is no longer held, and each app keeps its own version (extractor 0.0.7, writer 0.0.5, both the live tags). The writer code here is the code of its live tag 0.0.5, which the old repo built from its git tag 0.0.6; the only change since then is two log lines in the shared consumer, which the writer does not use. This change releases nothing. (CFTL-1042)
- CI runs the tests of both apps again (it ran none).
- Catch-up: the folder now holds the code of the live ex-kafka tag 0.0.7 (the extractor no longer logs every consumed message). Version set to the live tag; nothing new is released.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
