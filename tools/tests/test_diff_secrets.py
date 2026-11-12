"""Tests of the secret scan of added lines (tools/diff_secrets.py) and the redaction rules it shares with the
cassette check (tools/cassette_check.py). Run: python3 -m unittest discover -s tools/tests

Real-looking values are generated at run time, so this file holds no literal that looks like a secret (the scan
reads this file too).
"""

import random
import string
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cassette_check as cc  # noqa: E402
import diff_secrets as ds  # noqa: E402

RNG = random.Random(20261112)


def rand(n, alphabet=string.ascii_letters + string.digits):
    return "".join(RNG.choice(alphabet) for _ in range(n))


REAL_TOKEN = rand(40)
REAL_HEX = rand(40, "0123456789abcdef")
REAL_B64 = rand(43, string.ascii_letters + string.digits + "+/") + "="
REAL_PASSWORD = "Xq7" + rand(9) + "!z"
SYMBOL_PASSWORD = "".join(rand(2) + "7" + "!@#$%"[i] for i in range(5))  # only short parts between symbols
PEM_BODY = "\\n".join(rand(64, string.ascii_letters + string.digits + "+/") for _ in range(3))
REAL_PEM = "-----BEGIN RSA " + "PRIVATE KEY-----\\n" + PEM_BODY + "\\n-----END RSA " + "PRIVATE KEY-----"
NARROW_BODY = "\\n".join(rand(32, string.ascii_letters + string.digits + "+/") for _ in range(3))
PGP_KEY = "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\\n" + NARROW_BODY
NARROW_PEM = "-----BEGIN " + "PRIVATE KEY-----\\n" + NARROW_BODY
LETTERS_TOKEN = "aQ" + rand(28, string.ascii_letters)

TEST_PY = "components/ex-foo/tests/test_component.py"
TEST_JSON = "components/ex-foo/tests/setup/configs.json"
CONFIG_JSON = "components/ex-foo/component_config/sample-config/config.json"
SRC_PY = "components/ex-foo/src/component.py"


def scan(path, text, root=None):
    """Categories found in `text` as the added lines of `path`."""
    root = root or Path(tempfile.mkdtemp())
    return [c for _, _, c in ds.scan_blocks(root, [(path, 1, text.split("\n"))])]


class TestDummiesAreNotSecrets(unittest.TestCase):
    """Lines flagged in the catch-up PRs: test dummies and code, not secrets."""

    CODE = [
        "def _component_with_credentials(auth_type, password=None, private_key=None):",
        "    password=password,",
        "    private_key=private_key,",
        "with self.subTest(token=token), self.assertRaises(UserException) as context:",
        'BASE = {"url": "https://example.atlassian.net", "username": "u", "#api_token": "t"}',
        'auth_type="password", **{"#password": "secret", "#private_key": "leftover"}',
        'config = {"parameters": {"auth_type": "pat", "#github_token": "ghp_x", "endpoint": "repository"}}',
        '"oauth_api": {"credentials": {"#data": \'{"access_token":"gho_injected","token_type":"bearer"}\'}}',
        '"https://ghe.example.com/api/v3?access_token=ghp_secret",',
        '"#consumer_key": "key",',
        '"#appSecret": "secret-1",',
        '"refresh_token": self.rotated_refresh_token,',
        "url=None, token=None,",
        'headers = {"Authorization": f"Bearer {access_token}"}',
        'if kwargs["refresh_token"] == "broker-token":',
        '"&client_secret=eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.super-secret-bearer-token"',
        '"&refresh_token=some-refresh-token"',
        'secret_url = "https://upload.example/session?token=super-secret-signed-token"',
        '"#connection_string": "Endpoint=sb://x/;SharedAccessKeyName=k;SharedAccessKey=s",',
        '"#client_secret": "fake-service-principal-secret-value-0000",',
        '"#password": PASSWORD,',
        "password: TSecretValue = dlt.secrets.value",
        "#: Reserved Data Source value for the GraphQL passthrough, not a typed REST registry entry.",
        '"#anthropic_key": "DUMMY_KEY_REPLACED_FROM_SECRETS",',
    ]
    DATA = [
        '"#uri": "mongomock://localhost"',
        '"#password": 12345,',
        '"#data": "{\\"refresh_token\\":\\"XXXXX-TOKEN\\"}",',
        '"#appSecret": "123qwe-CiN"',
        '"#private_key": "-----BEGIN PRIVATE KEY-----\\n\\n-----END PRIVATE KEY-----\\n",',
        '"#connection_string": "Endpoint=sb://example.servicebus.windows.net/;SharedAccessKeyName=root-policy;'
        'SharedAccessKey=ZmFrZWtleWZha2VrZXlmYWtla2V5ZmFrZWtleTEyMzQ1Njc4OTA=",',
        '"#client_secret": "fake-service-principal-secret-value-0000",',
        '"Authorization": "Basic dGVzdDp0ZXN0"',
        '"#password": "definitely-wrong-password",',
        '"#api_key": "INVALID_KEY_0000000000000000000000",',
    ]

    def test_test_source_dummies(self):
        for line in self.CODE:
            with self.subTest(line=line):
                self.assertEqual(scan(TEST_PY, line), [])

    def test_test_data_dummies(self):
        for line in self.DATA:
            with self.subTest(line=line):
                self.assertEqual(scan(TEST_JSON, line), [])

    def test_source_code_outside_tests(self):
        for line in self.CODE:
            with self.subTest(line=line):
                self.assertEqual(scan(SRC_PY, line), [])

    def test_pem_armor_line_in_a_message_is_not_a_key(self):
        line = "raise UserException(\"start the key with '-----BEGIN OPENSSH PRIVATE KEY-----' or "
        self.assertEqual(scan(SRC_PY, line + "'-----BEGIN RSA PRIVATE KEY-----'\")"), [])


class TestRealLookingValuesAreFlagged(unittest.TestCase):
    """A real-looking key or token is flagged in test code and test data alike."""

    def cases(self):
        return [
            (f'"#api_token": "{REAL_TOKEN}",', "secret-key"),
            (f'"client_secret": "{REAL_HEX}",', "secret-key"),
            (f'url = "https://api.vendor.io/v1/items?access_token={REAL_TOKEN}"', "secret-key"),
            (f'"Authorization": "Bearer {REAL_TOKEN}"', "auth-header"),
            (f'"#connection_string": "Endpoint=sb://ns.servicebus.windows.net/;SharedAccessKey={REAL_B64}",', "secret-key"),
            (f'"#password": "{REAL_PASSWORD}",', "secret-key"),
            (f'"#password": "{SYMBOL_PASSWORD}",', "secret-key"),
            (f'"#private_key": "{REAL_PEM}",', "private-key"),
            (f'"private_key": "{PGP_KEY}",', "private-key"),
            (f'"private_key": "{NARROW_PEM}",', "private-key"),
            (f'"#api_token": "{LETTERS_TOKEN}",', "secret-key"),
            (f'"#uri": "postgres://admin:{REAL_PASSWORD}@db.example.com/app",', "secret-key"),
        ]

    def test_in_test_source(self):
        for line, category in self.cases():
            with self.subTest(line=line):
                self.assertIn(category, scan(TEST_PY, line))

    def test_in_test_data(self):
        for line, category in self.cases():
            with self.subTest(line=line):
                self.assertIn(category, scan(TEST_JSON, line))

    def test_in_source_code(self):
        self.assertIn("secret-key", scan(SRC_PY, f'API_KEY = {{"api_key": "{REAL_TOKEN}"}}'))

    def test_jwt_in_test_source(self):
        jwt = "eyJ" + rand(20) + ".eyJ" + rand(30) + "." + rand(30)
        self.assertIn("jwt", scan(TEST_PY, f'TOKEN = "{jwt}"'))

    def test_base64_of_a_real_credential(self):
        import base64

        for password in [REAL_PASSWORD, "correcthorsebatterystaple"]:
            encoded = base64.b64encode(f"svc-user:{password}".encode()).decode()
            with self.subTest(password=password):
                self.assertIn("auth-header", scan(TEST_PY, f'"Authorization": "Basic {encoded}"'))

    def test_quoted_assignment_in_code(self):
        for line in [f'Client(token="{REAL_TOKEN}")', f"password = '{REAL_TOKEN}'", f"API_KEY = '{REAL_TOKEN}'",
                     f"'password' => '{REAL_TOKEN}',", f"$cfg['api_key'] = '{REAL_TOKEN}';"]:
            with self.subTest(line=line):
                self.assertIn("secret-key", scan(TEST_PY, line))

    def test_key_split_over_string_literals(self):
        body = rand(56, string.ascii_letters + string.digits + "+/")
        code = f'KEY = (\n    "-----BEGIN RSA {"PRIVATE"} KEY-----\\n"\n    "{body}\\n"\n    "-----END RSA PRIVATE KEY-----"\n)'
        self.assertIn("private-key", scan(TEST_PY, code))

    def test_pgp_key_in_a_recording(self):
        found = [c for _, c in cc.scan_text(f'{{"private_key": "{PGP_KEY}"}}')]
        self.assertIn("private-key", found)
        self.assertIn("secret-key", found)  # the armor line of a key value is not a placeholder


class TestStrictDataFiles(unittest.TestCase):
    """Data files outside tests/ keep the cassette check's rule: any unredacted value."""

    def test_armor_line_in_a_config_is_flagged(self):
        self.assertEqual(scan(CONFIG_JSON, '"#private_key": "-----BEGIN PRIVATE KEY-----\\nabc",'), ["secret-key"])

    def test_short_password_in_a_config_is_flagged(self):
        self.assertEqual(scan(CONFIG_JSON, '"#password": "winstrom",'), ["secret-key"])

    def test_reserved_host_uri_is_not(self):
        self.assertEqual(scan(CONFIG_JSON, '"#uri": "mongomock://localhost"'), [])

    def test_masked_placeholder_is_not(self):
        self.assertEqual(scan(CONFIG_JSON, '"#data": "{\\"refresh_token\\":\\"XXXXX-TOKEN\\"}",'), [])


class TestFileKinds(unittest.TestCase):
    def test_strict(self):
        for path in [CONFIG_JSON, "components/ex-foo/.env.dist", "components/ex-foo/src/settings.yaml"]:
            with self.subTest(path=path):
                self.assertTrue(ds.is_strict_file(path))

    def test_code_and_test_fixtures(self):
        for path in [TEST_PY, TEST_JSON, SRC_PY, "components/ex-foo/README.md", "components/ex-foo/tests/x.php",
                     "components/ex-foo/tests/functional/a/expected/data/out/tables/t.csv"]:
            with self.subTest(path=path):
                self.assertFalse(ds.is_strict_file(path))


class TestWordShapes(unittest.TestCase):
    def test_names_are_words(self):
        for part in ["password", "clientId", "CommandIn", "GraphQL", "TSecretValue", "SharedAccessKeyName", "REST",
                     "secret1", "2026"]:
            with self.subTest(part=part):
                self.assertTrue(ds.is_word(part))

    def test_random_parts_are_not(self):
        for part in [rand(16), "aB" + rand(10) + "9z", "kGwQpZxRbTnM", LETTERS_TOKEN, rand(30, string.ascii_lowercase),
                     rand(20, string.digits)]:
            with self.subTest(part=part):
                self.assertFalse(ds.is_word(part))


class TestRedactionRules(unittest.TestCase):
    """Rules added to the cassette check's `is_redacted` (they apply to recordings too)."""

    def test_redacted(self):
        for value in ["mongomock://localhost", "https://api.example.com/v1", "redis://cache.test:6379/0",
                      "XXXXX-TOKEN", "***_secret"]:
            with self.subTest(value=value):
                self.assertTrue(cc.is_redacted(value))

    def test_not_redacted(self):
        for value in ["mongodb://user:pw@localhost", "https://api.example.com/v1?token=abc", "https://real.host/x",
                      "XXXXX-" + REAL_TOKEN, "x" + REAL_TOKEN, "-----BEGIN PRIVATE KEY-----",
                      f"https://{REAL_TOKEN}@localhost/", f"https://hooks.example.com/services/{REAL_TOKEN}"]:
            with self.subTest(value=value):
                self.assertFalse(cc.is_redacted(value))


class TestRunOnABranch(unittest.TestCase):
    """End to end: `run` scans only the lines a branch adds, through git."""

    def git(self, root, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=root, check=True,
                       capture_output=True)

    def test_run(self):
        root = Path(tempfile.mkdtemp())
        self.git(root, "init", "-q", "-b", "main")
        test_file = root / TEST_PY
        test_file.parent.mkdir(parents=True)
        test_file.write_text('"#password": "legacy-value-left-alone-1234"\n')
        self.git(root, "add", ".")
        self.git(root, "commit", "-qm", "base")
        self.git(root, "checkout", "-qb", "feature")
        with test_file.open("a") as f:
            f.write("password=password\n")
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(ds.run(root, "main"), 0)
        with test_file.open("a") as f:
            f.write(f'"#api_token": "{REAL_TOKEN}"\n')
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(ds.run(root, "main"), 1)
        self.assertEqual(out.getvalue().strip(), f"{TEST_PY}:3: secret-key")
        self.assertNotIn(REAL_TOKEN, out.getvalue() + err.getvalue())


if __name__ == "__main__":
    unittest.main()
