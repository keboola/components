# Changelog

## Unreleased

## 0.3.0

- A statement record with a wrong number of fields now fails the job and names the file, line and TRACE_ID.
  Before, the job succeeded and loaded the record padded on the right, so every value after the missing field
  landed one column to the left.
- The client certificate written for the run is removed also when the run fails.
- The image builds again on Debian 9 without apt (archive keys expired): every library is pinned to the version in
  the released image 0.2.0, and a test runs the component against a local fake CEB service over HTTPS (CFTL-960).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
