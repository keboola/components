# Changelog

## Unreleased

- GeneralLedger report: a company with multicurrency enabled now also gets the home currency amounts (plus `currency`, `exch_rate` and the foreign amount / opening balance columns), which were empty before. Single currency companies send exactly the same request as before (SUPPORT-17563).
- GeneralLedger report: the Class column is now returned when start and end dates are set (the request asked for the unknown `dklass_name` instead of `klass_name`). `klass_name` is requested last, so all other columns keep their position (SUPPORT-18271).
- Report dates: start and end date also accept relative dates such as `40 days ago` or `today`, as the legacy `leochan.ex-quickbooks` did. Existing values (`YYYY-MM-DD`, `PrevMonthStart`, `PrevMonthEnd`) behave as before (SUPPORT-18271).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
