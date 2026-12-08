# Changelog

## Unreleased

- `src/response.pkl` returned from the old repository: the sample booking-detail response that the `sample_data`
  mode reads. The import left it out because `.gitignore` matches it; without it a run with `sample_data` fails
  when it reads the booking details. Runs without `sample_data` do not change.
- Copy only: shortDescription updated from the live Developer Portal value, so the next release keeps the portal text instead of overwriting it. No code or behaviour change.
