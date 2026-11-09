import json
import unittest

from run_transformer import run_to_row


class TestRunTransformer(unittest.TestCase):
    def test_dict_like_columns_are_serialized_to_json_strings(self):
        payload = {
            "id": "run-123",
            "inputs": {"prompt": "Hello"},
            "outputs": [{"completion": "World"}],
            "extra": {"meta": {"nested": True}},
        }

        row = run_to_row(payload)

        self.assertIsInstance(row["inputs"], str)
        self.assertEqual(json.loads(row["inputs"]), payload["inputs"])

        self.assertIsInstance(row["outputs"], str)
        self.assertEqual(json.loads(row["outputs"]), payload["outputs"])

        self.assertIsInstance(row["extra"], str)
        self.assertEqual(json.loads(row["extra"]), payload["extra"])


if __name__ == "__main__":
    unittest.main()
