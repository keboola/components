"""ECB Currency Rates: copies one prepared exchange-rate table from Keboola's shared data project.

The rates are maintained in a shared data project per stack; the stack parameters hold its URL and a read token.
The run exports the selected table into `out/tables/<table name>` with a header row and no manifest, so the
platform's default bucket decides the destination (`in.c-keboola-ex-currency-<config id>.<table name>`).
"""

import logging
import sys

from keboola.component.base import ComponentBase, sync_action
from keboola.component.exceptions import UserException

from configuration import Configuration, SourceProject
from storage_export import StorageExporter, TableNotFound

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

# Read by keboola.datadirtest when it records or replays; it has imported keboola.vcr by then. keboola.vcr also
# ships in the production image (a keboola-component dependency) but costs about 20 MB of the app's 100 MB, so a
# normal run never imports it.
VCR_SANITIZERS = []
if "keboola.vcr" in sys.modules:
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


class Component(ComponentBase):
    def run(self) -> None:
        params = Configuration(**self.configuration.parameters)
        if params.dataset not in DATA_SETS:
            raise UserException(f"Dataset {params.dataset} is not a known dataset.")

        logger.info("Getting dataset %s.", params.dataset)
        source = SourceProject(**self.configuration.image_parameters)
        try:
            StorageExporter(source.storage_url, source.storage_token).export_table(params.dataset, self.tables_out_path)
        except TableNotFound:
            raise UserException(f"Dataset {params.dataset} is not a known dataset.") from None
        logger.info("Dataset obtained.")

    @sync_action("list")
    def list_data_sets(self) -> dict:
        return {"datasets": {table_id: {"id": table_id, **data_set} for table_id, data_set in DATA_SETS.items()}}


if __name__ == "__main__":
    try:
        Component().execute_action()
    except UserException as e:
        logger.error(str(e))
        sys.exit(1)
    except Exception:
        logger.exception("Component failed with an unexpected error")
        sys.exit(2)
