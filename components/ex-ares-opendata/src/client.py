"""HTTP access: the Ministry of Justice open data catalog and files, and the ARES change notifications."""

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

import requests
import urllib3

logger = logging.getLogger(__name__)

JUSTICE_URL = "https://dataor.justice.cz"
ARES_URL = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest"

DATASET_NAME = re.compile(r"^(?P<form>[a-z0-9_]+)-actual-(?P<court>[a-z_]+)-(?P<year>\d{4})$")
YEAR_GUARD = 0.9  # the newest year must have at least this share of the datasets of the year before


class DownloadError(Exception):
    """A request or a download failed after all retries."""


@dataclass(frozen=True)
class Dataset:
    name: str
    form: str
    year: int


@dataclass(frozen=True)
class Batch:
    number: int
    released: str  # YYYY-MM-DD
    changes: int


class Client:
    def __init__(
        self,
        justice_url: str = JUSTICE_URL,
        ares_url: str = ARES_URL,
        connect_timeout: float = 30,
        read_timeout: float = 300,
        retries: int = 3,
        backoff: float = 5,
    ):
        self.justice_url = justice_url.rstrip("/")
        self.ares_url = ares_url.rstrip("/")
        self.timeout = (connect_timeout, read_timeout)
        self.retries = retries
        self.backoff = backoff
        self.session = requests.Session()

    def _retry(self, what: str, action):
        """Run `action()`; retry on timeouts, 5xx and short bodies with growing waits, then raise DownloadError."""
        last: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                return action()
            except (requests.ConnectionError, requests.Timeout, urllib3.exceptions.HTTPError, _Retryable) as e:
                last = e
                logger.warning("%s failed (attempt %d of %d): %s", what, attempt, self.retries, type(e).__name__)
                if attempt < self.retries:
                    time.sleep(self.backoff * attempt)
        raise DownloadError(f"{what} failed after {self.retries} attempts: {type(last).__name__}")

    def _check(self, response: requests.Response, what: str) -> None:
        if response.status_code >= 500:
            raise _Retryable(f"{what}: HTTP {response.status_code}")
        if response.status_code >= 400:
            raise DownloadError(f"{what}: HTTP {response.status_code}")

    # --- Ministry of Justice open data -------------------------------------------------------------------------

    def list_datasets(self) -> list[Dataset]:
        """All `*-actual-*` datasets of the newest year (see `choose_year`), never a mix of years."""

        def action():
            r = self.session.get(f"{self.justice_url}/api/3/action/package_list", timeout=self.timeout)
            self._check(r, "catalog")
            return r.json()["result"]

        names = self._retry("catalog", action)
        datasets = []
        for name in names:
            m = DATASET_NAME.match(name)
            if m:
                datasets.append(Dataset(name, m["form"], int(m["year"])))
        return choose_year(datasets)

    def download(self, dataset: Dataset, target: Path) -> int:
        """Download `<dataset>.xml.gz` into `target`; return the byte count. The size must match Content-Length."""
        url = f"{self.justice_url}/api/file/{dataset.name}.xml.gz"

        def action():
            size = 0
            with self.session.get(url, stream=True, timeout=self.timeout) as r:
                self._check(r, dataset.name)
                expected = r.headers.get("Content-Length")
                with open(target, "wb") as out:
                    for chunk in r.raw.stream(1024 * 1024, decode_content=False):
                        out.write(chunk)
                        size += len(chunk)
            if expected is not None and size != int(expected):
                raise _Retryable(f"short body: {size} of {expected} bytes")
            return size

        try:
            return self._retry(f"download {dataset.name}", action)
        except BaseException:
            target.unlink(missing_ok=True)
            raise

    # --- ARES change notifications -----------------------------------------------------------------------------

    def list_batches(self) -> list[Batch]:
        def action():
            r = self.session.post(
                f"{self.ares_url}/ekonomicke-subjekty-notifikace/vyhledat",
                json={"datovyZdroj": "vr"},
                timeout=self.timeout,
            )
            self._check(r, "ARES batch list")
            return r.json()["notifikacniDavky"]

        batches = self._retry("ARES batch list", action)
        return [Batch(int(b["cisloDavky"]), str(b["datumUvolneniDavky"])[:10], int(b["pocetZmen"])) for b in batches]

    def batch_icos(self, batch: Batch) -> list[str]:
        """The `icoId` values of one batch. A list that does not match `pocetZmen` is an error."""

        def action():
            r = self.session.get(
                f"{self.ares_url}/ekonomicke-subjekty-notifikace/datovy-zdroj/vr/cislo-davky/{batch.number}",
                timeout=self.timeout,
            )
            self._check(r, f"ARES batch {batch.number}")
            return r.json()["seznamNotifikaci"]

        items = self._retry(f"ARES batch {batch.number}", action)
        if len(items) != batch.changes:
            raise DownloadError(f"ARES batch {batch.number}: {len(items)} changes listed, {batch.changes} announced")
        return [str(i["icoId"]) for i in items]


class _Retryable(Exception):
    pass


def choose_year(datasets: list[Dataset]) -> list[Dataset]:
    """Datasets of the newest year; when that year has under 90 % of the datasets of the year before, the year before."""
    by_year: dict[int, list[Dataset]] = {}
    for d in datasets:
        by_year.setdefault(d.year, []).append(d)
    if not by_year:
        raise DownloadError("the catalog lists no `*-actual-*` dataset")
    year = max(by_year)
    previous = by_year.get(year - 1, [])
    if previous and len(by_year[year]) < YEAR_GUARD * len(previous):
        logger.warning(
            "Year %d has %d datasets, year %d has %d: using %d",
            year,
            len(by_year[year]),
            year - 1,
            len(previous),
            year - 1,
        )
        year -= 1
    return sorted(by_year[year], key=lambda d: d.name)
