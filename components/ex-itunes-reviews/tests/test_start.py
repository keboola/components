"""Starts the component without a configuration. A library that does not work in this image (for example one that
needs a newer OpenSSL) fails at import, so every job would crash while the image still builds."""
import os
import subprocess
import sys
import tempfile
import unittest

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'component.py')


class TestStart(unittest.TestCase):

    def test_start_without_configuration(self):
        with tempfile.TemporaryDirectory() as data_dir:
            # the component reads these at start; nothing listens there
            env = dict(os.environ, KBC_DATADIR=data_dir + '/', KBC_LOGGER_ADDR='127.0.0.1', KBC_LOGGER_PORT='12201')
            proc = subprocess.run([sys.executable, '-u', MAIN], env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn('Configuration file config.json not found', proc.stdout)


if __name__ == '__main__':
    unittest.main()
