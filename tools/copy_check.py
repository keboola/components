"""Check the component copy layout of ADR-0007 (docs/component-copy.md), and draft a Features table.

Used by `tools/component copy`. A folder is checked only once it has adopted the layout, that is once its
`component_config/component_long_description.md` holds a Features table; until then it is reported as `not adopted`
and never fails. That lets the layout roll out one component per PR.

Checks on an adopted folder (output is `<folder>: <problem>`):
  - the long description has the Features table with the eight rows in the fixed order, a Supported value from the
    allowed set and a note wherever the value needs one;
  - the README has a `## Features` section with the same table, cell for cell;
  - the README has a `## Prerequisites` section with the five fixed items in the fixed order.

`--draft` prints a Features table for a folder with the rows a script can settle filled in and `?` in the others;
the check refuses `?`, so a draft cannot be merged before a person fills it from the README and the code.
"""

import json
import re
import sys
from pathlib import Path

ROWS = (
    "Incremental fetch",
    "Incremental load",
    "Deleted records",
    "Custom data",
    "Authentication",
    "Network",
    "Typed tables",
    "Development branches",
)
# Rows whose answer is free text in Notes; their Supported cell is "—".
TEXT_ROWS = {"Authentication", "Network"}
VALUES = {"Yes", "No", "Partly", "—"}
PREREQUISITES = ("Account and plan", "Access", "Permissions", "Network", "Set up first")
HEADER = "| Feature | Supported | Notes |"
LONG = "component_config/component_long_description.md"


def parse_table(text: str) -> list[tuple[str, str, str]] | None:
    """The Features table in `text` as (feature, supported, notes) rows, or None when there is none."""
    lines = text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if line.strip() == HEADER:
            rows = []
            for row in lines[i + 2:]:
                row = row.strip()
                if not row.startswith("|"):
                    break
                cells = [c.strip() for c in row.strip("|").split("|")]
                cells += [""] * (3 - len(cells))
                rows.append((cells[0], cells[1], cells[2]))
            return rows
    return None


def section(text: str, heading: str) -> str | None:
    """Body of the `## <heading>` section, up to the next `## ` heading."""
    text = text.replace("\r\n", "\n")
    m = re.search(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(1) if m else None


def check_table(rows: list[tuple[str, str, str]], where: str) -> list[str]:
    problems = []
    names = [r[0] for r in rows]
    if tuple(names) != ROWS:
        problems.append(f"{where}: rows must be exactly, in order: {', '.join(ROWS)} (found: {', '.join(names)})")
        return problems
    for name, value, note in rows:
        if value not in VALUES:
            problems.append(f"{where}: {name}: Supported must be one of {', '.join(sorted(VALUES))}, not '{value}'")
        if name in TEXT_ROWS and value != "—":
            problems.append(f"{where}: {name}: Supported is '—'; the answer goes into Notes")
        if (name in TEXT_ROWS or value == "Partly") and not note:
            problems.append(f"{where}: {name}: needs a note")
        if "?" in value or note.strip() == "?":
            problems.append(f"{where}: {name}: still a draft ('?')")
    return problems


def check_prerequisites(readme: str) -> list[str]:
    body = section(readme, "Prerequisites")
    if body is None:
        return ["README: no '## Prerequisites' section"]
    labels = re.findall(r"^\s*[-*]\s+(?:\*\*)?([A-Za-z ]+?):(?:\*\*)?", body, re.MULTILINE)
    if tuple(labels) != PREREQUISITES:
        return [f"README: Prerequisites items must be, in order: {', '.join(PREREQUISITES)} (found: {', '.join(labels)})"]
    return []


def check_folder(folder: Path) -> tuple[str, list[str]]:
    """('not adopted' | 'ok' | 'failed', problems) for one component folder."""
    long_path = folder / LONG
    long_text = long_path.read_text(encoding="utf-8") if long_path.exists() else ""
    rows = parse_table(long_text)
    if rows is None:
        return "not adopted", []
    problems = check_table(rows, "long description")
    readme_path = folder / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    features = section(readme, "Features")
    readme_rows = parse_table(features) if features is not None else None
    if readme_rows is None:
        problems.append("README: no '## Features' section with the Features table")
    elif readme_rows != rows:
        problems.append("README: the Features table differs from the one in the long description")
    problems += check_prerequisites(readme)
    return ("failed" if problems else "ok"), problems


def _schema_text(folder: Path) -> str:
    parts = []
    for name in ("configSchema.json", "configRowSchema.json"):
        p = folder / "component_config" / name
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def draft(folder: Path) -> str:
    """A Features table with what the repo settles; '?' where a person must read the README and the code."""
    cc = folder / "component_config"
    ui = (cc / "uiOptions.md").read_text(encoding="utf-8") if (cc / "uiOptions.md").exists() else ""
    keys = set(re.findall(r'"([#\w]+)"\s*:', _schema_text(folder)))
    readme = folder / "README.md"
    if readme.exists():  # parameter lists in READMEs name the keys in backticks
        keys |= set(re.findall(r"`(#?\w+)`", readme.read_text(encoding="utf-8")))
    auth = "OAuth." if "genericDockerUI-authorization" in ui else "?"
    if auth == "?" and any(k.startswith("#") for k in keys):
        secret = min(k for k in keys if k.startswith("#"))
        auth = f"? (secret field `{secret}`)"
    network = "SSH tunnel available." if any("ssh" in k.lower() for k in keys) else "?"
    incremental_load = "?"
    if {"incremental", "incremental_output", "load_type", "load_mode"} & keys:
        incremental_load = "? (option in the schema)"
    cells = {
        "Incremental fetch": ("?", ""),
        "Incremental load": ("?", incremental_load if incremental_load != "?" else ""),
        "Deleted records": ("?", ""),
        "Custom data": ("?", ""),
        "Authentication": ("—", auth),
        "Network": ("—", network),
        "Typed tables": ("?", "Developer Portal `dataTypeSupport`"),
        "Development branches": ("?", ""),
    }
    out = [HEADER, "|---|---|---|"]
    out += [f"| {r} | {cells[r][0]} | {cells[r][1]} |" for r in ROWS]
    return "\n".join(out)


def run(root: Path, folders: list[str], summary: bool = False) -> int:
    counts = {"ok": 0, "failed": 0, "not adopted": 0}
    for name in folders:
        state, problems = check_folder(root / "components" / name)
        counts[state] += 1
        if summary:
            continue
        if state == "not adopted":
            print(f"{name}: not adopted")
        for p in problems:
            print(f"{name}: {p}")
        if state == "ok":
            print(f"{name}: ok")
    if summary:
        print(json.dumps(counts))
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(run(Path(__file__).resolve().parents[1], sys.argv[1:]))
