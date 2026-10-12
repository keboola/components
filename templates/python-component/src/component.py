"""{{title}} component: the entry point and the run logic. Replace the example in `run` with the real work."""

import csv
import logging
import sys

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from configuration import Configuration

logger = logging.getLogger(__name__)


class Component(ComponentBase):
    def run(self) -> None:
        params = Configuration(**self.configuration.parameters)
        if params.debug:
            logging.getLogger().setLevel(logging.DEBUG)

        # Example: write one table. The manifest names the columns, so the CSV has no header row.
        columns = ["id", "message"]
        table = self.create_out_table_definition("greetings.csv", schema=columns, incremental=True, primary_key=["id"])
        with open(table.full_path, "w", encoding="utf-8", newline="") as out_file:
            writer = csv.DictWriter(out_file, fieldnames=columns)
            for i in range(1, params.repeat + 1):
                writer.writerow({"id": i, "message": params.greeting})
        self.write_manifest(table)
        logger.info("Wrote %d row(s) to %s", params.repeat, table.name)

        # State carries over to the next run (data/in/state.json).
        self.write_state_file({"last_repeat": params.repeat})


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
