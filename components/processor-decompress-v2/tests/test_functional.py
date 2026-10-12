import unittest

from datadirtest import DataDirTester


class TestComponent(unittest.TestCase):
    def test_functional(self):
        functional_tests = DataDirTester(data_dir="./tests/functional/")
        functional_tests.run()


if __name__ == "__main__":
    unittest.main()
