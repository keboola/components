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
                "UV_DEFAULT_INDEX": f"keboola-pip-repository-1={MIRROR}",
                "UV_INSECURE_HOST": "mirror.example.com:10008",
                "UV_PYTHON_DOWNLOADS": "never",
            },
        )

    def test_without_trusted_host(self):
        env = self._env({"pip_repositories": [{"url": MIRROR}]})
        self.assertNotIn("UV_INSECURE_HOST", env)

    def test_parameters_come_before_image_parameters(self):
        env = self._env({"pip_repositories": [{"url": MIRROR}]}, {"pip_repositories": [{"url": EXTRA}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], f"keboola-pip-repository-1={EXTRA}")
        self.assertEqual(env["UV_INDEX"], f"keboola-pip-repository-2={MIRROR}")

    def test_credentials_go_into_index_credentials_not_the_url(self):
        password = "dummy/pa#ss:x@y"
        env = self._env({"pip_repositories": [{"url": MIRROR, "#credentials": f"user:{password}"}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], f"keboola-pip-repository-1={MIRROR}")
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_USERNAME"], "user")
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_PASSWORD"], password)

    def test_percent_encoded_credentials_are_decoded_like_pip(self):
        env = self._env({"pip_repositories": [{"url": MIRROR, "#credentials": "us%40er:p%2Fw"}]})
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_USERNAME"], "us@er")
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_PASSWORD"], "p/w")

    def test_token_without_password(self):
        env = self._env({"pip_repositories": [{"url": MIRROR, "#credentials": "token"}]})
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_USERNAME"], "token")
        self.assertNotIn("UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_PASSWORD", env)

    def test_credentials_in_the_url_move_out_of_it(self):
        env = self._env({"pip_repositories": [{"url": "https://user:secret@mirror.example.com/simple"}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], "keboola-pip-repository-1=https://mirror.example.com/simple")
        self.assertEqual(env["UV_INDEX_KEBOOLA_PIP_REPOSITORY_1_PASSWORD"], "secret")
        self.assertNotIn("secret", env["UV_DEFAULT_INDEX"])

    def test_trusted_host_is_normalized_like_uv(self):
        env = self._env(
            {
                "pip_repositories": [
                    {"url": "https://MIRROR.Example.com:443/simple", "add_trusted_host": True},
                    {"url": "http://other.example.com:80/simple", "add_trusted_host": True},
                ]
            }
        )
        self.assertEqual(env["UV_INSECURE_HOST"], "mirror.example.com other.example.com")

    def test_invalid_repositories_raise_user_exception(self):
        for raw in (
            "not-a-list",
            [{"add_trusted_host": True}],
            ["https://x"],
            [{"url": "no-host"}],
            [{"url": "https://h:abc/simple"}],
            [{"url": MIRROR, "#credentials": 1234}],
            [{"url": MIRROR, "add_trusted_host": "false"}],
            [{"url": "http://[::1]:8080/simple", "add_trusted_host": True}],
        ):
            with self.subTest(raw=raw), self.assertRaises(UserException):
                get_pip_repositories({}, {"pip_repositories": raw})

    def test_ipv6_without_trusted_host_is_accepted(self):
        env = self._env({"pip_repositories": [{"url": "http://[::1]:8080/simple"}]})
        self.assertEqual(env["UV_DEFAULT_INDEX"], "keboola-pip-repository-1=http://[::1]:8080/simple")


class TestConfigurePackageIndex(unittest.TestCase):
    def setUp(self):
        SubprocessRunner._secrets = set()

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_sets_environment_and_logs_host_only(self):
        repositories = [{"url": MIRROR, "#credentials": "user:topsecretvalue"}]
        with self.assertLogs(level="INFO") as logs:
            configure_package_index({}, {"pip_repositories": repositories})
        self.assertIn("mirror.example.com:10008", os.environ["UV_DEFAULT_INDEX"])
        self.assertNotIn("topsecretvalue", os.environ["UV_DEFAULT_INDEX"])
        self.assertNotIn("topsecretvalue", "\n".join(logs.output))
        self.assertEqual(SubprocessRunner.mask("topsecretvalue"), "****")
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
