# Changelog

## Unreleased

- New parameter `confirm_new_source` (checkbox). Existing configurations must confirm the new source once: until the
  box is ticked and saved, the job fails with a message that explains the changes and writes no table and no state.
- New data source: the old ARES host is gone, so every job failed. The tables `firmy`, `fosoby`, `posoby` and
  `ico_change_set` keep their columns and now come from the Ministry of Justice open data (current extracts, loaded
  once per day) and the ARES change notifications. Changed meaning: `rejstrik` is derived from the legal form;
  `aktualizace_db` and `datum_vypisu` hold the day of the run; `cas_vypisu` is empty; `typ_vypisu` is `aktualni`;
  `sidlo` has the keys `stat, obec, castObce, ulice, cisloPop, cisloOr, cisloEv, cisloTxt, psc, okres, text,
  doplnujiciText` (no `ruianKod`, `mop`, `dorucovaciCislo`, `skrytyUdaj`); `CHANGE_DT` is the release date of the
  ARES batch. The parameter `ares_url` is ignored. The image builds again (Python 3.14, uv, ruff). Not in this
  version: `version` stays 1.0.1 until a release.
- Import: the code now matches tag 1.0.1, the version the platform runs (date format hotfix, fixed progress log,
  local data folder default). The first import took the old repository's default branch, which lacks this tag. The
  folder's CI and Developer Portal files stay from that branch. No change to the running component.
- Sample configuration: the example OAuth block now holds masked placeholder values. No change to the component.
