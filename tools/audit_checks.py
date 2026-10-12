"""Checks of `tools/component audit` that read the schema, `component_config/` and a few source files.

Each check is `(key, description, fn(path, facts))` like the checks in `tools/component`, and counts as met
where it does not apply (no schema, no Python source). Rules: docs/config-ui.md, docs/component-standards.md.
Reads files, never writes.
"""

import ast
import json
import re
import warnings
from functools import lru_cache
from pathlib import Path

SCHEMAS = ("configSchema.json", "configRowSchema.json")

# files the sync reads (docs/developer-portal.md) plus the sample configs
STANDARD_FILES = {
    "component_short_description.md",
    "component_long_description.md",
    "configuration_description.md",
    "configSchema.json",
    "configRowSchema.json",
    "uiOptions.md",
    "logger",
    "loggerConfiguration.json",
    "licenseUrl.md",
    "documentationUrl.md",
    "sourceCodeUrl.md",
    "sample-config",
}

# text the old scaffold left in files nobody edited
STUBS = {
    "component_short_description.md": "Enter short description of the component here.",
    "component_long_description.md": "Enter long description of the component here.",
    "configuration_description.md": "Configuration description.",
}

OLD_TYPING = {
    "List", "Dict", "Set", "FrozenSet", "Tuple", "Type", "Optional", "Union",
    "Iterator", "Generator", "Iterable", "Callable", "Sequence", "Mapping",
}  # fmt: skip

SKIP_DIRS = {"component_config", "tests", "test", "docs", "vendor", "node_modules", ".git", ".venv", "venv"}
SKIP_SUFFIXES = {".md", ".lock", ".json", ".txt", ".csv", ".yaml", ".yml", ".neon"}
MAX_SOURCE_BYTES = 1_000_000


# ---------------------------------------------------------------- schema reading


@lru_cache(maxsize=512)
def load_schema(path, name):
    """The parsed schema (any JSON value), None when the file is absent, or the string 'invalid'."""
    f = Path(path) / "component_config" / name
    if not f.is_file():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return "invalid"


def schemas(path):
    return [(n, s) for n in SCHEMAS if (s := load_schema(str(path), n)) is not None]


def nodes(node):
    """Every schema node below and including `node`: the properties and `items`, recursively."""
    if not isinstance(node, dict):
        return
    yield node
    props = node.get("properties")
    if isinstance(props, dict):
        for child in props.values():
            yield from nodes(child)
    yield from nodes(node.get("items"))


def props_of(node):
    props = node.get("properties")
    return props if isinstance(props, dict) else {}


def option(node, key):
    opts = node.get("options")
    return opts.get(key) if isinstance(opts, dict) else None


def every_node(path):
    for _, s in schemas(path):
        yield from nodes(s)


# ---------------------------------------------------------------- schema checks


def schema_valid(path, t):
    return all(isinstance(s, dict) and s.get("type") == "object" and isinstance(s.get("properties"), dict) for _, s in schemas(path))


def schema_required(path, t):
    for n in every_node(path):
        req = n.get("required")
        if req is None:
            continue
        if not isinstance(req, list) or not all(isinstance(k, str) and k in props_of(n) for k in req):
            return False  # a key missing from properties, or the `"required": true` shorthand
    return True


def schema_secrets(path, t):
    for n in every_node(path):
        for key, child in props_of(n).items():
            if key.startswith("#") and not (isinstance(child, dict) and child.get("format") == "password"):
                return False
    return True


def schema_conditions(path, t):
    return not any(k in n for n in every_node(path) for k in ("dependencies", "oneOf", "allOf"))


def schema_enums(path, t):
    for n in every_node(path):
        if "enumNames" in n:
            return False
        titles = option(n, "enum_titles")
        if titles is not None and (not isinstance(n.get("enum"), list) or not isinstance(titles, list) or len(titles) != len(n["enum"])):
            return False
    return True


def async_of(n):
    a = option(n, "async")
    return a if isinstance(a, dict) else None


def schema_selects(path, t):
    for n in every_node(path):
        a = async_of(n)
        if a is None:
            continue
        if "autoload" in a and not isinstance(a["autoload"], list):
            return False
        if n.get("type") == "button":
            continue
        items = n.get("items") if isinstance(n.get("items"), dict) else {}
        if n.get("format") != "select" or not (isinstance(n.get("enum"), list) or isinstance(items.get("enum"), list)):
            return False
    return True


def schema_row_keys(path, t):
    root, row = load_schema(str(path), SCHEMAS[0]), load_schema(str(path), SCHEMAS[1])
    if not (isinstance(root, dict) and isinstance(row, dict)):
        return True
    return not set(props_of(root)) & set(props_of(row))


TAG = re.compile(r"<[A-Za-z/!][^>]*>")


def schema_tooltips(path, t):
    for n in every_node(path):
        tip = option(n, "tooltip")
        if isinstance(tip, str):
            bare = re.sub(r"`[^`]*`", "", re.sub(r"```.*?```", "", tip, flags=re.S))
            if TAG.search(bare):
                return False
    return True


def source_text(path):
    out = []
    for f in Path(path).rglob("*"):
        rel = f.relative_to(path).parts
        if f.is_file() and not SKIP_DIRS & set(rel) and f.suffix not in SKIP_SUFFIXES and f.stat().st_size < MAX_SOURCE_BYTES:
            out.append(f.read_text(errors="ignore"))
    return "\n".join(out)


def schema_actions(path, t):
    actions = {a["action"] for n in every_node(path) if (a := async_of(n)) and isinstance(a.get("action"), str)}
    if not actions:
        return True
    text = source_text(path)
    return all(re.search(rf"(?<![\w]){re.escape(a)}(?![\w])", text) for a in actions)


# ---------------------------------------------------------------- component_config/ metadata


def read(path, rel):
    f = Path(path) / rel
    return f.read_text(errors="ignore").strip() if f.is_file() else ""


def config_descriptions(path, t):
    cfg = Path(path) / "component_config"
    if not cfg.is_dir():
        return True
    for name, stub in STUBS.items():
        text = read(path, f"component_config/{name}")
        if (name != "configuration_description.md" and not text) or text == stub or "{{" in text:
            return False
    return True


def config_urls(path, t):
    if not (Path(path) / "component_config").is_dir():
        return True
    return all(read(path, f"component_config/{n}") for n in ("documentationUrl.md", "licenseUrl.md"))


def config_files(path, t):
    cfg = Path(path) / "component_config"
    return not cfg.is_dir() or all(f.name in STANDARD_FILES or f.name.startswith(".") for f in cfg.iterdir())


# ---------------------------------------------------------------- image, tests and source


def docker_no_secrets(path, t):
    return not re.search(r"^\s*(COPY|ADD)\b.*(\.env\b|secrets\.json)", read(path, "Dockerfile"), re.M | re.I)


def python_consistent(path, t):
    req = re.search(r'requires-python\s*=\s*"([^"]+)"', t["pyproject"])
    img = re.search(r"python:(\d+)\.(\d+)", read(path, "Dockerfile"))
    spec = re.search(r"(~=|==|>=|<=|>|<)?\s*(\d+)\.(\d+)", req.group(1)) if req else None
    if not (spec and img):
        return True
    op, want, have = spec.group(1) or "==", (int(spec.group(2)), int(spec.group(3))), (int(img.group(1)), int(img.group(2)))
    if op in ("~=", "=="):
        return have == want
    return have >= want if op in (">=", ">") else True


def fixtures_tracked(path, t):
    gi = read(path, ".gitignore")
    return not re.search(r"cassette", gi, re.I)


def source_trees(path):
    for f in sorted((Path(path) / "src").rglob("*.py")) if (Path(path) / "src").is_dir() else []:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # old code has bad escapes; not ours to report
                yield ast.parse(f.read_text(errors="ignore"))
        except (SyntaxError, ValueError):
            continue  # Python 2 or broken file: the component's own lint reports it


def no_legacy_typing(path, t):
    for tree in source_trees(path):
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.module == "typing" and any(a.name in OLD_TYPING for a in n.names):
                return False
    return True


def no_print(path, t):
    for tree in source_trees(path):
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print":
                return False
    return True


def ruff_up(path, t):
    if "ruff" not in t["pyproject"]:
        return True  # the `ruff` check already says so
    return re.search(r"""["']UP["']""", t["pyproject"]) is not None


CHECKS = [
    ("schema-valid", "schemas parse and are object schemas with properties", schema_valid),
    ("schema-required", "every `required` key is in `properties` (array form)", schema_required),
    ("schema-secrets", "every `#` key has `format: password`", schema_secrets),
    ("schema-conditions", "conditions use `options.dependencies`, not oneOf/allOf/dependencies", schema_conditions),
    ("schema-enums", "`enum_titles` match `enum`; no `enumNames`", schema_enums),
    ("schema-selects", "async selects have `format: select`, `enum` and an array `autoload`", schema_selects),
    ("schema-row-keys", "root and row schema share no key", schema_row_keys),
    ("schema-tooltips", "no bare `<placeholder>` in tooltips", schema_tooltips),
    ("schema-actions", "every async action name appears in the source", schema_actions),
    ("config-descriptions", "descriptions are filled, not the old scaffold text", config_descriptions),
    ("config-urls", "documentationUrl and licenseUrl are filled", config_urls),
    ("config-files", "component_config/ holds only synced files", config_files),
    ("docker-no-secrets", "Dockerfile copies no .env or secrets.json", docker_no_secrets),
    ("python-consistent", "Python minor of Dockerfile fits requires-python", python_consistent),
    ("fixtures-tracked", ".gitignore does not hide cassettes", fixtures_tracked),
    ("no-legacy-typing", "no typing.List/Dict/Optional imports in src/", no_legacy_typing),
    ("no-print", "no print() in src/ (use logging)", no_print),
    ("ruff-up", "ruff selects UP (modern syntax)", ruff_up),
]
