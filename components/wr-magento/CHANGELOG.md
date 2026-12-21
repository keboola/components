# Changelog

## Unreleased

- The image builds again on Debian 9 without apt (archive keys expired): every library is pinned to the version in
  the released image 0.1.0, and a test runs the component against a local fake API (CFTL-960).
- Folder renamed from `ex-wr-magento` to `wr-magento`: it serves only the writer `kds-team.wr-magento`.
- Release metadata: removed `kds-team.ex-magento`, an app that was never released. `kds-team.wr-magento` is
  unchanged.
