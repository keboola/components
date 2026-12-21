import os
import tempfile
import unittest

from ceb.parser import CEB_txt_parser, KEY_VYPIS

HEADER = 'HLAVA|123456789/0300|CZK|Test|12|2020|01.01.2020|1000,00|31.01.2020|1500,50|-100,00|600,50|0,10|0,10|M|\r\n'
ITEM = ['1', 'T1', 'ref-k', 'ref-b', '15.01.2020', '600,50', 'CZK', '1', '1600,50', 'Platba', '', '1', '0001',
        '15.01.2020', '15.01.2020', '+', '600,50', 'CZK', '', 'D', '0100', '', '1234', '0308', '987654/0100',
        'Name', '', '', '', '', '', '', '', '', '', '', '', '', '', '', 'IB']


class TestParser(unittest.TestCase):

    def _parse(self, items):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'statement.TXT')
        with open(path, 'w', encoding='windows-1250', newline='') as f:
            f.write(HEADER)
            for item in items:
                f.write('UC_POLOZKA|' + '|'.join(item) + '|\r\n')
        return CEB_txt_parser.parse(path, os.path.join(tmp, 'out'), KEY_VYPIS)

    def test_complete_records_are_written(self):
        res = self._parse([ITEM])
        with open(res[1]['file_path'], encoding='utf-8') as f:
            self.assertEqual(len(f.readlines()), 2)

    def test_record_with_missing_field_fails(self):
        short = ITEM[:14] + ITEM[15:]
        with self.assertLogs(level='ERROR') as logs, self.assertRaises(ValueError) as err:
            self._parse([ITEM, short])
        self.assertIn('1 record(s) with a wrong number of fields', str(err.exception))
        self.assertIn('line 3 (TRACE_ID T1): 40 fields instead of 41', logs.output[0])


if __name__ == '__main__':
    unittest.main()
