# Changelog

## Unreleased

## 1.0.6

- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
- Help text: the "Custom fields" form field and the README explain `<field>_showAs` (readable label of a relation or
  enum field) and `<field>_ref`. Text only; extraction does not change.

## 1.0.5

- New optional row field "Report parameters": extra URL query parameters sent with every record request, so report
  evidences such as `obratova-predvaha` can get their period (`ucetniObdobi`, `koncovyMesicRok`, ...). Empty by
  default: existing configurations send the same requests as before.
