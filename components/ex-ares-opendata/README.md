# ARES open data extractor

Loads the Czech public register (commercial register, associations, foundations, institutes and the other registers
kept by the courts) into four tables. The data comes from the
[Ministry of Justice open data](https://dataor.justice.cz/) (current extracts `*-actual-*` of the newest year, updated
daily). The list of changed ICOs comes from the [ARES REST API](https://ares.gov.cz/) (change notifications, source
`vr`).

**CREDITS**: The first version took the idea and the parser from
[kokes/ares_opendata](https://github.com/kokes/ares_opendata). The current parser is written for the XML schema of the
open data (`https://dataor.justice.cz/files/opendata-xml-metadata.xsd`). The open data may contain personal data: you
become the controller of the copy you load (see the terms of use on the open data site).

## Functionality

- `confirm_new_source` (boolean, default false in the code, ticked by default in the UI) must be true. Otherwise the job
  fails at once with a user error, before any download, and writes no table and no state. The old parameter `ares_url`
  is ignored (logged once); `debug` (boolean) gives verbose logs.
- Run date and snapshot date are the day of the run in Europe/Prague. State: `{"last_update": "YYYY-MM-DD"}`.
- The first run of a day downloads all `*-actual-*` datasets of the newest year (about 230 files, 0.5 GB compressed)
  one by one, and writes `firmy`, `fosoby`, `posoby`. A second run on the same day skips that and writes only
  `ico_change_set`. The data files carry no date, so a run on a later day always loads the full snapshot.
- A year is never mixed: if the newest year has fewer than 90 % of the datasets of the year before, the year before
  is used (warning in the log).
- A download is checked against `Content-Length` and retried 3 times; a failed run writes no table and no state.
- Legal forms without a mapping (see `src/legal_forms.py`) are skipped with a warning. Trust funds (`sf`, `zsf`) are not mapped on purpose: they are a separate register and the old export did not hold them.

## Upgrading from the old version

The old ARES source no longer exists, so the data and some columns changed (see the tables below). A saved
configuration, for example one with only `ares_url`, fails until you open it, tick "I understand that the data source
and some columns changed", save, and run again. After that the configuration runs as before. Check the changed
columns in your downstream flows first.

## Tables (all full load, no primary key except `ico_change_set`)

### `firmy`: one row per subject with an ICO

| Column | Value | Differs from the old export |
|---|---|---|
| `aktualizace_db`, `datum_vypisu` | day of the run | yes: the open data carries no extract date |
| `cas_vypisu` | empty | yes |
| `typ_vypisu` | `aktualni` | constant |
| `rejstrik` | `OR`, `NR`, `ROPS`, `RSVJ`, `RU` or `SR`, from the legal form of the dataset | yes: derived |
| `ico` | ICO, 8 digits | no |
| `obchodni_firma` | `nazev` | no |
| `datum_zapisu`, `datum_vymazu` | `zapisDatum`, `vymazDatum` of the subject | no |
| `sidlo` | JSON of the current seat (the entry `SIDLO` without `vymazDatum`, the newest when several) | yes: keys |

Keys of `sidlo`, `adresa` and `bydliste`: `stat`, `obec`, `castObce`, `ulice`, `cisloPop`, `cisloOr`, `cisloEv`,
`cisloTxt`, `psc`, `okres`, `text`, `doplnujiciText`; only keys that are filled. `ruianKod`, `mop`,
`dorucovaciCislo` and `skrytyUdaj` do not exist in the open data.

### `fosoby` and `posoby`: members of the bodies

Members of the statutory body (`STATUTARNI_ORGAN`), supervisory board (`DOZORCI_RADA`), control commission
(`KONTROLNI_KOMISE`) and administrative board (`SPRAVNI_RADA`). Shareholders, proxies, liquidators, insolvency
administrators and founders are not included, as in the old export. The set is the constant `ORGAN_MEMBER_KOD` in
`src/parser.py`.

- `fosoby` (natural person): `ico`, `nazev_organu`, `datum_zapisu`, `datum_vymazu`, `nazev_funkce`, `jmeno`,
  `prijmeni`, `titul_pred`, `titul_za`, `adresa`, `bydliste`.
- `posoby` (legal person): `ico`, `nazev_organu`, `datum_zapisu`, `datum_vymazu`, `nazev_funkce`, `obchodni_firma`,
  `ico_organ`, `adresa`.
- `nazev_organu` is the heading of the body, `nazev_funkce` the function of the member (else the heading of the
  member). The dates are the dates of the member entry. A member without a person is skipped.

### `ico_change_set` (sliced table, folder `ico_change_set/`, as before): primary key `ICO`, `CHANGE_DT`

ICOs of the ARES change notifications (all batches the API lists, about the last month). `CHANGE_DT` is the release
date of the batch (changed: it was the date in the name of the old file), `DATASET_UPDATED` the day of the run. Changes
of subjects without an ICO (`ARES_...`) are skipped.

## Development

```bash
tools/component verify ex-ares-opendata            # from the repository root: build, ruff, ty, tests
cd components/ex-ares-opendata && docker compose run --rm dev   # a real run against ./data (needs data/config.json)
```

Tests use synthetic data only and a local HTTP server; no real person may appear in tests, logs or this README.
