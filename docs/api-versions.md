# API versions

Vendors retire API versions on their own schedule. `tools/component api-versions <folder>...` answers one question:
does an announced end of life touch this component, and which version do we call?

Nothing is declared. The data file holds addresses and one search rule; the version is derived from the component's
source on every run, because a written-down version rots.

## What a run does

For each watch group the command

1. searches the component's source for our version (the `find` rule) and prints every `path:line` it came from;
   with several versions the lowest counts, because a retirement hits the oldest live one first;
2. fetches the watch addresses (public HTTPS pages only) and keeps the rows of our version from the lifecycle tables;
3. prints a verdict and what it is based on;
4. records the observation under `.dev/api-versions/<app-id>.json` (local, gitignored; five fields:
   version, source hash, repo sha, seen, since). A group is recorded only when its verdict is not `indeterminate`.

It reads components and writes nothing outside `.dev/`. `--json` prints the same as data.

## Verdicts

| Verdict | When |
|---|---|
| `ok` | our version was found, a lifecycle table was parsed, no end of life within 180 days (or none published) |
| `alert` | an end of life within 180 days or past, or our version is missing from a vendor lifecycle table |
| `indeterminate` | no version derived, an address unreachable or empty, or no lifecycle table parsed |

`ok` is never printed for a source the tool could not parse: a false "all fine" has no signature and the deadline
arrives anyway. An end-of-life cell that is not empty but cannot be read as a date ("TBD", an ambiguous `01/02/2026`)
is `indeterminate`, never "none published". `alert` wins over `indeterminate` when both apply.
End-of-life dates come from table columns whose header has the word
sunset, end, retire, expire, deprecate or support (and the `want` terms). When a table has both an active (bugfix)
support and a security support column, only the security one counts. A month without a day counts as its first
day (`Q1 2027` as 1 January, `2028-10` as 1 October 2028), `31.12.2026` is day.month.year, and a slash date only
when one side cannot be a month. A relative cell (`3 years, 10 months ago`, `in 2 months`) is resolved against the
run date by the stated amount, never rounded away from today, so imprecision can only move a group toward `alert`.
A cell that is exactly a status word counts too: `unsupported`, `end of life`, `eol`, `retired`, `sunset`,
`deprecated` give `alert`; `security`, `bugfix`, `supported`, `stable`, `active`, `current`, `prerelease`, `feature`
carry no date and need a dated end of life in the same row (else `indeterminate`). Any other word is not understood.
A page that states a minimum supported version per client instead of a row per version is a floor table
(see `floor` below). Our version below the minimum is `alert`; at or above, with the row read, `ok` (any dated end of
life still applies). A minimum that starts later (`3.5.0 (as of January 2, 2027)`) counts as an end of life on that
date. A table or row that is missing, ambiguous or not a version (`None (preview)`) is `indeterminate`, never `ok`.
Filing a ticket on `alert` is not part of this tool.

## Data format

`tools/api-versions/<app-id>.json`, found through the app IDs in the folder's `component.yml`. Only these keys:

```json
{
  "component_id": "keboola.ex-google-ads",
  "watch": {
    "Google Ads API": {
      "find": "GoogleAds\\\\(?:Lib\\\\)?V(\\d+)\\\\",
      "urls": [
        {"url": "https://developers.google.com/google-ads/api/docs/sunset-dates", "want": "api version,sunset date"},
        "https://developers.google.com/google-ads/api/docs/release-notes"
      ]
    }
  }
}
```

- A group per vendor calendar: one constant in our code can sit on two calendars with different dates.
- `find`: regex, group 1 is the version, searched in the component's tracked source (not tests, docs, lock files; `requirements*.txt` is searched, other
  `.txt` files are not).
  Without it the group is `indeterminate`: use that for a version that lives in a library, not in this repo.
- `urls`: a string (reachability, and feed items that mention our version) or an object with `want`, a comma list of
  table headers or JSON keys that mark the lifecycle table. A row is ours when one of its cells is the version
  itself (`v25` or `v25.1` for 25), not prose that mentions it. Instead of `want`, an object can carry `floor`: the
  name of the client row (cell text, case-insensitive) in a table with a "minimum" column, for example
  `{"url": "https://docs.snowflake.com/en/release-notes/requirements", "floor": "ODBC Driver"}`. It needs a numeric
  version from `find`.
- No version field and no repository field: both are derived.

## Rules

- Never change a watch address or a `find` rule without review. A wrong address fails like the dead one it replaced,
  and nobody notices. If a page moved, propose the new address and say why it is the right one.
- Recording refuses a group that is not in `watch`, and a run that observed nothing never overwrites a good record.
- Lifecycle pages are public vendor pages; add only those. No credentials, no private addresses.
