import unittest

from keboola.component.exceptions import UserException

from configuration import Configuration


class ConfigurationAdvancedSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.base_payload = {
            "#langsmith_api_key": "test-key",
            "date_from": "2024-01-01T00:00:00Z",
        }

    def test_feedback_batch_size_from_advanced(self) -> None:
        config = Configuration(
            **self.base_payload,
            advanced={"feedback_batch_size": 50},
        )
        self.assertEqual(50, config.feedback_batch_size)

    def test_feedback_batch_size_migrates_from_root(self) -> None:
        config = Configuration(
            **self.base_payload,
            feedback_batch_size=25,
        )
        self.assertEqual(25, config.feedback_batch_size)

    def test_feedback_batch_size_validation(self) -> None:
        with self.assertRaisesRegex(UserException, "feedback_batch_size"):
            Configuration(
                **self.base_payload,
                advanced={"feedback_batch_size": 0},
            )


if __name__ == "__main__":
    unittest.main()
