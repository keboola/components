"""Tests of the secret scan of added lines (tools/diff_secrets.py) and the redaction rules it shares with the
cassette check (tools/cassette_check.py). Run: uvx pytest tools/tests

Real-looking values are generated at run time, so this file holds no literal that looks like a secret (the scan
reads this file too).
"""

import base64
import random
import string
import subprocess
import sys
from pathlib import Path

import pytest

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


def scan(path, text, root):
    """Categories found in `text` as the added lines of `path`."""
    return [c for _, _, c in ds.scan_blocks(root, [(path, 1, text.split("\n"))])]


def numbered(values):
    """Parametrize by index, so a generated value never lands in a test id or the CI log."""
    return pytest.mark.parametrize("case", values, ids=[str(i) for i in range(len(values))])


# Lines flagged in the catch-up PRs: test dummies and code, not secrets.
DUMMY_CODE = [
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
DUMMY_DATA = [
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


@numbered(DUMMY_CODE)
@pytest.mark.parametrize("path", [TEST_PY, SRC_PY])
def test_code_dummies_are_not_secrets(case, path, tmp_path):
    assert scan(path, case, tmp_path) == []


@numbered(DUMMY_DATA)
def test_test_data_dummies_are_not_secrets(case, tmp_path):
    assert scan(TEST_JSON, case, tmp_path) == []


def test_pem_armor_line_in_a_message_is_not_a_key(tmp_path):
    line = "raise UserException(\"start the key with '-----BEGIN OPENSSH PRIVATE KEY-----' or "
    assert scan(SRC_PY, line + "'-----BEGIN RSA PRIVATE KEY-----'\")", tmp_path) == []


# A real-looking key or token is flagged in test code and test data alike.
REAL_CASES = [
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


@numbered(REAL_CASES)
@pytest.mark.parametrize("path", [TEST_PY, TEST_JSON])
def test_real_looking_values_are_flagged(case, path, tmp_path):
    line, category = case
    assert category in scan(path, line, tmp_path)


def test_real_value_in_source_code(tmp_path):
    assert "secret-key" in scan(SRC_PY, f'API_KEY = {{"api_key": "{REAL_TOKEN}"}}', tmp_path)


def test_jwt_in_test_source(tmp_path):
    jwt = "eyJ" + rand(20) + ".eyJ" + rand(30) + "." + rand(30)
    assert "jwt" in scan(TEST_PY, f'TOKEN = "{jwt}"', tmp_path)


@numbered([REAL_PASSWORD, "correcthorsebatterystaple"])
def test_base64_of_a_real_credential(case, tmp_path):
    encoded = base64.b64encode(f"svc-user:{case}".encode()).decode()
    assert "auth-header" in scan(TEST_PY, f'"Authorization": "Basic {encoded}"', tmp_path)


@numbered([f'Client(token="{REAL_TOKEN}")', f"password = '{REAL_TOKEN}'", f"API_KEY = '{REAL_TOKEN}'",
           f"'password' => '{REAL_TOKEN}',", f"$cfg['api_key'] = '{REAL_TOKEN}';"])
def test_quoted_assignment_in_code(case, tmp_path):
    assert "secret-key" in scan(TEST_PY, case, tmp_path)


def test_key_split_over_string_literals(tmp_path):
    body = rand(56, string.ascii_letters + string.digits + "+/")
    code = f'KEY = (\n    "-----BEGIN RSA {"PRIVATE"} KEY-----\\n"\n    "{body}\\n"\n    "-----END RSA PRIVATE KEY-----"\n)'
    assert "private-key" in scan(TEST_PY, code, tmp_path)


def test_pgp_key_in_a_recording():
    found = [c for _, c in cc.scan_text(f'{{"private_key": "{PGP_KEY}"}}')]
    assert "private-key" in found
    assert "secret-key" in found  # the armor line of a key value is not a placeholder


# Data files outside tests/ keep the cassette check's rule: any unredacted value.
@pytest.mark.parametrize("line, expected", [
    ('"#private_key": "-----BEGIN PRIVATE KEY-----\\nabc",', ["secret-key"]),
    ('"#password": "winstrom",', ["secret-key"]),
    ('"#uri": "mongomock://localhost"', []),
    ('"#data": "{\\"refresh_token\\":\\"XXXXX-TOKEN\\"}",', []),
])
def test_strict_data_files(line, expected, tmp_path):
    assert scan(CONFIG_JSON, line, tmp_path) == expected


@pytest.mark.parametrize("path", [CONFIG_JSON, "components/ex-foo/.env.dist", "components/ex-foo/src/settings.yaml"])
def test_strict_file_kinds(path):
    assert ds.is_strict_file(path)


@pytest.mark.parametrize("path", [TEST_PY, TEST_JSON, SRC_PY, "components/ex-foo/README.md",
                                  "components/ex-foo/tests/x.php",
                                  "components/ex-foo/tests/functional/a/expected/data/out/tables/t.csv"])
def test_code_and_test_fixture_file_kinds(path):
    assert not ds.is_strict_file(path)


@pytest.mark.parametrize("part", ["password", "clientId", "CommandIn", "GraphQL", "TSecretValue",
                                  "SharedAccessKeyName", "REST", "secret1", "2026"])
def test_names_are_words(part):
    assert ds.is_word(part)


@numbered([rand(16), "aB" + rand(10) + "9z", "kGwQpZxRbTnM", LETTERS_TOKEN, rand(30, string.ascii_lowercase),
           rand(20, string.digits)])
def test_random_parts_are_not_words(case):
    assert not ds.is_word(case)


# Rules added to the cassette check's `is_redacted` (they apply to recordings too).
@pytest.mark.parametrize("value", ["mongomock://localhost", "https://api.example.com/v1", "redis://cache.test:6379/0",
                                   "XXXXX-TOKEN", "***_secret"])
def test_redacted(value):
    assert cc.is_redacted(value)


@numbered(["mongodb://user:pw@localhost", "https://api.example.com/v1?token=abc", "https://real.host/x",
           "XXXXX-" + REAL_TOKEN, "x" + REAL_TOKEN, "-----BEGIN PRIVATE KEY-----",
           f"https://{REAL_TOKEN}@localhost/", f"https://hooks.example.com/services/{REAL_TOKEN}"])
def test_not_redacted(case):
    assert not cc.is_redacted(case)


# The GitHub Actions permission `id-token: write|none` is a setting, not a secret: only that exact line, and only in
# a workflow file.
WORKFLOW = ".github/workflows/drift.yml"


@pytest.mark.parametrize("line", ["  id-token: write", "  id-token: none", "      id-token: write",
                                  "  id-token:  write", "  id-token: write  ",
                                  "  id-token: write\r", "  id-token: none \r"])   # a CRLF file keeps the `\r`
def test_id_token_permission_in_a_workflow_is_not_a_secret(line, tmp_path):
    assert scan(WORKFLOW, f"permissions:\n  contents: read\n{line}", tmp_path) == []
    assert scan(".github/workflows/publish.yaml", line, tmp_path) == []


@pytest.mark.parametrize("line", [
    "  id-token: read",            # not a value GitHub allows for this permission
    "  id-token: write-all",
    "  id-token: writes",
    "  id-token: Write",
    "  ID-TOKEN: write",
    '  id-token: "write"',
    "  id-token: 'write'",
    '  "id-token": write',
    "  id-token: write # why",     # a comment could hold a value: the whole line must be the permission
    "  id-token: write, x: y",
    "id-token: write",             # a permission is always nested under `permissions:`
    "\tid-token: write",
    "  - id-token: write",
    "  id-token : write",
    "  id_token: write",
    "  my-id-token: write",
    "  access-token: write",
    "  x-api-token: write",
    "  id-token: write\rx",        # `\r` is left out only as the end of the line
    "  id-token: write\r\r",
    "  id-token: write\r ",
])
def test_anything_else_with_id_token_stays_a_finding(line, tmp_path):
    assert scan(WORKFLOW, line, tmp_path), line


@pytest.mark.parametrize("path", [
    "components/ex-foo/.github/workflows/drift.yml",   # not a workflow of this repository
    ".github/workflows/nested/drift.yml",
    ".github/actions/checkout/action.yml",
    ".github/workflows/drift.json",
    ".github/dependabot.yml",
    "docs/workflows/drift.yml",
    CONFIG_JSON,
    "components/ex-foo/src/settings.yaml",
])
def test_id_token_permission_outside_a_workflow_stays_a_finding(path, tmp_path):
    assert scan(path, "  id-token: write", tmp_path), path


def test_the_permission_line_hides_no_other_line(tmp_path):
    """A real value next to the permission line is still found, with its own line number."""
    text = f"permissions:\n  id-token: write\nenv:\n  access_token: {REAL_TOKEN}\n  id-token: {REAL_TOKEN}"
    found = [(line, c) for _, line, c in ds.scan_blocks(tmp_path, [(WORKFLOW, 10, text.split("\n"))])]
    assert (13, "secret-key") in found
    assert 14 in [line for line, _ in found]   # the same key with a real value is a finding
    assert 11 not in [line for line, _ in found]


def test_run_passes_a_workflow_that_asks_for_an_oidc_token(tmp_path, capsys):
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    git(tmp_path, "checkout", "-qb", "feature")
    workflow = tmp_path / WORKFLOW
    workflow.parent.mkdir(parents=True)
    workflow.write_text("name: drift\npermissions:\n  contents: read\n  id-token: write\njobs: {}\n")
    assert ds.run(tmp_path, "main") == 0
    capsys.readouterr()
    workflow.write_text(workflow.read_text() + f"env:\n  id-token: {REAL_TOKEN}\n")
    assert ds.run(tmp_path, "main") == 1
    out, err = capsys.readouterr()
    assert f"{WORKFLOW}:7: " in out
    assert REAL_TOKEN not in out + err


def test_run_passes_the_permission_in_a_workflow_with_crlf_line_ends(tmp_path, capsys):
    """Both ways a line reaches the scan keep the `\r`: an untracked file, and the diff of a tracked one."""
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "core.autocrlf", "false")
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    git(tmp_path, "checkout", "-qb", "feature")
    workflow = tmp_path / WORKFLOW
    workflow.parent.mkdir(parents=True)
    text = "name: drift\r\npermissions:\r\n  contents: read\r\n  id-token: write\r\njobs: {}\r\n"
    workflow.write_bytes(text.encode())
    assert ds.run(tmp_path, "main") == 0   # untracked
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "workflow")
    assert b"\r\n" in workflow.read_bytes()
    assert ds.run(tmp_path, "main") == 0   # in the diff against main
    capsys.readouterr()
    workflow.write_bytes((text + f"env:\r\n  id-token: {REAL_TOKEN}\r\n").encode())
    assert ds.run(tmp_path, "main") == 1
    out, err = capsys.readouterr()
    assert f"{WORKFLOW}:7: " in out
    assert REAL_TOKEN not in out + err


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                   cwd=root, check=True, capture_output=True)


def test_run_scans_only_the_added_lines(tmp_path, capsys):
    git(tmp_path, "init", "-q", "-b", "main")
    test_file = tmp_path / TEST_PY
    test_file.parent.mkdir(parents=True)
    test_file.write_text('"#password": "legacy-value-left-alone-1234"\n')
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    git(tmp_path, "checkout", "-qb", "feature")
    with test_file.open("a") as f:
        f.write("password=password\n")
    assert ds.run(tmp_path, "main") == 0
    capsys.readouterr()
    with test_file.open("a") as f:
        f.write(f'"#api_token": "{REAL_TOKEN}"\n')
    assert ds.run(tmp_path, "main") == 1
    out, err = capsys.readouterr()
    assert out.strip() == f"{TEST_PY}:3: secret-key"
    assert REAL_TOKEN not in out + err
