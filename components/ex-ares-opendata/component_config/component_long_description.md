Extractor of the Czech public register, built on the [Ministry of Justice open data](https://dataor.justice.cz/) of the public register (current extracts of all legal forms) and the change notifications of the [ARES REST API](https://ares.gov.cz/).

- Four tables: `firmy` (subjects with their seat), `fosoby` (natural persons in statutory, supervisory, control and administrative bodies), `posoby` (legal persons in those bodies), `ico_change_set` (ICOs changed in ARES, by release date).
- The open data is updated daily. The extractor downloads the full snapshot once per day: another run on the same day only refreshes `ico_change_set`.
- One setting: the checkbox `confirm_new_source`. Existing configurations must tick it once; without it the job fails and loads nothing. The old parameter `ares_url` is ignored.
- Every table is loaded in full mode.

The data contains personal data of natural persons (names, titles, addresses). You become the controller of the copy you load: check the [terms of use](https://dataor.justice.cz/) and the data protection rules before you use it.
