import unittest
import mock
import os
from freezegun import freeze_time

from component import Component

# Real-platform runtime: with KBC_STACKID set the library honours KBC_DATA_TYPE_SUPPORT and
# populates TableDefinition.name from the input manifest "name" (the Storage object name).
KBC_RUNTIME_ENV = {
    "KBC_STACKID": "connection.keboola.com",
    "KBC_PROJECT_FEATURE_GATES": "queuev2",
    "KBC_DATA_TYPE_SUPPORT": "authoritative",
}

MANIFEST_NAME_DATADIR = os.path.join(os.path.dirname(__file__), "fixtures", "manifest-name")


class TestComponent(unittest.TestCase):
    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {"KBC_DATADIR": "./non-existing-dir"})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()


class TestInputTableMatching(unittest.TestCase):
    # The input-mapping destination is the on-disk file name (e.g. "cashier-data.csv"), but
    # TableDefinition.name holds the Storage object name (e.g. "cashier-data"). Input tables
    # must be matched by their file name, otherwise the lookup fails with "Table ... not found.".
    @freeze_time("2010-10-10")
    @mock.patch.dict(os.environ, {**KBC_RUNTIME_ENV, "KBC_DATADIR": MANIFEST_NAME_DATADIR})
    def test_input_matched_by_destination_filename_when_manifest_has_name(self):
        comp = Component()
        params = comp.get_in_table_params("cashier-data.csv")
        self.assertEqual(os.path.basename(params.path), "cashier-data.csv")


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
