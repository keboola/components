"""The `After release` check against its blind baseline: 225 PR descriptions written by other models that never
saw the check (tools/tests/pr_descriptions/README.md). A change of the check must not change a verdict unnoticed.

Run: uvx pytest tools/tests/test_pr_description_baseline.py
Accept changed verdicts on purpose: PR_DESCRIPTION_BASELINE=write uvx pytest tools/tests/test_pr_description_baseline.py
"""

import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pr_description import check

DATA = Path(__file__).resolve().parent / "pr_descriptions"
VERDICTS = DATA / "verdicts.tsv"
# Descriptions the writers labelled `fail` that the check passes: each is a limit named in the README.
KNOWN_WRONG_PASS = {("set-3", "018"), ("set-5", "032")}


def current():
    rows = []
    for labels in sorted(DATA.glob("set-*/labels.tsv")):
        with open(labels, encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
                case = labels.parent / "cases" / f"{row['id']}.md"
                ok, _ = check(case.read_bytes().decode("utf-8", errors="replace"))
                rows.append((labels.parent.name, row["id"], row["expected"], "pass" if ok else "fail"))
    return rows


def recorded():
    with open(VERDICTS, encoding="utf-8", newline="") as handle:
        return [tuple(row) for row in csv.reader(handle, delimiter="\t")][1:]


def test_no_verdict_changed():
    rows = current()
    if os.environ.get("PR_DESCRIPTION_BASELINE") == "write":
        with open(VERDICTS, "w", encoding="utf-8", newline="") as handle:
            handle.write("set\tid\tlabel\tverdict\n" + "".join("\t".join(row) + "\n" for row in rows))
    assert len(rows) == 225
    changed = [f"{new[0]}/{new[1]}: {old[3]} -> {new[3]} (label {new[2]})"
               for old, new in zip(recorded(), rows, strict=True) if old != new]
    assert not changed, "verdicts changed against the blind baseline:\n" + "\n".join(changed)


def test_nothing_without_the_section_passes():
    wrong = {(name, case) for name, case, label, verdict in current() if label == "fail" and verdict == "pass"}
    assert wrong == KNOWN_WRONG_PASS
