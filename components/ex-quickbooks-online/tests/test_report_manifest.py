"""Report tables keep one row per period unless the user opts in to replacing them."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC_DIR)

import report_mapping as report_mapping_module  # noqa: E402
from report_mapping import ReportMapping  # noqa: E402

REPORT = {
    "Header": {"Time": "2026-02-01T00:00:00-08:00", "ReportName": "GeneralLedger", "StartPeriod": "2026-01-01", "EndPeriod": "2026-01-31"},
    "Columns": {"Column": []},
    "Rows": {},
}


class TestReportManifest(unittest.TestCase):
    def _manifest(self, **kwargs):
        with tempfile.TemporaryDirectory() as out_dir:
            with mock.patch.object(report_mapping_module, "DEFAULT_FILE_DESTINATION", out_dir + "/"):
                ReportMapping(endpoint="GeneralLedger", data=REPORT, accounting_type="accrual", **kwargs)
                with open(os.path.join(out_dir, "GeneralLedger_accrual.csv.manifest")) as f:
                    return json.load(f)

    def test_report_is_incremental_per_period_by_default(self):
        self.assertEqual(
            {"incremental": True, "primary_key": ["ReportName", "StartPeriod", "EndPeriod"]}, self._manifest()
        )

    def test_replace_report_tables_writes_full_load_manifest(self):
        manifest = self._manifest(incremental=False)
        self.assertFalse(manifest["incremental"])
        self.assertEqual(["ReportName", "StartPeriod", "EndPeriod"], manifest["primary_key"])


if __name__ == "__main__":
    unittest.main()
