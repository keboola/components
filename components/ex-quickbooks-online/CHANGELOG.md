# Changelog

## Unreleased

## 0.1.0

- Replace report tables: a GeneralLedger, CashFlow, ProfitAndLossDetail, TransactionList or TrialBalance report without data no longer replaces the stored table, as the option describes. A start date after the end date now fails with a user error instead of an application error (CFTL-1102).
- GeneralLedger report: new option `include_home_currency` (default off). For a company with multicurrency enabled it adds the home currency amounts (plus `currency`, `exch_rate` and the foreign amount / opening balance columns), which are empty otherwise. QuickBooks may place the new columns between the existing ones, so it is opt-in. With the option off the request is the same as before and the company preferences are not read (CFTL-811, CFTL-1102).
- GeneralLedger report: new option `include_class` (default off) adds the Class column when start and end dates are set (the request asked for the unknown `dklass_name`). QuickBooks places Class after Location, so the report columns after it move one position; configurations without the option send exactly the same request as before (CFTL-1102).
- Report dates: start and end date also accept relative dates such as `40 days ago` or `today`, as the legacy `leochan.ex-quickbooks` did. Existing values (`YYYY-MM-DD`, `PrevMonthStart`, `PrevMonthEnd`) behave as before (CFTL-1102).
- New option "Replace report tables" (`destination.replace_report_tables`, default off) overwrites the report tables on every run instead of keeping one row per period. The Load Type description now states what actually happens: data endpoint tables are always overwritten, report tables are kept per period. Default behavior unchanged (SUPPORT-18271).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
