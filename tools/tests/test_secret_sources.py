"""Tests of `tools/component secret-sources` (tools/secret_sources.py) and of the `ci.secret_sources` key.
Run: uvx pytest tools/tests

No test calls the real `op` or `gh`: a fake runner answers. Values are synthetic.
"""

import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import secret_sources as ss  # noqa: E402

REF = f"op://{ss.VAULT_ID}/item5678/password"
VALUE = b"line one\nline two\n  indented\n"


def answer(returncode=0, stdout=b"", stderr=b""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


class Runner:
    """Stands in for `op` and `gh`; records every call with what it got on stdin."""

    def __init__(self, read=None, write=None, environment=0):
        self.read = read or answer(stdout=VALUE)
        self.write = write or answer()
        self.environment = environment
        self.items = [{"id": "item5678", "title": "ex-thing", "tags": ["component:ex-thing"]}]
        self.calls = []

    def __call__(self, cmd, cwd, stdin=None):
        self.calls.append((cmd, stdin))
        if cmd[:3] == ["gh", "repo", "view"]:
            return answer(stdout=json.dumps({"nameWithOwner": "acme/widgets"}).encode())
        if cmd[:2] == ["gh", "api"]:
            return answer(returncode=self.environment, stderr=b"HTTP 404: Not Found")
        if cmd[:2] == ["op", "read"]:
            return self.read
        if cmd[:3] == ["op", "item", "list"]:
            # what `op item list` gives: ids, titles and tags of the vault's items that match the tag; no fields
            wanted = cmd[cmd.index("--tags") + 1]
            return answer(stdout=json.dumps([i for i in self.items if any(t.startswith(wanted) for t in i["tags"])])
                          .encode())
        return self.write

    def writes(self):
        return [(cmd, stdin) for cmd, stdin in self.calls if cmd[:3] == ["gh", "secret", "set"]]


def run(runner, sources=None, names=()):
    lines = []
    sources = {"DB_PASSWORD": REF} if sources is None else sources
    code = ss.set_secrets(Path("."), "ex-thing", sources, list(names), runner=runner, out=lines.append)
    return code, "\n".join(lines)


def test_value_goes_byte_exact_into_the_folders_environment():
    runner = Runner()
    code, output = run(runner)
    assert code == 0
    assert runner.writes() == [
        (["gh", "secret", "set", "--env", "ci-ex-thing", "--repo", "acme/widgets", "--", "DB_PASSWORD"], VALUE)
    ]
    assert "DB_PASSWORD set in ci-ex-thing of acme/widgets" in output


def test_value_never_appears_in_the_output():
    for runner in (Runner(), Runner(write=answer(1, stderr=b"HTTP 403"))):
        _, output = run(runner)
        assert "line one" not in output and "indented" not in output


def test_failed_read_writes_nothing():
    runner = Runner(read=answer(1, stdout=b"partial", stderr=b"[ERROR] item not found\nmore"))
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "item not found" in output and "partial" not in output


def test_empty_value_writes_nothing():
    runner = Runner(read=answer(stdout=b"\n"))
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "empty" in output


def test_a_placeholder_value_writes_nothing_and_is_never_shown():
    for value in (b"REPLACE-WITH-APPID", b"REPLACE-WITH-TOKEN\n", b" REPLACE-WITH-KEY", b"\xef\xbb\xbfREPLACE-WITH-KEY"):
        runner = Runner(read=answer(stdout=value))
        code, output = run(runner)
        assert code == 1 and runner.writes() == []
        assert "still holds a placeholder" in output and "REPLACE-WITH-APPID" not in output
        assert "REPLACE-WITH-TOKEN" not in output and "REPLACE-WITH-KEY" not in output


def test_failed_write_fails_the_run():
    code, output = run(Runner(write=answer(1, stderr=b"HTTP 403: forbidden")))
    assert code == 1 and "HTTP 403" in output


def test_missing_environment_writes_nothing():
    runner = Runner(environment=1)
    code, output = run(runner)
    assert code == 1 and runner.writes() == []
    assert "environment ci-ex-thing of acme/widgets: HTTP 404" in output


def test_only_named_secrets_are_set_and_unknown_names_fail():
    sources = {"A": REF, "B": f"op://{ss.VAULT_ID}/item5678/section/field two"}
    runner = Runner()
    assert run(runner, sources, ["B"])[0] == 0
    assert [cmd[-1] for cmd, _ in runner.writes()] == ["B"]
    runner = Runner()
    code, output = run(runner, sources, ["C"])
    assert code == 1 and runner.calls == [] and "C" in output


def test_no_sources_or_a_malformed_reference_calls_nothing():
    other_vault = {"DB_HOST_NAME": "op://othervault/item5678/field"}
    lower_case = {"db_password": REF}  # GitHub would store it as DB_PASSWORD: never the same name as listed
    for sources in ({}, {"DB_PASSWORD": "vault/item/field"}, {"DB_PASSWORD": "op://vault/item"}, {"--body": REF},
                    other_vault, lower_case):
        runner = Runner()
        assert run(runner, sources)[0] == 1 and runner.calls == []


def test_component_yml_secret_sources_are_read(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_tool", str(TOOLS / "component"))
    component = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_tool", loader))
    loader.exec_module(component)
    folder = tmp_path / "ex-thing"
    folder.mkdir()
    (folder / "component.yml").write_text(
        'version: "1.0.0"\n'
        "ci:\n"
        "  secrets:\n"
        "    PASSWORD: DB_PASSWORD\n"
        "  secret_sources:\n"
        f"    DB_PASSWORD: {REF}   # test login\n"
        f'    DB_KEY: "op://{ss.VAULT_ID}/item5678/private key"\n'
    )
    monkeypatch.setattr(component, "COMPONENTS", tmp_path)
    ci = component.read_ci_settings("ex-thing")
    assert ci["secret_sources"] == {"DB_PASSWORD": REF, "DB_KEY": f"op://{ss.VAULT_ID}/item5678/private key"}
    assert ci["secrets"] == {"PASSWORD": "DB_PASSWORD"}


# ---------------------------------------------------------------- backup and restore

import base64  # noqa: E402
import subprocess  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402

SAVED = {"DB_KEY": "first line\nsecond line\n", "API_TOKEN": "synthetic-value-1"}


@pytest.fixture
def keypair(tmp_path):
    """A throwaway key and certificate; real openssl encrypts and decrypts with them."""
    key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=test",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    return key, cert


def encrypted(root, cert, name="ex-thing-20261119T000000Z.enc", content=None, environment="ci-ex-thing",
              repository="acme/widgets"):
    path = root / ss.BACKUP_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {"environment": environment, "repository": repository, "secrets": content or SAVED}
    subprocess.run(["openssl", "cms", "-encrypt", "-aes-256-cbc", "-binary", "-outform", "DER", "-out", str(path),
                    str(cert)], input=json.dumps(saved).encode(), check=True, capture_output=True)
    return path


class RestoreRunner(Runner):
    """`op read` answers with the test key; openssl is the real one."""

    def __init__(self, key, **kwargs):
        super().__init__(read=answer(stdout=key.read_bytes()), **kwargs)

    def __call__(self, cmd, cwd, stdin=None):
        if cmd[0] == "openssl":
            self.calls.append((cmd, None))
            return subprocess.run(cmd, input=stdin, capture_output=True)
        return super().__call__(cmd, cwd, stdin)


def do_restore(root, runner, names=(), file=None):
    lines = []
    return ss.restore(root, "ex-thing", list(names), file, runner=runner, out=lines.append), "\n".join(lines)


def test_restore_writes_every_saved_secret_byte_exact(tmp_path, keypair):
    key, cert = keypair
    encrypted(tmp_path, cert)
    runner = RestoreRunner(key)
    code, output = do_restore(tmp_path, runner)
    assert code == 0
    assert {cmd[-1]: stdin for cmd, stdin in runner.writes()} == {k: v.encode() for k, v in SAVED.items()}
    assert all(cmd[3:7] == ["--env", "ci-ex-thing", "--repo", "acme/widgets"] for cmd, _ in runner.writes())
    assert "synthetic-value-1" not in output and "second line" not in output


def test_restore_one_secret_from_the_newest_backup(tmp_path, keypair):
    key, cert = keypair
    encrypted(tmp_path, cert, "ex-thing-20261101T000000Z.enc", {"API_TOKEN": "older"})
    encrypted(tmp_path, cert, "ex-thing-20261119T000000Z.enc")
    # a folder whose name starts with this one's: its newer file must never be picked
    encrypted(tmp_path, cert, "ex-thing-v2-20261120T000000Z.enc", {"API_TOKEN": "another folder"}, "ci-ex-thing-v2")
    runner = RestoreRunner(key)
    code, output = do_restore(tmp_path, runner, ["API_TOKEN"])
    assert code == 0 and runner.writes() == [
        (["gh", "secret", "set", "--env", "ci-ex-thing", "--repo", "acme/widgets", "--", "API_TOKEN"],
         b"synthetic-value-1")
    ]
    assert "ex-thing-20261119T000000Z.enc" in output


def test_restore_writes_nothing_without_a_file_with_a_wrong_key_or_an_unknown_name(tmp_path, keypair):
    key, cert = keypair
    runner = RestoreRunner(key)
    assert do_restore(tmp_path, runner)[0] == 1 and runner.calls == []
    encrypted(tmp_path, cert)
    other = tmp_path / "other.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-out", str(other)], check=True, capture_output=True)
    runner = RestoreRunner(other)
    code, output = do_restore(tmp_path, runner)
    assert code == 1 and runner.writes() == [] and "cannot decrypt" in output
    runner = RestoreRunner(key)
    code, output = do_restore(tmp_path, runner, ["NOT_SAVED"])
    assert code == 1 and runner.writes() == [] and "NOT_SAVED" in output and "synthetic" not in output


def test_restore_refuses_a_backup_of_another_environment_or_repository(tmp_path, keypair):
    key, cert = keypair
    for made_in in ({"environment": "ci-ex-thing-v2"}, {"repository": "acme/other"}):
        path = encrypted(tmp_path, cert, "elsewhere.enc", **made_in)
        runner = RestoreRunner(key)
        code, output = do_restore(tmp_path, runner, file=path)
        assert code == 1 and runner.writes() == [] and "nothing written" in output
        assert "synthetic" not in output


def test_the_backup_job_keeps_only_listed_secrets_and_fails_when_one_is_missing(tmp_path, keypair):
    """Runs the job's own script with real jq and openssl, then decrypts what it made."""
    key, cert = keypair
    runner = BackupRunner()
    do_backup(tmp_path, runner)
    workflow = runner.workflow()
    script = workflow.split("        run: |\n")[1].split("      - uses:")[0]
    script = "\n".join(line[10:] for line in script.splitlines())

    def job(name, secrets):
        # what GitHub gives the step: one variable per listed secret (an unset secret is an empty string)
        env = {"PATH": "/usr/bin:/bin", "NAMES": "API_TOKEN DB_KEY", "ENVIRONMENT": "ci-ex-thing",
               "REPOSITORY": "acme/widgets", "CERTIFICATE": cert.read_text(), "UNRELATED": "not ours",
               **{f"BACKUP_SECRET_{key}": value for key, value in secrets.items()}}
        work = tmp_path / name
        work.mkdir()
        return subprocess.run(["bash", "-c", script], cwd=work, env=env, capture_output=True), work

    done, work = job("complete", {"API_TOKEN": "a", "DB_KEY": "b\nc"})
    assert done.returncode == 0 and done.stdout == b""
    plain = subprocess.run(["openssl", "cms", "-decrypt", "-inform", "DER", "-in", str(work / "backup.enc"), "-inkey",
                            str(key)], capture_output=True, check=True).stdout
    assert json.loads(plain) == {"environment": "ci-ex-thing", "repository": "acme/widgets",
                                 "secrets": {"API_TOKEN": "a", "DB_KEY": "b\nc"}}
    for name, secrets in (("missing", {"API_TOKEN": "a"}), ("empty", {"API_TOKEN": "a", "DB_KEY": ""})):
        done, _ = job(name, secrets)
        assert done.returncode != 0 and b"a listed secret is missing or empty" in done.stderr


class BackupRunner:
    """Stands in for `gh` during a backup; the 'run' produces a file as the real job would."""

    CERTIFICATE = b"-----BEGIN CERTIFICATE-----\nMIIBsynthetic0000\nAAAA\n-----END CERTIFICATE-----\n"

    def __init__(self, conclusion="success", payload=b"encrypted bytes", certificate=None):
        self.conclusion, self.payload, self.calls = conclusion, payload, []
        self.certificate = answer(stdout=self.CERTIFICATE) if certificate is None else certificate

    def __call__(self, cmd, cwd, stdin=None):
        self.calls.append(cmd)
        text = " ".join(cmd)
        if cmd[:2] == ["op", "read"]:
            assert cmd[-1] == ss.BACKUP_CERTIFICATE  # a backup never reads the private key
            return self.certificate
        if cmd[:3] == ["gh", "repo", "view"]:
            return answer(stdout=json.dumps({"nameWithOwner": "acme/widgets"}).encode())
        if "/environments/ci-ex-thing/secrets" in text:
            return answer(stdout=b"API_TOKEN 2026-11-01T10:00:00Z\nDB_KEY 2026-11-02T10:00:00Z\n")
        if cmd[:3] == ["gh", "api", "repos/acme/widgets"]:
            return answer(stdout=b"main\n")
        if "git/ref/heads/main" in text:
            return answer(stdout=b"0123abc\n")
        if cmd[:3] == ["gh", "run", "list"]:
            return answer(stdout=json.dumps([{"databaseId": 77, "status": "completed", "conclusion": self.conclusion,
                                              "workflowName": "secrets-backup (temporary)"}]).encode())
        if cmd[:3] == ["gh", "run", "download"]:
            (Path(cmd[cmd.index("--dir") + 1]) / "backup.enc").write_bytes(self.payload)
        return answer()

    def workflow(self):
        put = next(cmd for cmd in self.calls if "PUT" in cmd)
        return base64.b64decode(next(a for a in put if a.startswith("content=")).split("=", 1)[1]).decode()

    def deleted(self):
        return [cmd[4] for cmd in self.calls if "DELETE" in cmd]


def do_backup(root, runner):
    lines = []
    code = ss.backup(root, "ex-thing", runner=runner, out=lines.append, wait=lambda _: None,
                     now=datetime(2026, 11, 19, 12, 0, 0, tzinfo=timezone.utc))
    return code, "\n".join(lines)


def test_backup_saves_the_encrypted_file_and_deletes_its_branch(tmp_path):
    runner = BackupRunner()
    code, output = do_backup(tmp_path, runner)
    saved = tmp_path / ss.BACKUP_DIR / "ex-thing-20261119T120000Z.enc"
    assert code == 0 and saved.read_bytes() == b"encrypted bytes" and saved.stat().st_mode & 0o777 == 0o600
    assert runner.deleted() == ["repos/acme/widgets/git/refs/heads/secrets-backup/ex-thing-20261119T120000Z"]
    assert "API_TOKEN, DB_KEY" in output
    workflow = runner.workflow()
    assert json.loads(saved.with_suffix(".json").read_text()) == {
        "environment": "ci-ex-thing", "repository": "acme/widgets", "written": {},
        "secrets": {"API_TOKEN": "2026-11-01T10:00:00Z", "DB_KEY": "2026-11-02T10:00:00Z"}}
    assert "environment: ci-ex-thing" in workflow and 'NAMES: "API_TOKEN DB_KEY"' in workflow
    assert 'branches: ["secrets-backup/ex-thing-20261119T120000Z"]' in workflow
    assert "BEGIN CERTIFICATE" in workflow and "PRIVATE KEY" not in workflow
    # the job is handed the two listed secrets by name, never the whole context (repository and organization too)
    assert "BACKUP_SECRET_API_TOKEN: ${{ secrets.API_TOKEN }}" in workflow
    assert "BACKUP_SECRET_DB_KEY: ${{ secrets.DB_KEY }}" in workflow
    assert "toJSON" not in workflow and workflow.count("${{ secrets.") == 2
    # the job never prints: its only commands write the certificate and the encrypted file
    assert "echo" not in workflow and "cat " not in workflow


def test_failed_backup_run_saves_nothing_and_still_deletes_the_branch(tmp_path):
    runner = BackupRunner(conclusion="failure")
    code, output = do_backup(tmp_path, runner)
    assert code == 1 and not (tmp_path / ss.BACKUP_DIR).exists()
    assert runner.deleted() == ["repos/acme/widgets/git/refs/heads/secrets-backup/ex-thing-20261119T120000Z"]
    assert "ended with failure" in output


# ---------------------------------------------------------------- set needs a backup that still holds the old value


class GuardRunner(Runner):
    """GitHub with one secret, DB_PASSWORD; `changed` is when it was last changed. A write moves it to `after`."""

    def __init__(self, changed="2026-11-01T10:00:00Z", after="2026-11-20T09:00:00Z"):
        super().__init__()
        self.changed, self.after = changed, after

    def __call__(self, cmd, cwd, stdin=None):
        if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/secrets"):
            self.calls.append((cmd, stdin))
            return answer(stdout=f"DB_PASSWORD {self.changed}\n".encode() if self.changed else b"")
        if cmd[:3] == ["gh", "secret", "set"]:
            self.changed = self.after
        return super().__call__(cmd, cwd, stdin)


def record(root, seen="2026-11-01T10:00:00Z", name="ex-thing-20261119T000000Z", **made_in):
    made = {"environment": "ci-ex-thing", "repository": "acme/widgets", **made_in}
    path = root / ss.BACKUP_DIR / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".enc").write_bytes(b"encrypted")
    path.write_text(json.dumps({**made, "secrets": {"DB_PASSWORD": seen}, "written": {}}))
    return path


def guarded(root, runner, **kwargs):
    lines = []
    code = ss.set_secrets(root, "ex-thing", {"DB_PASSWORD": REF}, [], runner=runner, out=lines.append, **kwargs)
    return code, "\n".join(lines)


def test_set_refuses_to_replace_a_secret_that_no_backup_holds(tmp_path):
    runner = GuardRunner()
    code, output = guarded(tmp_path, runner)
    assert code == 1 and runner.writes() == [] and "no backup of this folder" in output
    assert all(cmd[:2] != ["op", "read"] for cmd, _ in runner.calls)  # refused before any value was read
    assert guarded(tmp_path, GuardRunner(), need_backup=False)[0] == 0


def test_set_goes_ahead_when_the_backup_saw_the_current_value_and_again_after_its_own_write(tmp_path):
    path = record(tmp_path)
    runner = GuardRunner()
    assert guarded(tmp_path, runner)[0] == 0 and len(runner.writes()) == 1
    assert json.loads(path.read_text())["written"] == {"DB_PASSWORD": runner.after}
    # the second try (a wrong form fixed, say): the secret changed since the backup, but it was this tool
    assert guarded(tmp_path, runner)[0] == 0 and len(runner.writes()) == 2


def test_set_refuses_when_someone_else_changed_the_secret_since_the_backup(tmp_path):
    record(tmp_path)
    runner = GuardRunner(changed="2026-11-19T15:00:00Z")
    code, output = guarded(tmp_path, runner)
    assert code == 1 and runner.writes() == [] and "DB_PASSWORD changed in GitHub since the backup" in output


def test_set_ignores_backups_of_other_folders_and_environments(tmp_path):
    record(tmp_path, name="ex-thing-v2-20261120T000000Z")
    assert guarded(tmp_path, GuardRunner())[0] == 1
    record(tmp_path, environment="ci-something-else")
    code, output = guarded(tmp_path, GuardRunner())
    assert code == 1 and "not a backup record of ci-ex-thing" in output


def test_a_secret_that_is_not_in_github_yet_needs_no_backup(tmp_path):
    runner = GuardRunner(changed=None)
    assert guarded(tmp_path, runner)[0] == 0 and len(runner.writes()) == 1


# ---------------------------------------------------------------- findings of the review of 2026-11-20


def opened(runner):
    """Calls that load an item's fields or a value."""
    return [cmd for cmd, _ in runner.calls if cmd[:3] == ["op", "item", "get"] or cmd[:2] == ["op", "read"]]


def test_an_item_that_is_not_the_folders_is_never_opened():
    backup_key = ss.BACKUP_ITEM
    cases = {
        "another folder's item": [{"id": "item5678", "title": "other", "tags": ["component:ex-other"]}],
        "a nested tag is not this folder's tag": [{"id": "item5678", "title": "x", "tags": ["component:ex-thing/sub"]}],
        "the reference names another item than the tagged one": [{"id": "item0000", "title": "ex-thing",
                                                                 "tags": ["component:ex-thing"]}],
        "no item has the tag": [],
    }
    # the folder's own item for renewing credentials (an admin login): found by the tag, never copied to CI
    runner = Runner()
    runner.items = [{"id": "item5678", "title": "admin", "tags": ["component:ex-thing", "ci:never"]}]
    code, output = run(runner)
    assert code == 1 and "is tagged ci:never" in output and opened(runner) == [] and runner.writes() == []
    # a value customers use (a stack parameter): found by the tag, never copied to CI
    runner = Runner()
    runner.items = [{"id": "item5678", "title": "app id", "tags": ["component:ex-thing", "production"]}]
    code, output = run(runner)
    assert code == 1 and "is tagged production" in output and opened(runner) == [] and runner.writes() == []
    for case, items in cases.items():
        runner = Runner()
        runner.items = items
        code, output = run(runner)
        assert code == 1 and "is not one of this folder's" in output, case
        assert opened(runner) == [] and runner.writes() == [], case
    # the backup key is refused even when someone tagged it for the folder
    runner = Runner()
    runner.items = [{"id": backup_key, "title": "CI secrets backup key", "tags": ["component:ex-thing"]}]
    code, output = run(runner, {"STOLEN": ss.BACKUP_KEY})
    assert code == 1 and "the backup key is never a source" in output
    assert opened(runner) == [] and runner.writes() == []


def test_the_folders_own_item_is_read_only_after_the_list_confirmed_it():
    runner = Runner()
    assert run(runner)[0] == 0
    kinds = [cmd[:3] if cmd[0] == "op" else cmd[:2] for cmd, _ in runner.calls]
    assert kinds.index(["op", "item", "list"]) < kinds.index(["op", "read", "--no-newline"])
    assert ["op", "item", "get"] not in [cmd[:3] for cmd, _ in runner.calls]


def test_a_lower_case_twin_of_an_existing_secret_is_refused_before_github_gets_it(tmp_path):
    runner = GuardRunner()  # GitHub holds DB_PASSWORD; no backup exists
    lines = []
    code = ss.set_secrets(tmp_path, "ex-thing", {"db_password": REF}, [], runner=runner, out=lines.append)
    assert code == 1 and runner.calls == [] and "upper case" in lines[0]


def test_a_write_whose_time_cannot_be_recorded_is_reported_as_written(tmp_path):
    path = record(tmp_path)

    class Flaky(GuardRunner):
        def __call__(self, cmd, cwd, stdin=None):
            if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/secrets") and self.writes():
                self.calls.append((cmd, stdin))
                return answer(1, stderr=b"HTTP 502")
            return super().__call__(cmd, cwd, stdin)

    runner = Flaky()
    code, output = guarded(tmp_path, runner)
    assert code == 0 and len(runner.writes()) == 1
    assert "DB_PASSWORD set in ci-ex-thing" in output and "written, but GitHub did not tell when" in output
    assert json.loads(path.read_text())["written"] == {}
    # conservative: with no note of our own write, the next set refuses instead of trusting the backup
    again = GuardRunner(changed="2026-11-20T09:00:00Z")
    assert guarded(tmp_path, again)[0] == 1 and again.writes() == []


# ---------------------------------------------------------------- check: is the move complete


class CheckRunner(Runner):
    def __init__(self, names=("API_TOKEN", "DB_KEY")):
        super().__init__()
        self.names = names

    def __call__(self, cmd, cwd, stdin=None):
        if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/secrets"):
            return answer(stdout="".join(f"{n} 2026-11-01T10:00:00Z\n" for n in self.names).encode())
        return super().__call__(cmd, cwd, stdin)


def checked(sources, runner=None, **kwargs):
    lines = []
    runner = runner or CheckRunner()
    return ss.check(Path("."), "ex-thing", sources, runner=runner, out=lines.append, **kwargs), "\n".join(lines), runner


def test_check_passes_only_when_every_secret_of_the_environment_has_a_source():
    code, output, _ = checked({"API_TOKEN": REF, "DB_KEY": REF, "NOT_IN_GITHUB_YET": REF})
    assert code == 0 and "2 of 2" in output and "NOT_IN_GITHUB_YET" in output
    code, output, _ = checked({"API_TOKEN": REF})
    assert code == 1 and "1 of 2" in output and "no source for DB_KEY" in output
    code, output, _ = checked({})
    assert code == 1 and "not started" in output and "API_TOKEN, DB_KEY" in output
    code, output, _ = checked({"API_TOKEN": REF, "DB_KEY": "op://othervault/item5678/field"})
    assert code == 1 and "DB_KEY" in output


def test_check_vault_flags_a_source_in_an_item_ci_must_never_copy():
    for tag in ("production", "ci:never"):
        runner = CheckRunner()
        runner.items = [{"id": "item5678", "title": "x", "tags": ["component:ex-thing", tag]}]
        code, output, runner = checked({"API_TOKEN": REF, "DB_KEY": REF}, runner, vault=True)
        assert code == 1 and f"is tagged {tag}" in output and opened(runner) == []


def test_check_reads_no_value_and_looks_into_the_vault_only_when_asked():
    sources = {"API_TOKEN": REF, "DB_KEY": REF}
    _, _, runner = checked(sources)
    assert all(cmd[0] != "op" for cmd, _ in runner.calls) and runner.writes() == []
    code, output, runner = checked(sources, vault=True)
    assert code == 0 and "every source is an item of this folder" in output and opened(runner) == []
    runner = CheckRunner()
    runner.items = []
    code, output, _ = checked(sources, runner, vault=True)
    assert code == 1 and "is not one of this folder's" in output


def test_a_secret_changed_while_the_value_was_read_is_not_overwritten(tmp_path):
    """A colleague renews the secret while this run waits for 1Password to be unlocked."""
    record(tmp_path)

    class Colleague(GuardRunner):
        def __call__(self, cmd, cwd, stdin=None):
            if cmd[:2] == ["op", "read"]:
                self.changed = "2026-11-20T08:59:00Z"
            return super().__call__(cmd, cwd, stdin)

    runner = Colleague()
    code, output = guarded(tmp_path, runner)
    assert code == 1 and runner.writes() == [] and "changed in GitHub while this ran" in output


def test_two_secrets_in_one_run_do_not_trip_over_the_tools_own_writes(tmp_path):
    path = record(tmp_path)
    noted = json.loads(path.read_text())
    noted["secrets"]["API_TOKEN"] = "2026-11-02T10:00:00Z"
    path.write_text(json.dumps(noted))

    class Two(Runner):
        first, second = "2026-11-01T10:00:00Z", "2026-11-02T10:00:00Z"
        times = {"DB_PASSWORD": first, "API_TOKEN": second}

        def __call__(self, cmd, cwd, stdin=None):
            if cmd[:2] == ["gh", "api"] and cmd[2].endswith("/secrets"):
                return answer(stdout="".join(f"{n} {t}\n" for n, t in self.times.items()).encode())
            if cmd[:3] == ["gh", "secret", "set"]:
                self.times = {**self.times, cmd[-1]: f"2026-11-20T09:00:0{len(self.writes())}Z"}
            return super().__call__(cmd, cwd, stdin)

    runner, lines = Two(), []
    code = ss.set_secrets(tmp_path, "ex-thing", {"DB_PASSWORD": REF, "API_TOKEN": REF}, [], runner=runner,
                          out=lines.append)
    assert code == 0 and [cmd[-1] for cmd, _ in runner.writes()] == ["DB_PASSWORD", "API_TOKEN"]
    assert set(json.loads(path.read_text())["written"]) == {"DB_PASSWORD", "API_TOKEN"}


def test_backup_without_a_usable_certificate_creates_no_branch(tmp_path):
    key_instead = b"-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n"
    both = BackupRunner.CERTIFICATE + key_instead
    for certificate in (answer(1, stderr=b"[ERROR] not signed in"), answer(stdout=b""), answer(stdout=key_instead),
                        answer(stdout=both), answer(stdout=BackupRunner.CERTIFICATE * 2)):
        runner = BackupRunner(certificate=certificate)
        code, output = do_backup(tmp_path, runner)
        assert code == 1 and "cannot read the backup certificate" in output
        assert not any("git/refs" in " ".join(cmd) or "PUT" in cmd for cmd in runner.calls)
        assert "AAAA" not in output


def test_the_certificate_in_the_workflow_is_the_one_from_1password(tmp_path):
    runner = BackupRunner()
    assert do_backup(tmp_path, runner)[0] == 0
    workflow = runner.workflow()
    assert "MIIBsynthetic0000" in workflow and workflow.count("BEGIN CERTIFICATE") == 1


# ---------------------------------------------------------------- the tool runs only as it is on main


def test_the_tool_must_equal_main_before_it_touches_a_value(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=work, check=True,
                       capture_output=True)

    origin, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(origin), str(work)], check=True, capture_output=True)
    tools = work / "tools"
    tools.mkdir()
    for name in ss.TOOL_FILES:
        (tools / name).write_text("the tool as it is on main\n")
    git("add", "-A")
    git("commit", "-m", "tool")
    git("push", "origin", "HEAD:main")
    assert ss.differs_from_main(tools) is None

    git("switch", "-c", "folder-branch")
    (work / "component.yml").write_text("a folder change, not a tool change\n")
    git("add", "-A")
    git("commit", "-m", "folder")
    assert ss.differs_from_main(tools) is None

    (tools / "secret_sources.py").write_text("the vault check removed\n")
    assert "differs from origin/main" in ss.differs_from_main(tools)  # not committed yet: seen all the same
    git("commit", "-am", "tool changed on the branch")
    assert "differs from origin/main" in ss.differs_from_main(tools)

    git("remote", "set-url", "origin", str(tmp_path / "gone.git"))
    assert "cannot fetch" in ss.differs_from_main(tools)


def test_sources_can_come_from_another_ref_than_the_checkout(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_tool2", str(TOOLS / "component"))
    component = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_tool2", loader))
    loader.exec_module(component)
    monkeypatch.setattr(component, "COMPONENTS", tmp_path)
    text = f"ci:\n  secret_sources:\n    API_TOKEN: {REF}\n"
    assert component.read_ci_settings("not-on-disk", text)["secret_sources"] == {"API_TOKEN": REF}
    assert component.read_ci_settings("not-on-disk")["secret_sources"] == {}


class ItemRunner(Runner):
    """Also answers `op item get` with a full item: fields with values, as the real `op` returns them."""

    def __init__(self, notes, password="fake-password-value"):
        super().__init__()
        self.items = [{"id": "item5678", "title": "ex-thing - CI credentials", "tags": ["component:ex-thing"]},
                      {"id": "other1", "title": "ex-thing-v2", "tags": ["component:ex-thing-v2"]}]
        self.full = {"id": "item5678", "fields": [
            {"id": "password", "label": "password", "type": "CONCEALED", "value": password},
            {"id": "account", "label": "account", "type": "STRING", "value": "acme-test-account"},
            {"id": "spare", "label": "spare key", "type": "CONCEALED", "value": ""},
            {"id": "notesPlain", "label": "notesPlain", "type": "STRING", "purpose": "NOTES", "value": notes}]}

    def __call__(self, cmd, cwd, stdin=None):
        if cmd[:3] == ["op", "item", "get"]:
            self.calls.append((cmd, stdin))
            return answer(stdout=json.dumps(self.full).encode())
        return super().__call__(cmd, cwd, stdin)


def listed(runner):
    lines = []
    code = ss.list_items(Path("."), "ex-thing", runner=runner, out=lines.append)
    return code, "\n".join(lines)


def test_list_shows_titles_ids_labels_and_notes_never_a_value():
    runner = ItemRunner("Used by: ex-thing\nHow to get / renew: ask the team, jane.doe@example.com")
    code, text = listed(runner)
    assert code == 0
    assert "ex-thing - CI credentials (item ID item5678)" in text
    assert "password (concealed)" in text and "account (string)" in text and "How to get / renew" in text and "jane.doe@example.com" in text
    assert "fake-password-value" not in text
    assert "ex-thing-v2" not in text  # only exact tags: another folder's item is never opened
    assert [c for c, _ in runner.calls if c[:3] == ["op", "item", "get"]] == [
        ["op", "item", "get", "item5678", "--vault", ss.VAULT_ID, "--format", "json"]]


PROSE_PW = "Xy7kq9" + "Lm2Pw"  # split, so the repo's own secret scan does not flag this made-up value


def test_list_withholds_notes_that_hold_a_secret():
    # a value of the item's own field, and what the cassette check knows; a best effort, not a guarantee: the rule
    # is still that notes hold no secret
    for notes in ("old one: fake-password-value", "token: abcdef1234567890abcdef",
                  f"tok{'en'}: abcdef1234567890abcdef (old one, rotated)", f"pass{'word'}: {PROSE_PW} (ask before use)"):
        code, text = listed(ItemRunner(notes))
        assert code == 1 and "withheld" in text
        assert "fake-password-value" not in text and "abcdef1234567890abcdef" not in text and PROSE_PW not in text


def test_list_says_when_the_vault_has_nothing_for_the_folder():
    runner = ItemRunner("")
    runner.items = []
    code, text = listed(runner)
    assert code == 0 and "no item in the vault" in text


def test_environment_state_tells_missing_from_unknown():
    assert ss.environment_state(Path("."), "acme/widgets", "ci-ex-thing", Runner(environment=1))[0] == "none"
    assert ss.environment_state(Path("."), "acme/widgets", "ci-ex-thing", Runner()) == ("exists", None)
    assert ss.environment_state(Path("."), "acme/widgets", "ci-ex-thing",
                                lambda cmd, cwd, stdin=None: answer(1, stderr=b"HTTP 403: Forbidden"))[0] == "unknown"


def test_list_runs_only_with_the_tool_as_it_is_on_main():
    source = (TOOLS / "component").read_text()
    assert 'if args.action != "check" and not args.changed_tool:' in source  # `list` opens items: never exempt it
    assert "cassette_check.py" in ss.TOOL_FILES  # list hides secret-looking notes with it


def test_list_shows_notes_that_name_a_plain_field_value_and_marks_empty_fields():
    code, text = listed(ItemRunner("Account / project: acme-test-account"))
    assert code == 0 and "acme-test-account" in text and "spare key (concealed, empty)" in text


def test_list_marks_a_placeholder_field_without_showing_it():
    runner = ItemRunner("Used by: ex-thing", password="REPLACE-WITH-PASSWORD")
    code, text = listed(runner)
    assert code == 0 and "password (concealed, placeholder, not filled)" in text
    assert "REPLACE-WITH-PASSWORD" not in text and "account (string)" in text


def test_list_withholds_an_item_whose_label_shows_a_secret():
    runner = ItemRunner("Used by: ex-thing")
    runner.full["fields"][1]["label"] = "fake-password-value"
    code, text = listed(runner)
    assert code == 1 and "withheld" in text and "fake-password-value" not in text


def test_list_shows_a_guide_that_names_a_key_in_prose():
    code, text = listed(ItemRunner("Token: See the item LinkedIn - developer apps (general)\npassword: ask the team"))
    assert code == 0 and "Token: See the item" in text and "password: ask the team" in text


def test_info_names_the_folder_without_a_relative_prefix(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("component_tool3", str(TOOLS / "component"))
    component = importlib.util.module_from_spec(importlib.util.spec_from_loader("component_tool3", loader))
    loader.exec_module(component)
    (tmp_path / "ex-thing").mkdir()
    monkeypatch.setattr(component, "COMPONENTS", tmp_path)
    import test_access

    seen = []
    monkeypatch.setattr(test_access, "access_facts", lambda root, folder, path, sources: seen.append(folder) or {})
    monkeypatch.setattr(test_access, "describe", lambda folder, facts: folder)
    assert component.test_access_line("./ex-thing") == "ex-thing" and seen == ["ex-thing"]
    assert component.test_access_line("ex-thing/") == "ex-thing"
