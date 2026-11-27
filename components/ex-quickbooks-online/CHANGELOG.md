# Changelog

## Unreleased

- GeneralLedger report: a company with multicurrency enabled now also gets the home currency amounts (plus `currency`, `exch_rate` and the foreign amount / opening balance columns), which were empty before. Single currency companies send exactly the same request as before (SUPPORT-17563).
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
