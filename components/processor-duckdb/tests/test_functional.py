import os
import unittest
from unittest import mock

from datadirtest import DataDirTester
from freezegun import freeze_time

# Simulate a real Keboola (queue v2) runtime.
#
# Since keboola-component 1.6.7 the library only honours KBC_DATA_TYPE_SUPPORT when it
# detects it is running inside Keboola (KBC_STACKID present); when running "locally"
# (no KBC_STACKID) it always emits the new typed `schema` manifest. Datadir tests run
# locally, so without these variables BOTH suites would produce typed output and the
# legacy `tests/functional` fixtures would never match. Setting KBC_STACKID (+ the
# queuev2 feature gate, so write_always is not stripped as on the legacy queue) makes
# KBC_DATA_TYPE_SUPPORT authoritative again, matching how the component behaves on the
# platform.
KBC_RUNTIME_ENV = {
    "KBC_STACKID": "connection.keboola.com",
    "KBC_PROJECT_FEATURE_GATES": "queuev2",
}


class TestComponent(unittest.TestCase):
    @freeze_time("2023-04-02")
    @mock.patch.dict(os.environ, {**KBC_RUNTIME_ENV, "KBC_DATA_TYPE_SUPPORT": "none"})
    def test_functional(self):
        functional_tests = DataDirTester()
        functional_tests.run()

    @freeze_time("2023-04-02")
    @mock.patch.dict(os.environ, {**KBC_RUNTIME_ENV, "KBC_DATA_TYPE_SUPPORT": "authoritative"})
    def test_functional_types(self):
        functional_tests = DataDirTester(data_dir="./tests/functional_dtypes")
        functional_tests.run()


if __name__ == "__main__":
    unittest.main()
