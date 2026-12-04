# Changelog

## Unreleased

- GeneralLedger report: a company with multicurrency enabled now also gets the home currency amounts (plus `currency`, `exch_rate` and the foreign amount / opening balance columns), which were empty before. Single currency companies send exactly the same request as before (SUPPORT-17563).
- GeneralLedger report: new option `include_class` (default off) adds the Class column when start and end dates are set (the request asked for the unknown `dklass_name`). QuickBooks places Class after Location, so the report columns after it move one position; configurations without the option send exactly the same request as before (SUPPORT-18271).
- Report dates: start and end date also accept relative dates such as `40 days ago` or `today`, as the legacy `leochan.ex-quickbooks` did. Existing values (`YYYY-MM-DD`, `PrevMonthStart`, `PrevMonthEnd`) behave as before (SUPPORT-18271).
- New option "Replace report tables" (`destination.replace_report_tables`, default off) overwrites the report tables on every run instead of keeping one row per period. The Load Type description now states what actually happens: data endpoint tables are always overwritten, report tables are kept per period. Default behavior unchanged (SUPPORT-18271).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
