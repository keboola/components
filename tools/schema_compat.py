"""Fail when a branch breaks the configuration schema of a component (AGENTS.md hard rule 1, docs/config-ui.md).

Used by `tools/component compat`. Compares `component_config/configSchema.json` and `configRowSchema.json` of every
changed component between the merge base and the working tree. Only what the diff changes is checked, so legacy
schemas never fail a branch that does not touch them. Self-contained: `compare(old, new)` works on two parsed schemas.

Findings (output is `<folder>: <finding>`, a row schema adds `(row)`):
  removed <key>                    a property is gone or renamed (a rename is a removal plus an addition)
  now required <key>               a key is added to `required`, or a new key is added to an existing `required`
  narrowed type <key>              the new `type` accepts less than the old one (integer -> number is fine)
  removed enum value <v> of <key>  an `enum` entry is gone
  removed <kw> option <o> of <key> a `oneOf`/`anyOf` option (by title, else position `#n`) has no counterpart
  removed <file>                   the schema file is deleted

Local `$ref`s (`#/definitions/...`, `#/$defs/...`) are resolved and `allOf` is folded in, so a key defined there is
checked like any other; each `oneOf`/`anyOf` option is compared with its counterpart together with what its parent
defines. Keys are configuration paths (`auth.#token`), never schema paths, so an allow line names the key itself.

A deliberate break needs a line in tools/compat.allow: `<folder-glob> <key-glob> <decision>`, where the decision is
the ticket (key or URL) or PR (URL) in which a human decided it. `*` matches anything. A line without it is an error.
Exit 0 clean, 1 findings, 2 error (git failure, unreadable or invalid JSON). Never prints a schema value except enum entries.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

SCHEMA_RX = re.compile(r"^components/([^/]+)/component_config/(configSchema|configRowSchema)\.json$")
DECISION_RX = re.compile(r"^[A-Z][A-Z0-9]+-\d+$|^#\d+$|^https://\S+$")


class GateError(Exception):
    """Something the check cannot decide: exit 2, never a pass."""


def git(root, *args, check=True):
    res = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True)
    if check and res.returncode:
        raise GateError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res


def merge_base(root, base):
    return git(root, "merge-base", base, "HEAD").stdout.decode().strip()


def changed_paths(root, base_sha):
    """Repo-relative paths changed between base_sha and the working tree (committed, uncommitted, untracked)."""
    tracked = git(root, "diff", "--name-only", "--no-renames", "-z", base_sha).stdout
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout
    return sorted({p for p in (tracked + b"\0" + untracked).decode("utf-8", "replace").split("\0") if p})


# ---------------------------------------------------------------- comparison


def _types(node):
    t = node.get("type")
    if t is None:
        return None
    return set(t) if isinstance(t, list) else {t}


def type_narrowed(old, new):
    """True when the new type set accepts less than the old one. A missing old or new type constrains nothing."""
    if old is None or new is None:
        return False
    return any(t not in new and not (t == "integer" and "number" in new) for t in old)


def _required(node):
    props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
    listed = node.get("required") if isinstance(node.get("required"), list) else []
    legacy = {k for k, v in props.items() if isinstance(v, dict) and v.get("required") is True}
    return {str(k) for k in listed} | legacy


def _pointer(root, ref):
    """The node a local `$ref` (`#/definitions/x`, `#/$defs/x`, any `#/...`) points to; {} when it is dangling."""
    node = root
    for part in ref[2:].split("/") if ref != "#" else []:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return {}  # a definition the schema no longer has: everything below it is gone
    return node


def _merge(into, part):
    """Fold the normalized schema `part` into `into` (an allOf branch, or a parent seen from a oneOf/anyOf option)."""
    own = into.get("properties", {})
    into["properties"] = {**own, **{k: v for k, v in part.get("properties", {}).items() if k not in own}}
    into["required"] = sorted(set(into.get("required", [])) | set(part.get("required", [])))
    for kw in ("type", "enum", "items"):
        if kw in part and kw not in into:
            into[kw] = part[kw]
    for kw in ("oneOf", "anyOf"):
        if part.get(kw):
            into[kw] = into.get(kw, []) + part[kw]
    return into


def normalize(node, root, refs=()):
    """`node` with local `$ref`s resolved and `allOf` folded in, so `compare` sees each property where a configuration
    has it. A `$ref` back into one being resolved (a recursive schema) becomes {}, which constrains nothing."""
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str) and ref.startswith("#"):
        if ref in refs:
            return {}
        siblings = {k: v for k, v in node.items() if k != "$ref"}
        target = _pointer(root, ref)
        return normalize({**target, **siblings} if isinstance(target, dict) else siblings, root, (*refs, ref))
    out = {k: v for k, v in node.items() if k not in ("properties", "required", "items", "allOf", "oneOf", "anyOf")}
    props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
    out["properties"] = {name: normalize(sub, root, refs) for name, sub in props.items()}
    out["required"] = sorted(_required(node))
    if isinstance(node.get("items"), dict):
        out["items"] = normalize(node["items"], root, refs)
    for kw in ("oneOf", "anyOf"):
        if isinstance(node.get(kw), list):
            out[kw] = [normalize(b, root, refs) for b in node[kw] if isinstance(b, dict)]
    for branch in node.get("allOf") if isinstance(node.get("allOf"), list) else []:
        _merge(out, normalize(branch, root, refs))
    return out


def _pair(old_branches, new_branches):
    """Pair each old oneOf/anyOf option with a new one: by title, else by position. None when it has no partner."""
    titles = {b["title"]: j for j, b in enumerate(new_branches) if isinstance(b.get("title"), str)}
    match = [titles.get(b.get("title")) if isinstance(b.get("title"), str) else None for b in old_branches]
    taken = {j for j in match if j is not None}
    for i, j in enumerate(match):
        if j is None and i < len(new_branches) and i not in taken:
            match[i] = i
            taken.add(i)
    return [(b, new_branches[j] if j is not None else None) for b, j in zip(old_branches, match)]


def _option_view(parent, branch):
    """An oneOf/anyOf option as a configuration sees it: the option plus what its parent defines for everyone."""
    shared = {k: v for k, v in parent.items() if k not in ("oneOf", "anyOf")}
    return _merge(dict(branch), shared)


def compare(old, new, key=""):
    """Breaking changes from schema `old` to `new` as a list of (key, text). Descends only into nodes in both.

    Local `$ref`s, `allOf`, `oneOf` and `anyOf` are followed (see `normalize`): a property removed inside any of them
    is a removal of that configuration key, reported under the key's path."""
    found = []
    for item in _compare(normalize(old, old), normalize(new, new), key):
        if item not in found:  # the parent's properties are seen once more from each oneOf/anyOf option
            found.append(item)
    return found


def _compare(old, new, key=""):
    found = []
    if not isinstance(old, dict) or not isinstance(new, dict):
        return found
    label = key or "<root>"
    if type_narrowed(_types(old), _types(new)):
        found.append((label, f"narrowed type {label}"))
    if isinstance(old.get("enum"), list) and isinstance(new.get("enum"), list):
        for value in old["enum"]:
            if value not in new["enum"]:
                found.append((label, f"removed enum value {json.dumps(value)} of {label}"))
    old_props = old.get("properties") if isinstance(old.get("properties"), dict) else {}
    new_props = dict(new.get("properties") if isinstance(new.get("properties"), dict) else {})
    for kw in ("oneOf", "anyOf"):  # a key moved into an option is not gone; the option comparison below judges it
        for branch in new.get(kw, []):
            for name, sub in branch.get("properties", {}).items():
                new_props.setdefault(name, sub)
    newly_required = _required(new) - _required(old)
    for name, sub in old_props.items():
        path = f"{key}.{name}" if key else name
        if name not in new_props:
            found.append((path, f"removed {path}"))
            continue
        if name in newly_required:
            found.append((path, f"now required {path}"))
        found += _compare(sub, new_props[name], path)
    for name in sorted(newly_required - set(old_props)):
        path = f"{key}.{name}" if key else name
        found.append((path, f"now required {path}"))
    if isinstance(old.get("items"), dict):
        path = f"{key}[]"
        if isinstance(new.get("items"), dict):
            found += _compare(old["items"], new["items"], path)
        else:
            found.append((path, f"removed {path}"))
    for kw in ("oneOf", "anyOf"):
        if not old.get(kw):
            continue
        if not new.get(kw):  # the options were inlined: each old option must still fit the new node
            for branch in old[kw]:
                found += _compare(_option_view(old, branch), new, key)
            continue
        for n, (branch, partner) in enumerate(_pair(old[kw], new[kw])):
            if partner is None:
                name = branch.get("title") if isinstance(branch.get("title"), str) else f"#{n + 1}"
                found.append((label, f"removed {kw} option {name} of {label}"))
            else:
                found += _compare(_option_view(old, branch), _option_view(new, partner), key)
    return found


# ---------------------------------------------------------------- allow file


def load_allow(root):
    """[(folder-glob, key-glob, decision)] from tools/compat.allow. A line without a decision is an error."""
    path = root / "tools" / "compat.allow"
    allowed = []
    if not path.is_file():
        return allowed
    try:
        lines = path.read_text().splitlines()
    except OSError as e:
        raise GateError(f"cannot read tools/compat.allow: {e}")
    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 3 or not DECISION_RX.match(parts[2]):
            raise GateError(f"tools/compat.allow:{n}: expected `<folder-glob> <key-glob> <ticket key | URL>`")
        allowed.append(tuple(parts))
    return allowed


def _glob(pattern, text):
    return re.fullmatch(".*".join(re.escape(p) for p in pattern.split("*")), text) is not None


def allowed_by(folder, key, allowed):
    for fglob, kglob, issue in allowed:
        if _glob(fglob, folder) and _glob(kglob, key):
            return issue
    return None


# ---------------------------------------------------------------- run


def _parse(data, what):
    try:
        return json.loads(data)
    except ValueError:
        raise GateError(f"{what}: not valid JSON")


def run(root, base, folders=()):
    """Compare the changed schemas of `folders` (all changed ones when empty). Returns 0, 1 or 2."""
    try:
        return _run(root, base, set(folders))
    except GateError as e:
        print(f"compat ERROR: {e}; a check that cannot decide is not a pass", file=sys.stderr)
        return 2


def _run(root, base, folders):
    base_sha = merge_base(root, base)
    allowed = load_allow(root)
    problems, compared, notes = 0, 0, []
    for rel in changed_paths(root, base_sha):
        m = SCHEMA_RX.match(rel)
        if not m or (folders and m[1] not in folders):
            continue
        folder, row = m[1], m[2] == "configRowSchema"
        suffix = " (row)" if row else ""
        if git(root, "cat-file", "-e", f"{base_sha}:{rel}", check=False).returncode:
            continue  # not in the base: a new schema cannot break a saved configuration
        old_raw = git(root, "show", f"{base_sha}:{rel}").stdout
        path = root / rel
        if not path.exists():
            findings = [("<file>", f"removed {path.name}")]
        else:
            try:
                new = _parse(path.read_bytes(), rel)
            except OSError as e:
                raise GateError(f"{rel}: unreadable ({e.strerror})")
            try:
                old = json.loads(old_raw)
            except ValueError:
                notes.append(f"{rel}: not valid JSON in the base, not compared")
                continue
            findings = compare(old, new)
        compared += 1
        for key, text in findings:
            issue = allowed_by(folder, key, allowed)
            if issue:
                print(f"{folder}: {text}{suffix} (allowed by {issue})")
            else:
                print(f"{folder}: {text}{suffix}")
                problems += 1
    for note in notes:
        print(f"compat NOTE: {note}", file=sys.stderr)
    if problems:
        print(
            f"compat FAILED: {problems} breaking schema change(s). Saved configurations keep their keys "
            "(docs/config-ui.md). Add a new optional key instead, or get a human decision (ticket or PR) and "
            "list it in tools/compat.allow.",
            file=sys.stderr,
        )
        return 1
    print(f"compat OK: {compared} changed schema file(s) compared")
    return 0
