# Changelog

## Unreleased

- New optional row field "Report parameters": extra URL query parameters sent with every record request, so report
  evidences such as `obratova-predvaha` can get their period (`ucetniObdobi`, `koncovyMesicRok`, ...). Empty by
  default: existing configurations send the same requests as before.
