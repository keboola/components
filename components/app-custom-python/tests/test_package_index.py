import os
import unittest

import mock
from keboola.component.exceptions import UserException

from package_index import configure_package_index, get_pip_repositories, uv_index_environment
from subprocess_runner import SubprocessRunner

MIRROR = "https://mirror.example.com:10008/repository/pypi-group/simple"
EXTRA = "https://extra.example.com/simple"


class TestUvIndexEnvironment(unittest.TestCase):
    def _env(self, image_parameters: dict, parameters: dict | None = None) -> dict:
        return uv_index_environment(get_pip_repositories(parameters or {}, image_parameters))

    def test_no_repositories_changes_nothing(self):
        self.assertEqual(self._env({}), {})
        self.assertEqual(self._env({"pip_repositories": []}), {})

    def test_single_repository_with_trusted_host(self):
        env = self._env({"pip_repositories": [{"url": MIRROR, "add_trusted_host": True}]})
        self.assertEqual(
            env,
            {
                "UV_DEFAULT_INDEX": MIRROR,
                "UV_INSECURE_HOST": "mirror.example.com:10008",
                "UV_PYTHON_DOWNLOADS": "never",
            },
        )

    def test_without_trusted_host(self):
        env = self._env({"pip_repositories": [{"url": MIRROR}]})
        self.assertNotIn("UV_INSECURE_HOST", env)

    def test_parameters_come_before_image_parameters(self):
        env = self._env({"pip_repositories": [{"url": MIRROR}]}, {"pip_repositories": [{"url": EXTRA}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], EXTRA)
        self.assertEqual(env["UV_INDEX"], MIRROR)

    def test_credentials_go_into_the_url(self):
        env = self._env({"pip_repositories": [{"url": MIRROR, "#credentials": "user:pass", "add_trusted_host": True}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], "https://user:pass@mirror.example.com:10008/repository/pypi-group/simple")
        self.assertEqual(env["UV_INSECURE_HOST"], "mirror.example.com:10008")

    def test_ipv6_host_keeps_brackets(self):
        env = self._env({"pip_repositories": [{"url": "http://[::1]:8080/simple", "#credentials": "u:p", "add_trusted_host": True}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], "http://u:p@[::1]:8080/simple")
        self.assertEqual(env["UV_INSECURE_HOST"], "[::1]:8080")

    def test_invalid_repositories_raise_user_exception(self):
        for raw in ("not-a-list", [{"add_trusted_host": True}], ["https://x"], [{"url": "no-host"}], [{"url": "https://h:abc/simple"}]):
            with self.subTest(raw=raw), self.assertRaises(UserException):
                get_pip_repositories({}, {"pip_repositories": raw})


class TestConfigurePackageIndex(unittest.TestCase):
    def setUp(self):
        SubprocessRunner._secrets = set()

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_sets_environment_and_logs_host_only(self):
        repositories = [{"url": MIRROR, "#credentials": "user:topsecretvalue"}]
        with self.assertLogs(level="INFO") as logs:
            configure_package_index({}, {"pip_repositories": repositories})
        self.assertIn("mirror.example.com:10008", os.environ["UV_DEFAULT_INDEX"])
        self.assertNotIn("topsecretvalue", "\n".join(logs.output))
        self.assertIn("mirror.example.com:10008", "\n".join(logs.output))

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_without_repositories_environment_is_unchanged(self):
        configure_package_index({}, {})
        self.assertEqual(dict(os.environ), {})

    def test_command_output_is_masked(self):
        SubprocessRunner.add_secret("user:topsecretvalue")
        self.assertEqual(SubprocessRunner.mask("https://user:topsecretvalue@host"), "https://****@host")
        self.assertEqual(SubprocessRunner.mask("password topsecretvalue"), "password ****")
        with self.assertRaises(UserException) as context:
            SubprocessRunner.run(["sh", "-c", "echo https://user:topsecretvalue@host >&2; exit 1"])
        self.assertNotIn("topsecretvalue", str(context.exception.args))


if __name__ == "__main__":
    unittest.main()
