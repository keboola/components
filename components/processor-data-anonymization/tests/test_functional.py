import os
import shutil
import unittest
import logging

from datadirtest import DataDirTester


class TestComponent(unittest.TestCase):

    def test_functional(self):
        logging.info('Running functional tests')
        os.environ['KBC_STACKID'] = 'connection.keboola.com'
        os.environ['KBC_PROJECT_FEATURE_GATES'] = 'queuev2'
        functional_tests = DataDirTester()
        functional_tests.run()

    def test_functional_7z(self):
        logging.info('Running functional tests with a .7z sliced table')
        # Every run of the component registers the .7z and .gz formats with shutil, and a second registration in the
        # same process fails; a platform job runs the component once. Start from a clean registry here.
        for name in ('7zip', 'gz'):
            if name in [f[0] for f in shutil.get_unpack_formats()]:
                shutil.unregister_unpack_format(name)
        os.environ['KBC_STACKID'] = 'connection.keboola.com'
        os.environ['KBC_PROJECT_FEATURE_GATES'] = 'queuev2'
        functional_tests = DataDirTester(data_dir='./tests/functional_7z')
        functional_tests.run()

    def test_functional_types(self):
        logging.info('Running functional tests with dtypes')
        os.environ['KBC_DATA_TYPE_SUPPORT'] = 'authoritative'
        functional_tests = DataDirTester(data_dir='./tests/functional_dtypes')
        functional_tests.run()


if __name__ == "__main__":
    unittest.main()
