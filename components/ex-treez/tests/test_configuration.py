import json
import os
import tempfile
import unittest
from unittest import mock

from keboola.component.exceptions import UserException

from component import Component
from configuration import Configuration


def _parameters(sync_mode=None):
    sync_options = {"date_from": "1 month ago", "date_to": "now"}
    if sync_mode is not None:
        sync_options["sync_mode"] = sync_mode
    return {
        "authorization": {"dispensary_name": "test", "#client_id": "dummy", "#api_key": "dummy"},
        "endpoints": {"customers": True},
        "sync_options": sync_options,
    }


class TestSyncMode(unittest.TestCase):

    def test_full_sync_is_not_incremental(self):
        self.assertFalse(Configuration(**_parameters("full_sync")).sync_options.is_incremental)

    def test_missing_sync_mode_defaults_to_full_sync(self):
        self.assertFalse(Configuration(**_parameters()).sync_options.is_incremental)

    def test_incremental_from_form_is_incremental(self):
        self.assertTrue(Configuration(**_parameters("incremental")).sync_options.is_incremental)

    def test_incremental_sync_is_incremental(self):
        self.assertTrue(Configuration(**_parameters("incremental_sync")).sync_options.is_incremental)

    def test_unknown_sync_mode_fails(self):
        with self.assertRaises(UserException):
            Configuration(**_parameters("delta"))


class TestSyncModeReachesOutput(unittest.TestCase):

    def _run(self, sync_mode):
        with tempfile.TemporaryDirectory() as data_dir:
            os.makedirs(os.path.join(data_dir, "out"))
            with open(os.path.join(data_dir, "config.json"), "w") as f:
                json.dump({"parameters": _parameters(sync_mode)}, f)
            with mock.patch.dict(os.environ, {"KBC_DATADIR": data_dir}), \
                    mock.patch("component.TreezAPIClient"), \
                    mock.patch("component.write_output_table_if_data") as write_table:
                Component().run()
        return write_table.call_args.kwargs["incremental"]

    def test_full_sync_writes_full_load(self):
        self.assertFalse(self._run("full_sync"))

    def test_incremental_writes_incremental_load(self):
        self.assertTrue(self._run("incremental"))

    def test_incremental_sync_writes_incremental_load(self):
        self.assertTrue(self._run("incremental_sync"))


if __name__ == "__main__":
    unittest.main()
