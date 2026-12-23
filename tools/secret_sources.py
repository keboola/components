"""Where a folder's CI secrets come from (`ci.secret_sources` in component.yml), behind
`tools/component secret-sources`.

`set` copies a value from 1Password into the folder's GitHub environment `ci-<folder>` of the repository it runs
in. `backup` saves the environment's current secrets, encrypted, before anything replaces them; `restore` puts them
back. A value stays inside these processes: it is never printed, logged or written to a file in the clear, so an
agent may run all three. Needs the `gh`, `op` and `openssl` CLIs, signed in by a human.
Rules: docs/testing.md, "Where CI secrets come from".
"""

import base64
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# The vault "Component Factory CI". Only its items may be copied to GitHub: a reference in a component.yml that
# points anywhere else (a personal vault, production credentials) is refused, so a pull request cannot make the
# human who runs `set` hand another secret to the tests.
VAULT_ID = "aunaey3g5isrfynnjn77khwpa4"
# op://<vault>/<item>/<field> or op://<vault>/<item>/<section>/<field>; vault and item by ID
REFERENCE = re.compile(rf"^op://{VAULT_ID}/[^/]+/[^/]+(/[^/]+)?$")
# A secret name as GitHub stores it: upper case (GitHub turns `api_token` into `API_TOKEN`). Anything else is
# refused, so a name here always equals the name GitHub lists; a lower-case twin of an existing secret would
# otherwise look new and be replaced without a backup. Also keeps a name from being read as an option of `gh`.
SECRET_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")

# The key pair of the backups is one 1Password item in the same vault, "CI secrets backup key": the field
# `certificate` is the public half (`backup` reads it and the CI job encrypts for it), the field `private key`
# opens a backup (only `restore` reads it). Both halves sit in one item, so they change together and a backup can
# always be opened; renewing the pair needs no change here. The item is fixed here, like the vault: a pull request
# cannot make a backup readable by someone else.
BACKUP_ITEM = "entred7yivvahpp3bw4smbsqga"
BACKUP_KEY = f"op://{VAULT_ID}/{BACKUP_ITEM}/private key"
BACKUP_CERTIFICATE = f"op://{VAULT_ID}/{BACKUP_ITEM}/certificate"
SECRET_TYPES = ("CONCEALED", "SSHKEY", "OTP")  # field types whose value is a secret; `list` never prints a value
NEVER_IN_CI = "ci:never"  # tag of an item that a folder uses but whose values must not be copied to CI
PRODUCTION = "production"  # tag of an item whose value the platform uses for customers: never copied to CI
PLACEHOLDER = "REPLACE-WITH-"  # start of the value a field gets until a human pastes the real one
BACKUP_DIR = Path(".dev") / "secret-backups"  # .dev/ is git-ignored
BACKUP_BRANCH = "secrets-backup/"
BACKUP_WORKFLOW = ".github/workflows/secrets-backup-temporary.yml"


def _run(cmd, cwd, stdin=None):
    # GH_REPO would make `gh repo view` answer for another repository than the checkout
    env = {key: value for key, value in os.environ.items() if key != "GH_REPO"}
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, env=env)


def _first_line(raw):
    text = raw.decode(errors="replace").strip() if raw else ""
    return text.splitlines()[0] if text else "no error message"


TOOL_FILES = ("secret_sources.py", "component", "cassette_check.py")  # cassette_check: list hides notes with it


def differs_from_main(tools_dir, runner=_run):
    """Why this tool must not touch a value right now, or None: its files must be the ones on the default branch
    of the kit's repository, fetched just now, with no local change. The vault, the tag check and the backup item
    are fixed in these files, and a branch that adds a folder's sources could change them as well. This catches a
    changed tool; a tool rewritten on purpose would also drop this check, which is why the playbook runs `set`
    from a clean checkout of main when the branch was prepared by someone else."""
    fetched = runner(["git", "fetch", "--quiet", "origin"], tools_dir)
    head = runner(["git", "rev-parse", "--abbrev-ref", "origin/HEAD"], tools_dir)
    base = head.stdout.decode().strip() if head.returncode == 0 and head.stdout.strip() else "origin/main"
    if fetched.returncode != 0:
        return f"cannot fetch {base} to compare this tool with it: {_first_line(fetched.stderr)}"
    same = runner(["git", "diff", "--quiet", base, "--", *TOOL_FILES], tools_dir)
    if same.returncode == 0:
        return None
    if same.returncode == 1:
        return f"this tool differs from {base} ({', '.join('tools/' + name for name in TOOL_FILES)})"
    return f"cannot compare this tool with {base}: {_first_line(same.stderr)}"


def set_secrets(root, folder, sources, names, runner=_run, out=print, need_backup=True):
    """Copies each named secret (all of the folder's sources when `names` is empty) from its 1Password reference
    into the environment `ci-<folder>`. A secret is written only after its value was read whole and is not empty,
    and only when the folder's backup still holds the value it replaces (`need_backup`).
    Returns 0 when every secret was set."""
    environment = f"ci-{folder}"
    if not sources:
        out(f"{folder}: no ci.secret_sources in component.yml, nothing to set")
        return 1
    unknown = [name for name in names if name not in sources]
    if unknown:
        out(f"{folder}: no source in ci.secret_sources for {', '.join(unknown)}")
        return 1
    selected = {name: sources[name] for name in (names or sources)}
    invalid = [name for name in selected if not SECRET_NAME.match(name)]
    if invalid:
        out(f"{folder}: not a secret name as GitHub stores it (upper case, digits, _): {', '.join(invalid)}")
        return 1
    malformed = [name for name, ref in selected.items() if not REFERENCE.match(ref)]
    if malformed:
        expected = f"op://{VAULT_ID}/<item>/<field>"
        out(f"{folder}: not a reference into the vault Component Factory CI ({expected}): {', '.join(malformed)}")
        return 1

    repo = _repository(root, folder, environment, runner, out)
    if not repo:
        return 1
    foreign = _foreign_items(root, folder, selected, runner)
    if foreign:
        out(f"{folder}: {foreign}; no item opened, nothing written")
        return 1
    record, seen = None, None
    if need_backup:
        record, problem, seen = _covering_backup(root, folder, environment, repo, list(selected), runner)
        if problem:
            out(f"{folder}: {problem}; run `secret-sources backup {folder}` first, nothing written")
            return 1

    failed = 0
    for name, ref in selected.items():
        read = runner(["op", "read", "--no-newline", ref], root)
        # only stderr is ever shown: stdout is the value
        if read.returncode != 0:
            out(f"{folder}: {name}: cannot read {ref}: {_first_line(read.stderr)}")
            failed += 1
            continue
        if not read.stdout.strip():
            out(f"{folder}: {name}: {ref} is empty, nothing written")
            failed += 1
            continue
        if read.stdout.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(PLACEHOLDER.encode()):
            out(f"{folder}: {name}: {ref} still holds a placeholder ({PLACEHOLDER}...), nothing written; paste the "
                f"value into the item first")
            failed += 1
            continue
        if seen is not None:
            # Reading from 1Password can wait minutes for a human to unlock it. Look once more right before the
            # write: if the secret changed meanwhile, someone else is renewing it and their value is not in the
            # backup. GitHub has no "write only if unchanged", so a gap of a moment remains: one person renews a
            # folder at a time.
            latest = _changed(root, environment, repo, runner)
            if latest is None or latest.get(name) != seen.get(name):
                out(f"{folder}: {name}: changed in GitHub while this ran (or GitHub did not answer); not written. "
                    f"Someone else may be renewing it: talk to them, then back up again")
                failed += 1
                continue
        failed += not _write(root, folder, environment, repo, name, read.stdout, runner, out, record)
        if seen is not None and record:
            seen[name] = record[1]["written"].get(name, seen.get(name))
    return 1 if failed else 0


def coverage(now, sources):
    """(missing, unused, malformed): secrets of the environment without a source, sources without a secret, and
    sources that are not an upper-case name with a reference into the vault. Names only."""
    missing = sorted(name for name in now if name not in sources)
    unused = sorted(name for name in sources if name not in now)
    malformed = sorted(name for name, ref in sources.items() if not SECRET_NAME.match(name) or not REFERENCE.match(ref))
    return missing, unused, malformed


def check(root, folder, sources, runner=_run, out=print, vault=False):
    """Is the folder's move complete: does every secret of `ci-<folder>` have a source? Names only; with `vault`
    also that every source is an item of this folder in 1Password (needs `op`). Returns 0 when nothing is wrong."""
    environment = f"ci-{folder}"
    repo = _repository(root, folder, environment, runner, out)
    if not repo:
        return 1
    now = _changed(root, environment, repo, runner)
    if now is None:
        out(f"{folder}: cannot list the secrets of {environment}")
        return 1
    missing, unused, malformed = coverage(now, sources)
    if not sources:
        out(f"{folder}: not started: none of the {len(now)} secret(s) of {environment} has a source "
            f"({', '.join(sorted(now))})")
        return 1
    out(f"{folder}: {len(now) - len(missing)} of {len(now)} secret(s) of {environment} have a source")
    if missing:
        out(f"{folder}: no source for {', '.join(missing)}")
    if malformed:
        out(f"{folder}: not an upper-case name with a reference into the vault: {', '.join(malformed)}")
    if unused:
        out(f"{folder}: a source without a secret in {environment} (allowed): {', '.join(unused)}")
    foreign = None
    if vault and not malformed:
        foreign = _foreign_items(root, folder, sources, runner)
        out(f"{folder}: {foreign}" if foreign else f"{folder}: every source is an item of this folder in 1Password")
    return 1 if missing or malformed or foreign else 0


def _folder_items(root, folder, runner):
    """The folder's items in the vault ([{id, title, tags}], None), or (None, why). `op item list` returns IDs,
    titles and tags and no field."""
    tag = f"component:{folder}"
    listed = runner(["op", "item", "list", "--vault", VAULT_ID, "--tags", tag, "--format", "json"], root)
    try:
        items = json.loads(listed.stdout or b"[]") if listed.returncode == 0 else None
    except ValueError:
        items = None
    if not isinstance(items, list):
        return None, f"cannot list the items tagged {tag} in 1Password: {_first_line(listed.stderr)}"
    # the tag filter of `op` also matches nested tags (component:<folder>/...): keep exact matches only
    return [item for item in items if isinstance(item, dict) and tag in (item.get("tags") or [])], None


def list_items(root, folder, runner=_run, out=print):
    """What the vault knows about the folder, for a human and an agent to read together: each item tagged
    `component:<folder>` with its title, ID, tags, field labels and notes. Notes hold no secret (docs/testing.md);
    no other field value is ever printed: the output is built from an allowlist of keys, never from the raw item."""
    items, why = _folder_items(root, folder, runner)
    if items is None:
        out(f"{folder}: {why}")
        return 1
    if not items:
        out(f"{folder}: no item in the vault Component Factory CI has the tag component:{folder}")
        return 0
    failed = 0
    for item in sorted(items, key=lambda i: str(i.get("title"))):
        if item.get("id") == BACKUP_ITEM:
            continue
        got = runner(["op", "item", "get", str(item.get("id")), "--vault", VAULT_ID, "--format", "json"], root)
        try:
            full = json.loads(got.stdout) if got.returncode == 0 else None
        except ValueError:
            full = None
        head = f"== {item.get('title')} (item ID {item.get('id')}); tags: {', '.join(item.get('tags') or [])}"
        if not isinstance(full, dict):
            out(head)
            out("   cannot read the item (is 1Password unlocked?)")
            failed = 1
            continue
        fields = [f for f in full.get("fields") or [] if isinstance(f, dict)]
        notes = [f for f in fields if f.get("purpose") == "NOTES"]
        secrets = [str(f["value"]) for f in fields if f.get("value") and
                   (f.get("type") in SECRET_TYPES or f.get("purpose") == "PASSWORD")]
        labels = [f"{f.get('label')} ({str(f.get('type', '')).lower()}{_state(f.get('value'))})"
                  for f in fields if f not in notes]
        text = str(notes[0].get("value") or "").strip() if notes else ""
        shown = [head, f"   fields: {', '.join(labels) if labels else 'none'}"]
        found = _secret_in(text, secrets) or ("a field value" if any(v in "\n".join(shown) for v in secrets) else None)
        if found:
            out(f"== item ID {item.get('id')}: withheld, it looks like it shows a secret ({found}); move it into a "
                f"concealed field")
            failed = 1
            continue
        shown.append("   notes:" if text else "   notes: none")
        shown += [f"     {line}" for line in text.splitlines()]
        for line in shown:
            out(line)
    return failed


def _state(value):
    """How `list` marks a field next to its type: empty, a placeholder a human has not replaced yet, or filled."""
    if not value:
        return ", empty"
    return ", placeholder, not filled" if str(value).lstrip("\ufeff \t\r\n").startswith(PLACEHOLDER) else ""


def _secret_in(text, values):
    """The first kind of secret the notes seem to hold, or None: a value of one of the item's fields, or what the
    cassette check calls a secret. E-mail addresses are allowed: notes may name colleagues. A key followed by prose
    ("Token: see the item X") is a guide, not a value: its first word is a plain word ("see", "See") and more words
    follow. "password: Xy7-real (old)" still counts: its first word is not plain."""
    import cassette_check

    for pos, category in cassette_check.scan_text(text, values):
        if category == "email":
            continue
        if category == "secret-key" and re.match(r"[A-Z]?[a-z]{1,12} +\S", text[pos:].split("\n", 1)[0].strip()):
            continue
        return "a field value" if category == "local-secret" else category
    return None


def _foreign_items(root, folder, selected, runner):
    """Why some reference must not be copied into this folder's environment, or None. An item may feed a folder
    only when it carries the tag `component:<folder>`: a pull request cannot point a folder at another folder's
    credentials, or at the key that opens the backups. The folder's items come from `op item list`, which returns
    IDs, titles and tags and no field: an item that is not the folder's is never opened. A reference must name the
    item by its ID. An item also tagged `ci:never` belongs to the folder (it is found by the folder's tag) but only
    renews other credentials, an admin login for example: none of its fields may reach CI. Neither may an item
    tagged `production`: its value is the one the platform uses for customers."""
    tag = f"component:{folder}"
    items, why = _folder_items(root, folder, runner)
    if items is None:
        return why
    own = {item.get("id") for item in items}
    never = {item.get("id") for item in items if NEVER_IN_CI in (item.get("tags") or [])}
    production = {item.get("id") for item in items if PRODUCTION in (item.get("tags") or [])}
    own.discard(BACKUP_ITEM)
    for name, ref in selected.items():
        item = ref.split("/")[3]
        if item == BACKUP_ITEM:
            return f"{name}: the backup key is never a source"
        if item in own and item in never:
            return f"{name}: the item {item} is tagged {NEVER_IN_CI} (it renews credentials, it is not for CI)"
        if item in own and item in production:
            return f"{name}: the item {item} is tagged {PRODUCTION} (a value customers use, never copied to CI)"
        if item not in own:
            return f"{name}: the item {item} is not one of this folder's (no item with that ID has the tag {tag})"
    return None


def repo_name(root, runner=_run):
    """The GitHub repository of this checkout (`owner/name`) and None, or None and why not."""
    repo = runner(["gh", "repo", "view", "--json", "nameWithOwner"], root)
    if repo.returncode != 0:
        return None, _first_line(repo.stderr)
    try:
        return json.loads(repo.stdout)["nameWithOwner"], None
    except (ValueError, KeyError, TypeError):
        return None, "gh repo view gave no repository name"


def environment_state(root, repo, environment, runner=_run):
    """("exists" | "none" | "unknown", why): "none" only when GitHub says 404, any other failure is "unknown"."""
    found = runner(["gh", "api", f"repos/{repo}/environments/{environment}", "--silent"], root)
    if found.returncode == 0:
        return "exists", None
    why = _first_line(found.stderr)
    # with read access to the repository (repo_name answered), a 404 means the environment does not exist
    return ("none" if b"HTTP 404" in (found.stderr or b"") else "unknown"), why


def _repository(root, folder, environment, runner, out):
    """The repository of this checkout, if it has the environment; None (after saying why) otherwise."""
    repo, why = repo_name(root, runner)
    if not repo:
        out(f"{folder}: cannot tell the GitHub repository: {why}")
        return None
    # a missing environment is an error: `gh secret set` on it must never create one or write somewhere else
    state, why = environment_state(root, repo, environment, runner)
    if state != "exists":
        out(f"{folder}: cannot use the environment {environment} of {repo}: {why}")
        return None
    return repo


def _write(root, folder, environment, repo, name, value, runner, out, record=None):
    written = runner(["gh", "secret", "set", "--env", environment, "--repo", repo, "--", name], root, value)
    if written.returncode != 0:
        out(f"{folder}: {name}: cannot write to {environment}: {_first_line(written.stderr)}")
        return False
    out(f"{folder}: {name} set in {environment} of {repo}")
    if record:
        # remember our own change, so the next `set` of this secret still trusts the backup
        path, noted = record
        when = (_changed(root, environment, repo, runner) or {}).get(name)
        if when:
            noted["written"][name] = when
            path.write_text(json.dumps(noted, indent=2) + "\n")
        else:
            # the secret IS replaced; only the note failed. Without it the next `set` of this secret refuses and
            # asks for a new backup, which is the safe side. The old value stays in the current backup file.
            out(f"{folder}: {name}: written, but GitHub did not tell when; the backup record was not updated, so "
                f"the next set of {name} will ask for a new backup (keep {path.with_suffix('.enc').name}: it "
                f"holds the old value)")
    return True


def _changed(root, environment, repo, runner):
    """When each secret of the environment was last changed: {name: time}. Names and times only; None if GitHub
    did not answer."""
    listed = runner(["gh", "api", f"repos/{repo}/environments/{environment}/secrets", "--paginate", "--jq",
                     '.secrets[] | "\\(.name) \\(.updated_at)"'], root)
    if listed.returncode != 0:
        return None
    return dict(line.split(" ", 1) for line in listed.stdout.decode().splitlines() if " " in line)


def _own_files(root, folder, suffix):
    # the folder's own files only: "ex-thing-*" would also match the backups of "ex-thing-v2"
    own = re.compile(rf"^{re.escape(folder)}-\d{{8}}T\d{{6}}Z\.{suffix}$")
    return sorted(p for p in (Path(root) / BACKUP_DIR).glob(f"*.{suffix}") if own.match(p.name))


def _covering_backup(root, folder, environment, repo, names, runner):
    """The folder's newest backup record if it still holds the value of every secret about to be replaced:
    ((path, record), None, times), or (None, why not, None); `times` is when GitHub says each secret was last
    changed, as seen now. A secret that is not in GitHub yet has nothing to lose. A secret is
    covered when nobody but this tool changed it since the backup: its time of last change is the one the backup
    saw, or the one this tool left."""
    now = _changed(root, environment, repo, runner)
    if now is None:
        return None, f"cannot list the secrets of {environment}", None
    records = _own_files(root, folder, "json")
    if not records:
        return (None, None, now) if not any(name in now for name in names) else (None, "no backup of this folder", None)
    path = records[-1]
    try:
        noted = json.loads(path.read_text())
        noted.setdefault("written", {})
        if noted["environment"] != environment or noted["repository"] != repo or not path.with_suffix(".enc").is_file():
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return None, f"{path.name} is not a backup record of {environment} in {repo}", None
    stale = [name for name in names if name in now
             and now[name] not in (noted["secrets"].get(name), noted["written"].get(name) or None)]
    if stale:
        return None, f"{', '.join(stale)} changed in GitHub since the backup {path.name}", None
    return (path, noted), None, now


# ---------------------------------------------------------------- backup and restore

# Runs once on a temporary branch, in the folder's environment. GitHub gives a secret's value only to a job, so a
# job is the only way to save it. The job gets the listed secrets and no other (each one by name; never the whole
# `secrets` context, which would also hold the repository's and the organization's), writes nothing to its log and
# uploads only the encrypted file.
WORKFLOW = """\
name: secrets-backup (temporary)
on:
  push:
    branches: ["{branch}"]
permissions: {{}}
jobs:
  backup:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    environment: {environment}
    steps:
      - name: Encrypt the secrets of {environment}
        env:
{secrets}
          NAMES: "{names}"
          ENVIRONMENT: {environment}
          REPOSITORY: ${{{{ github.repository }}}}
          CERTIFICATE: |
{certificate}
        run: |
          set -euo pipefail
          umask 077
          printf '%s' "$CERTIFICATE" > certificate.pem
          jq -cn --arg names "$NAMES" --arg environment "$ENVIRONMENT" --arg repository "$REPOSITORY" '
              ($names | split(" ") | sort) as $n
              | ($ENV | with_entries(select(.key | startswith("BACKUP_SECRET_")) | .key |= ltrimstr("BACKUP_SECRET_")))
                as $s
              | if ($s | keys) == $n and all($s[]; length > 0) then
                  {{environment: $environment, repository: $repository, secrets: $s}}
                else error("a listed secret is missing or empty") end' \\
            | openssl cms -encrypt -aes-256-cbc -binary -outform DER -out backup.enc certificate.pem
          test -s backup.enc
      - uses: actions/upload-artifact@v4
        with:
          name: secrets-backup
          path: backup.enc
          retention-days: 1
"""


def backup(root, folder, runner=_run, out=print, wait=time.sleep, now=None):
    """Saves the current secrets of `ci-<folder>` to .dev/secret-backups/, encrypted for the certificate in
    1Password (BACKUP_CERTIFICATE). Returns 0 when the file was saved; the temporary branch is deleted either way."""
    environment = f"ci-{folder}"
    repo = _repository(root, folder, environment, runner, out)
    if not repo:
        return 1
    seen = _changed(root, environment, repo, runner)
    names = sorted(seen or {})
    if not names or not all(SECRET_NAME.match(name) for name in names):
        out(f"{folder}: cannot list the secrets of {environment}")
        return 1

    got = runner(["op", "read", "--no-newline", BACKUP_CERTIFICATE], root)
    certificate = got.stdout.decode(errors="replace").strip() if got.returncode == 0 else ""
    # exactly one certificate and nothing else: never let a private key travel into a workflow file
    if (len(re.findall(r"-----BEGIN CERTIFICATE-----", certificate)) != 1 or "PRIVATE KEY" in certificate
            or not re.fullmatch(r"-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----", certificate)):
        out(f"{folder}: cannot read the backup certificate from 1Password ({BACKUP_CERTIFICATE}): "
            f"{_first_line(got.stderr) if got.returncode else 'the field does not hold one certificate'}")
        return 1

    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    branch = f"{BACKUP_BRANCH}{folder}-{stamp}"
    workflow = WORKFLOW.format(
        branch=branch, environment=environment, names=" ".join(names),
        secrets="\n".join(f"          BACKUP_SECRET_{name}: ${{{{ secrets.{name} }}}}" for name in names),
        certificate="\n".join("            " + line.strip() for line in certificate.splitlines()))
    base = runner(["gh", "api", f"repos/{repo}", "--jq", ".default_branch"], root)
    head = runner(["gh", "api", f"repos/{repo}/git/ref/heads/{base.stdout.decode().strip()}", "--jq", ".object.sha"],
                  root)
    if base.returncode != 0 or head.returncode != 0:
        out(f"{folder}: cannot read the default branch of {repo}: {_first_line(head.stderr or base.stderr)}")
        return 1
    created = runner(["gh", "api", f"repos/{repo}/git/refs", "-f", f"ref=refs/heads/{branch}", "-f",
                      f"sha={head.stdout.decode().strip()}", "--silent"], root)
    if created.returncode != 0:
        out(f"{folder}: cannot create the branch {branch}: {_first_line(created.stderr)}")
        return 1
    try:
        pushed = runner(["gh", "api", "-X", "PUT", f"repos/{repo}/contents/{BACKUP_WORKFLOW}", "-f",
                         f"message=Temporary: back up the secrets of {environment}", "-f", f"branch={branch}", "-f",
                         f"content={base64.b64encode(workflow.encode()).decode()}", "--silent"], root)
        if pushed.returncode != 0:
            out(f"{folder}: cannot add the workflow to {branch}: {_first_line(pushed.stderr)}")
            return 1
        run_id = _finished_run(root, folder, repo, branch, runner, out, wait)
        if not run_id:
            return 1
        target = Path(root) / BACKUP_DIR / f"{folder}-{stamp}.enc"
        with tempfile.TemporaryDirectory() as tmp:
            got = runner(["gh", "run", "download", run_id, "--repo", repo, "--name", "secrets-backup", "--dir", tmp],
                         root)
            saved = Path(tmp) / "backup.enc"
            if got.returncode != 0 or not saved.is_file() or not saved.stat().st_size:
                out(f"{folder}: cannot download the backup of run {run_id}: {_first_line(got.stderr)}")
                return 1
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(saved.read_bytes())
            target.chmod(0o600)
        # next to it, in the clear: where the backup is from and when each secret was last changed. `set` reads
        # it to tell whether the backup still holds what it is about to replace. Names and times, no values.
        record = {"environment": environment, "repository": repo, "secrets": seen, "written": {}}
        target.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n")
        out(f"{folder}: {len(names)} secret(s) of {environment} saved to {target.relative_to(root)}: {', '.join(names)}")
        return 0
    finally:
        gone = runner(["gh", "api", "-X", "DELETE", f"repos/{repo}/git/refs/heads/{branch}", "--silent"], root)
        if gone.returncode != 0:
            out(f"{folder}: DELETE THE BRANCH {branch} BY HAND: {_first_line(gone.stderr)}")


def _finished_run(root, folder, repo, branch, runner, out, wait, tries=60, pause=10):
    """The id of the backup run on `branch` once it succeeded; None (after saying why) when it failed or never came."""
    for _ in range(tries):
        runs = runner(["gh", "run", "list", "--repo", repo, "--branch", branch, "--json",
                       "databaseId,status,conclusion,workflowName"], root)
        try:
            found = [r for r in json.loads(runs.stdout or b"[]") if r["workflowName"].startswith("secrets-backup")]
        except ValueError:
            found = []
        if found and found[0]["status"] == "completed":
            if found[0]["conclusion"] == "success":
                return str(found[0]["databaseId"])
            out(f"{folder}: the backup run {found[0]['databaseId']} ended with {found[0]['conclusion']}")
            return None
        wait(pause)
    out(f"{folder}: the backup run on {branch} did not finish in {tries * pause} s")
    return None


def restore(root, folder, names, file=None, runner=_run, out=print):
    """Writes secrets from a backup file (the newest of the folder by default) back to `ci-<folder>`: all of them,
    or the named ones. Returns 0 when every one was written."""
    environment = f"ci-{folder}"
    files = _own_files(root, folder, "enc")
    path = Path(file) if file else (files[-1] if files else None)
    if not path or not path.is_file():
        out(f"{folder}: no backup file ({BACKUP_DIR}/{folder}-*.enc); run `secret-sources backup {folder}` first")
        return 1
    invalid = [name for name in names if not SECRET_NAME.match(name)]
    if invalid:
        out(f"{folder}: not a secret name: {', '.join(invalid)}")
        return 1
    repo = _repository(root, folder, environment, runner, out)
    if not repo:
        return 1
    key = runner(["op", "read", "--no-newline", BACKUP_KEY], root)
    if key.returncode != 0 or not key.stdout.strip():
        out(f"{folder}: cannot read the backup key from 1Password: {_first_line(key.stderr)}")
        return 1
    # the key goes in on stdin; the decrypted secrets come back on stdout and stay in this process
    plain = runner(["openssl", "cms", "-decrypt", "-inform", "DER", "-in", str(path), "-inkey", "/dev/stdin"], root,
                   key.stdout)
    try:
        saved = json.loads(plain.stdout) if plain.returncode == 0 else None
    except ValueError:
        saved = None
    secrets = saved.get("secrets") if isinstance(saved, dict) else None
    if not isinstance(secrets, dict) or not secrets:
        out(f"{folder}: cannot decrypt {path.name} (wrong key or a damaged file)")
        return 1
    # the file says where it was made: never write one environment's secrets into another
    if saved.get("environment") != environment or saved.get("repository") != repo:
        out(f"{folder}: {path.name} is a backup of {saved.get('environment')} in {saved.get('repository')}, "
            f"not of {environment} in {repo}; nothing written")
        return 1
    missing = [name for name in names if name not in secrets]
    if missing:
        out(f"{folder}: {path.name} does not hold {', '.join(missing)}; it holds {', '.join(sorted(secrets))}")
        return 1
    out(f"{folder}: restoring from {path.name}")
    record = None
    try:
        record = (path.with_suffix(".json"), json.loads(path.with_suffix(".json").read_text()))
        record[1].setdefault("written", {})
    except (OSError, ValueError):
        pass  # a backup without its record restores all the same
    failed = 0
    for name in names or sorted(secrets):
        if not SECRET_NAME.match(name) or not isinstance(secrets[name], str) or not secrets[name]:
            out(f"{folder}: {name}: no usable value in the backup, nothing written")
            failed += 1
            continue
        failed += not _write(root, folder, environment, repo, name, secrets[name].encode(), runner, out, record)
    return 1 if failed else 0
