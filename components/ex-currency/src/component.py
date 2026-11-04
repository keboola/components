"""ECB Currency Rates: copies one prepared exchange-rate table from Keboola's shared data project.

The rates are maintained in a shared data project per stack; the stack parameters hold its URL and a read token.
The run exports the selected table into `out/tables/<table name>` with a header row and no manifest, so the
platform's default bucket decides the destination (`in.c-keboola-ex-currency-<config id>.<table name>`).
"""

import logging
import sys

import requests
from kbcstorage.tables import Tables
from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException

from configuration import Configuration, SourceProject

logger = logging.getLogger(__name__)

# The data sets the configuration form offers, keyed by source table ID, in the order the `list` action returns them.
DATA_SETS = {
    "in.c-ex-currency.rates": {
        "name": "Currency Rates (EUR)",
        "description": "Currency exchange rates from EUR to all other currencies",
    },
    "in.c-ex-currency.rates-gbp": {
        "name": "Currency Rates (GBP)",
        "description": "Currency exchange rates from GBP to all other currencies",
    },
    "in.c-ex-currency.rates-usd": {
        "name": "Currency Rates (USD)",
        "description": "Currency exchange rates from USD to all other currencies",
    },
}

# Read by the keboola.datadirtest scaffolder when recording. keboola.vcr is a test-only dependency, absent from the
# production image, so the import is guarded.
try:
    from keboola.vcr import DefaultSanitizer, QueryParamSanitizer

    VCR_SANITIZERS = [
        # the file detail carries temporary S3 credentials for downloading the export
        DefaultSanitizer(
            additional_sensitive_fields=[
                "#storage_token",
                "X-StorageApi-Token",
                "AccessKeyId",
                "SecretAccessKey",
                "SessionToken",
            ]
        ),
        # signed download URLs of the exported file slices
        QueryParamSanitizer(parameters=["X-Amz-Credential", "X-Amz-Signature", "X-Amz-Security-Token"]),
    ]
except ImportError:
    VCR_SANITIZERS = []


class Component(ComponentBase):
    def run(self) -> None:
        params = Configuration(**self.configuration.parameters)
        if params.dataset not in DATA_SETS:
            raise UserException(f"Dataset {params.dataset} is not a known dataset.")

        logger.info("Getting dataset %s.", params.dataset)
        try:
            # uncompressed like 1.1.1 did: Storage caches exports per option set, and the gzip and plain exports of
            # the same snapshot can list their slices in a different order, which would reorder the output rows
            self._tables().export_to_file(params.dataset, self.tables_out_path, is_gzip=False)
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                raise UserException(f"Dataset {params.dataset} is not a known dataset.") from None
            raise
        logger.info("Dataset obtained.")

    @sync_action("list")
    def list_data_sets(self) -> dict:
        return {"datasets": {table_id: {"id": table_id, **data_set} for table_id, data_set in DATA_SETS.items()}}

    def _tables(self) -> Tables:
        source = SourceProject(**self.configuration.image_parameters)
        return Tables(source.storage_url.rstrip("/"), source.storage_token)


if __name__ == "__main__":
    try:
        Component().execute_action()
    except UserException as e:
        # a problem the user can fix in the configuration: the message is shown to them
        logger.error(str(e))
        sys.exit(1)
    except Exception:
        logger.exception("Component failed with an unexpected error")
        sys.exit(2)
