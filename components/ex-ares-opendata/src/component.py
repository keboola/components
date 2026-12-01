"""ARES open data extractor: the public register from the Ministry of Justice open data plus ARES change lists."""

import csv
import logging
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from client import Client
from configuration import Configuration
from legal_forms import REJSTRIK_BY_FORM
from parser import TABLE_COLUMNS, Stats, parse_gz

logger = logging.getLogger(__name__)

TZ = ZoneInfo("Europe/Prague")
CHANGE_SET_COLUMNS = ["ICO", "CHANGE_DT", "DATASET_UPDATED"]


def today() -> date:
    return datetime.now(TZ).date()


NEW_SOURCE_MESSAGE = (
    "The old ARES data source no longer exists. The component now loads the public register from the "
    "Ministry of Justice open data (https://dataor.justice.cz/), and some columns changed: "
    "`aktualizace_db` and `datum_vypisu` hold the day of the run, `cas_vypisu` is empty, `rejstrik` is derived "
    "from the legal form, the address JSON (`sidlo`, `adresa`, `bydliste`) no longer has `ruianKod`, `mop`, "
    "`dorucovaciCislo` and `skrytyUdaj` and `stat` may hold a country name, branches no longer have their own rows, "
    "`CHANGE_DT` of `ico_change_set` is the release date of the ARES batch, and the data refreshes daily. "
    'To continue, open the configuration, make sure the checkbox "I understand that the data source and some '
    'columns changed" (parameter `confirm_new_source`) is ticked (the form may show it ticked already), save the '
    "configuration and run the component again."
)


class Component(ComponentBase):
    def __init__(self, client: Client | None = None, tmp_dir: str | None = None):
        super().__init__()
        self.client = client or Client()
        self.tmp_dir = tmp_dir

    @staticmethod
    def _should_vcr_record() -> bool:
        # The SDK records every HTTP response of a platform debug job into a cassette. Here that would hold the
        # whole register (0.5 GB, personal data) in memory and in the job's files, so debug jobs do not record.
        return False

    def run(self) -> None:
        params = Configuration(**self.configuration.parameters)
        if not params.confirm_new_source:
            raise UserException(NEW_SOURCE_MESSAGE)
        if params.debug:
            logging.getLogger().setLevel(logging.DEBUG)
        if params.ares_url:
            logger.info("ares_url is no longer used; data comes from the public register open data")

        Path(self.tables_out_path).mkdir(parents=True, exist_ok=True)  # the platform creates it; a local run may not
        run_date = today()
        if self._loaded_on(run_date):
            logger.info("snapshot of %s already loaded today", run_date.isoformat())
        else:
            self._load_snapshot(run_date)
        self._write_change_set(run_date)
        self.write_state_file({"last_update": run_date.isoformat()})
        logger.info("Finished")

    def _loaded_on(self, run_date: date) -> bool:
        raw = self.get_state_file().get("last_update")
        try:
            return date.fromisoformat(str(raw)) >= run_date
        except ValueError:
            return False

    def _load_snapshot(self, run_date: date) -> None:
        snapshot_date = run_date.isoformat()
        datasets = self.client.list_datasets()
        logger.info("Catalog: %d datasets of the year %d", len(datasets), datasets[0].year)
        tables = {name: self.create_out_table_definition(f"{name}.csv", schema=cols, incremental=False)
                  for name, cols in TABLE_COLUMNS.items()}  # fmt: skip
        totals = Stats()
        started = time.monotonic()
        try:
            with ExitStack() as stack, tempfile.TemporaryDirectory(dir=self.tmp_dir) as tmp:
                writers = {
                    name: csv.writer(stack.enter_context(open(t.full_path, "w", encoding="utf-8", newline="")))
                    for name, t in tables.items()
                }
                total_bytes = 0
                for dataset in datasets:
                    rejstrik = REJSTRIK_BY_FORM.get(dataset.form)
                    if rejstrik is None:
                        logger.warning("Skipping dataset %s: legal form %s is not mapped", dataset.name, dataset.form)
                        continue
                    path = Path(tmp) / f"{dataset.name}.xml.gz"
                    size = self.client.download(dataset, path)
                    stats = Stats()
                    for table, row in parse_gz(str(path), rejstrik, snapshot_date, stats):
                        writers[table].writerow(row)
                    path.unlink()
                    total_bytes += size
                    totals.subjects += stats.subjects
                    totals.skipped_no_ico += stats.skipped_no_ico
                    totals.firmy += stats.firmy
                    totals.fosoby += stats.fosoby
                    totals.posoby += stats.posoby
                    logger.info(
                        "%s: %d bytes, %d subjects, rows: firmy %d, fosoby %d, posoby %d",
                        dataset.name,
                        size,
                        stats.subjects,
                        stats.firmy,
                        stats.fosoby,
                        stats.posoby,
                    )
        except BaseException:
            for t in tables.values():  # never leave a partial table behind
                Path(t.full_path).unlink(missing_ok=True)
            raise
        for t in tables.values():
            self.write_manifest(t)
        logger.info(
            "Total: %d bytes, %d subjects (%d without ICO skipped), rows: firmy %d, fosoby %d, posoby %d, in %.0f s",
            total_bytes,
            totals.subjects,
            totals.skipped_no_ico,
            totals.firmy,
            totals.fosoby,
            totals.posoby,
            time.monotonic() - started,
        )

    def _write_change_set(self, run_date: date) -> None:
        batches = self.client.list_batches()
        rows: set[tuple[str, str]] = set()
        skipped = 0
        for batch in batches:
            for ico in self.client.batch_icos(batch):
                if len(ico) == 8 and ico.isdigit():
                    rows.add((ico, batch.released))
                else:
                    skipped += 1
        table = self.create_out_table_definition(
            "ico_change_set",
            schema=CHANGE_SET_COLUMNS,
            primary_key=["ICO", "CHANGE_DT"],
            incremental=False,
            is_sliced=True,  # as before: a folder `ico_change_set/` with the slice inside
        )
        Path(table.full_path).mkdir(parents=True, exist_ok=True)
        with open(Path(table.full_path) / "ico_change_set.csv", "w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            for ico, released in sorted(rows):
                writer.writerow([ico, released, run_date.isoformat()])
        self.write_manifest(table)
        logger.info(
            "Change set: %d batches, %d rows, %d changes without an ICO skipped", len(batches), len(rows), skipped
        )


if __name__ == "__main__":
    try:
        Component().execute_action()
    except UserException as e:
        logger.error(str(e))
        sys.exit(1)
    except Exception:
        logger.exception("Component failed with an unexpected error")
        sys.exit(2)
