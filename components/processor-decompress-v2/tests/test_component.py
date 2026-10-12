import unittest
import mock
import os
import tempfile
from freezegun import freeze_time

from component import Component
from keboola.component.exceptions import UserException
from configuration import ConfigurationException


class TestComponent(unittest.TestCase):
    # set global time to 2010-10-10 - affects functions like datetime.now()
    @freeze_time("2010-10-10")
    # set KBC_DATADIR env to non-existing dir
    @mock.patch.dict(os.environ, {"KBC_DATADIR": "/tmp"})
    def test_run_no_cfg_fails(self):
        with self.assertRaises(ValueError):
            comp = Component()
            comp.run()

    @mock.patch.dict(os.environ, {"KBC_DATADIR": "/tmp"})
    @mock.patch.object(
        Component, "configuration", mock.PropertyMock(return_value=mock.Mock(parameters={"zlib_window_size": "1000"}))
    )
    def test_decompress_invalid_zlib_window_size(self):
        with self.assertRaises(ConfigurationException):
            comp = Component()
            comp.run()

    def _test_invalid_compression_file(self):
        """Helper method to test invalid compression files"""
        # Create a temporary file that's not a valid compressed file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as temp_file:
            temp_file.write('"val1","val2"\n')
            temp_file_path = temp_file.name

        try:
            # Mock the component to use our temp file
            with mock.patch.object(Component, "_get_in_files", return_value=[temp_file_path]):
                with mock.patch.object(Component, "_get_out_path", return_value="/fake/path/out"):
                    with self.assertRaises(UserException):
                        comp = Component()
                        comp.run()
        finally:
            # Clean up the temp file
            os.unlink(temp_file_path)

    @mock.patch.dict(os.environ, {"KBC_DATADIR": "/tmp"})
    @mock.patch.object(
        Component, "configuration", mock.PropertyMock(return_value=mock.Mock(parameters={"compression_type": "zip"}))
    )
    def test_decompress_invalid_zip_file(self):
        self._test_invalid_compression_file()

    @mock.patch.dict(os.environ, {"KBC_DATADIR": "/tmp"})
    @mock.patch.object(
        Component, "configuration", mock.PropertyMock(return_value=mock.Mock(parameters={"compression_type": "gzip"}))
    )
    def test_decompress_invalid_gzip_file(self):
        self._test_invalid_compression_file()

    @mock.patch.dict(os.environ, {"KBC_DATADIR": "/tmp"})
    @mock.patch.object(
        Component, "configuration", mock.PropertyMock(return_value=mock.Mock(parameters={"compression_type": "snappy"}))
    )
    def test_decompress_invalid_snappy_file(self):
        self._test_invalid_compression_file()


if __name__ == "__main__":
    # import sys;sys.argv = ['', 'Test.testName']
    unittest.main()
