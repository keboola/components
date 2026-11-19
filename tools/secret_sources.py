"""Where a folder's CI secrets come from (`ci.secret_sources` in component.yml), behind
`tools/component secret-sources`.

`set` copies a value from 1Password into the folder's GitHub environment `ci-<folder>` of the repository it runs
in. The value stays in this process: it is never printed, logged or written to a file, so an agent may run it.
Needs the `op` and `gh` CLIs, signed in by a human. Rules: docs/testing.md, "Where CI secrets come from".
"""

import json
import os
import re
import subprocess

# The vault "Component Factory CI". Only its items may be copied to GitHub: a reference in a component.yml that
# points anywhere else (a personal vault, production credentials) is refused, so a pull request cannot make the
# human who runs `set` hand another secret to the tests.
VAULT_ID = "aunaey3g5isrfynnjn77khwpa4"
# op://<vault>/<item>/<field> or op://<vault>/<item>/<section>/<field>; vault and item by ID
REFERENCE = re.compile(rf"^op://{VAULT_ID}/[^/]+/[^/]+(/[^/]+)?$")
# GitHub's rule for secret names; also keeps a name from being read as an option of `gh`
SECRET_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _run(cmd, cwd, stdin=None):
    # GH_REPO would make `gh repo view` answer for another repository than the checkout
    env = {key: value for key, value in os.environ.items() if key != "GH_REPO"}
    return subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, env=env)


def _first_line(raw):
    text = raw.decode(errors="replace").strip() if raw else ""
    return text.splitlines()[0] if text else "no error message"


def set_secrets(root, folder, sources, names, runner=_run, out=print):
    """Copies each named secret (all of the folder's sources when `names` is empty) from its 1Password reference
    into the environment `ci-<folder>`. A secret is written only after its value was read whole and is not empty.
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
        out(f"{folder}: not a secret name: {', '.join(invalid)}")
        return 1
    malformed = [name for name, ref in selected.items() if not REFERENCE.match(ref)]
    if malformed:
        expected = f"op://{VAULT_ID}/<item>/<field>"
        out(f"{folder}: not a reference into the vault Component Factory CI ({expected}): {', '.join(malformed)}")
        return 1

    repo = runner(["gh", "repo", "view", "--json", "nameWithOwner"], root)
    if repo.returncode != 0:
        out(f"{folder}: cannot tell the GitHub repository: {_first_line(repo.stderr)}")
        return 1
    repo = json.loads(repo.stdout)["nameWithOwner"]
    # a missing environment is an error: `gh secret set` on it must never create one or write somewhere else
    found = runner(["gh", "api", f"repos/{repo}/environments/{environment}", "--silent"], root)
    if found.returncode != 0:
        out(f"{folder}: cannot use the environment {environment} of {repo}: {_first_line(found.stderr)}")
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
        written = runner(["gh", "secret", "set", "--env", environment, "--repo", repo, "--", name], root, read.stdout)
        if written.returncode != 0:
            out(f"{folder}: {name}: cannot write to {environment}: {_first_line(written.stderr)}")
            failed += 1
            continue
        out(f"{folder}: {name} set in {environment} of {repo}")
    return 1 if failed else 0
