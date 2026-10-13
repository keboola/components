"""`tools/component api-versions`: is the vendor API version a component calls still supported?

Reads components, never writes them. Per watch group of `tools/api-versions/<app-id>.json` it
  1. derives our version from the component's source (the `find` regex, with path:line),
  2. fetches the vendor's public lifecycle pages and cuts them down to the rows of that version,
  3. gives a verdict: ok | alert | indeterminate (rules: docs/api-versions.md),
  4. records what it saw under `.dev/api-versions/` (local state, gitignored).
Network: HTTPS GET of the watch addresses only.
"""

import datetime
import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "api-versions"
HORIZON_DAYS = 180
MAX_SOURCE_BYTES = 1_000_000
MAX_BODY_BYTES = 8_000_000
UA = "curl/8.7.1"  # some vendors reject unknown or browser agents
RECORD_FIELDS = ("version", "source_hash", "repo_sha", "seen", "since")
EOL_HEADER = re.compile(r"\b(?:sunset|end(?:s|ing)?|eol|retir\w*|expir\w*|deprecat\w*|until|support\w*)\b", re.I)
SKIP_DIRS = {"vendor", "node_modules", "tests", "test", "docs", ".github", ".git"}
SKIP_SUFFIXES = {".lock", ".md", ".txt", ".neon"}
FLOOR_HEADER = "minimum"
TERMINAL_WORDS = {"unsupported", "end of life", "end-of-life", "eol", "retired", "sunset", "deprecated"}
LIVE_WORDS = {"security", "bugfix", "supported", "stable", "active", "current", "prerelease", "feature"}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATE_RES = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"\b(\d{1,2})([./])(\d{1,2})\2(\d{4})\b"), lambda m: _numeric_date(
        [None, m[1], m[3], m[2], m[4]])),
    (re.compile(_MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", re.I),
     lambda m: (int(m[3]), MONTHS[m[1].lower()], int(m[2]))),
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MON + r",?\s+(\d{4})", re.I),
     lambda m: (int(m[3]), MONTHS[m[2].lower()], int(m[1]))),
    (re.compile(_MON + r",?\s+(\d{4})", re.I), lambda m: (int(m[2]), MONTHS[m[1].lower()], 1)),
    (re.compile(r"\bQ([1-4])\s+(\d{4})\b", re.I), lambda m: (int(m[2]), 3 * int(m[1]) - 2, 1)),
    (re.compile(r"(?<![\d-])(\d{4})-(\d{2})(?![\d-])"), lambda m: (int(m[1]), int(m[2]), 1)),
]
RELATIVE_RE = re.compile(r"\b(?:(in)\s+)?((?:\d+\s+(?:year|month|week|day)s?(?:\s*,\s*|\s+and\s+|\s+)?)+)(ago\b)?", re.I)


def _shift(day, months):
    """`day` moved by whole months, a day that does not exist in the target month clamped to its last day."""
    y, mo = divmod(day.year * 12 + day.month - 1 + months, 12)
    mo += 1
    last = (datetime.date(y + (mo == 12), mo % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(y, mo, min(day.day, last))


def relative_date(cell, today):
    """`3 years, 10 months ago`, `10 days ago`, `in 2 months` against the run date, or None.
    The stated amount is used as is, never rounded away from today: the true date is at least that far out,
    so an imprecise cell can only move a group toward `alert`."""
    m = RELATIVE_RE.search(cell)
    if not m or bool(m[1]) == bool(m[3]):  # exactly one of "in" and "ago"
        return None
    months = days = 0
    for n, unit in re.findall(r"(\d+)\s+(year|month|week|day)", m[2], re.I):
        n, unit = int(n), unit.lower()
        months += n * 12 if unit == "year" else n if unit == "month" else 0
        days += n * 7 if unit == "week" else n if unit == "day" else 0
    sign = 1 if m[1] else -1
    try:
        return _shift(today, sign * months) + datetime.timedelta(days=sign * days)
    except (ValueError, OverflowError):
        return None


def _numeric_date(m):
    """31.12.2026 is day.month.year; 12/31/2026 or 31/12/2026 only when one side cannot be a month."""
    a, b, y = int(m[1]), int(m[2]), int(m[4])
    if m[3] == ".":
        return (y, b, a)
    if b > 12 >= a:
        return (y, a, b)
    if a > 12 >= b:
        return (y, b, a)
    raise ValueError("ambiguous slash date")


# ---------------------------------------------------------------- data


def app_ids(component_yml):
    """App IDs a folder serves (the `- id:` lines of component.yml)."""
    if not component_yml.exists():
        return []
    return re.findall(r"^\s*-\s*id:\s*(\S+)", component_yml.read_text(), re.M)


def load_watch(app_id):
    """The data file of an app ID, or None. Validates the shape; a bad file is an error, not a guess."""
    path = DATA_DIR / f"{app_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    if data.get("component_id") != app_id or set(data) - {"component_id", "watch"}:
        raise ValueError(f"{path.name}: only `component_id` (= the file name) and `watch` are allowed")
    groups = {}
    for name, spec in data.get("watch", {}).items():
        spec = {"urls": spec} if isinstance(spec, list) else spec
        if set(spec) - {"find", "urls"} or not spec.get("urls"):
            raise ValueError(f"{path.name}: group {name!r} needs `urls` (and optionally `find`)")
        if spec.get("find"):
            re.compile(spec["find"])
        urls = [{"url": u} if isinstance(u, str) else u for u in spec["urls"]]
        for u in urls:
            if "floor" in u and not (isinstance(u["floor"], str) and u["floor"].strip()):
                raise ValueError(f"{path.name}: group {name!r}: `floor` is the name of the client row, a non-empty string")
        groups[name] = {"find": spec.get("find"), "urls": urls}
    return {"component_id": app_id, "watch": groups}


# ---------------------------------------------------------------- our version, from the component's source


def source_files(root, folder):
    """Tracked text files of the component that can hold code: no vendor, tests, docs, lock files."""
    res = subprocess.run(["git", "ls-files", "--", f"components/{folder}"], cwd=root, capture_output=True, text=True)
    for rel in res.stdout.splitlines():
        p = Path(rel)
        requirements = p.suffix == ".txt" and p.name.startswith("requirements")
        if SKIP_DIRS & set(p.parts) or (p.suffix in SKIP_SUFFIXES and not requirements):
            continue
        full = root / p
        if full.is_file() and full.stat().st_size <= MAX_SOURCE_BYTES:
            yield rel, full


def version_key(v):
    return (0, tuple(int(x) for x in v.split("."))) if re.fullmatch(r"\d+(\.\d+)*", v) else (1, v)


def derive(root, folder, find):
    """Every match of `find` (group 1 = version) as (version, path:line). The lowest version is ours:
    a retirement hits the oldest version that can still reach the vendor first."""
    if not find:
        return None, [], "no `find` rule for this group: the version is not in this repo's source"
    rx = re.compile(find)
    hits = []
    for rel, full in source_files(root, folder):
        try:
            lines = full.read_text().splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(lines, 1):
            for m in rx.finditer(line):
                hits.append((m.group(1), f"{rel}:{n}"))
    if not hits:
        return None, [], f"`find` matched nothing in components/{folder}"
    return min((h[0] for h in hits), key=version_key), hits, None


def is_our_cell(cell, version):
    """A table cell that names our version, for example `v25` or `v25.1` for 25; not a prose cell that mentions it."""
    return re.fullmatch(r"v?%s(\.\d+)*" % re.escape(version.lstrip("vV")), cell.strip(), re.I) is not None


# ---------------------------------------------------------------- vendor pages


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"status": r.status, "type": r.headers.get("Content-Type", ""), "body": r.read(MAX_BODY_BYTES)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "type": "", "body": b"", "error": f"HTTP {e.code}"}
    except Exception as e:  # DNS, TLS, timeout: all the same to the verdict
        return {"status": None, "type": "", "body": b"", "error": type(e).__name__}


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def _by_span(cells, headers, spans):
    """A header with colspan 2 covers two cells (php.net: a date and a relative note). Join them into one cell,
    so cell i belongs to header i. Only when the row has more cells than there are headers."""
    if len(cells) <= len(headers) or max(spans, default=1) == 1:
        return cells
    out, pos = [], 0
    for k, n in enumerate(spans):
        take = len(cells) - pos if k == len(spans) - 1 else n
        out.append(" ".join(cells[pos:pos + take]))
        pos += take
    return out + cells[pos:]


def html_tables(text):
    out = []
    for t in re.findall(r"<table.*?</table>", text, re.S):
        ths = re.findall(r"<th([^>]*)>(.*?)</th>", t, re.S)
        headers = [_text(h) for _, h in ths]
        spans = [int(m[1]) if (m := re.search(r"colspan=[\"']?(\d+)", a)) else 1 for a, _ in ths]
        rows = [_by_span([_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)], headers, spans)
                for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)]
        out.append({"headers": headers, "rows": [r for r in rows if r and any(r) and r != headers]})
    return out


def md_tables(text):
    blocks, cur = [], []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            cur.append([re.sub(r"\[|\]\(.*?\)", "", c).strip() for c in line.strip().strip("|").split("|")])
        elif cur:
            blocks.append([r for r in cur if not all(set(c) <= set("-: ") for c in r)])
            cur = []
    return [{"headers": b[0], "rows": b[1:]} for b in blocks if b]


def feed_items(text):
    """(title, whole text) of every RSS item or Atom entry."""
    items = re.findall(r"<(?:item|entry)[\s>].*?</(?:item|entry)>", text, re.S)
    return [(_text((re.search(r"<title[^>]*>(.*?)</title>", i, re.S) or [0, ""])[1]), _text(i)) for i in items]


def header_rank(headers, want):
    """Rank a table by how many --want terms its headers carry (None when none); more terms first."""
    hits = [w for w in want if any(w in h.lower() for h in headers)]
    return (-len(hits), sum(len(h) for h in headers)) if hits else None


def parse_dates(cell, today=None):
    found = []
    for rx, build in DATE_RES:
        for m in rx.finditer(cell):
            try:
                found.append(datetime.date(*build(m)))
            except ValueError:
                pass
        if found:
            return found  # the most specific form that matched; "August 19, 2026" must not also yield "August 2026"
    rel = relative_date(cell, today) if today else None
    return [rel] if rel else found


def status_word(cell):
    """`terminal` or `live` for a cell that is exactly one of the known status words, else None."""
    word = re.sub(r"[^a-z -]", "", cell.lower()).strip()
    return "terminal" if word in TERMINAL_WORDS else "live" if word in LIVE_WORDS else None


def lifecycle(page, want, version, today=None):
    """Cut a fetched page down to our version's rows. Returns a dict with state
    rows (ours found) | missing (a lifecycle table exists, our version is not in it) | unparsed."""
    text = page["body"].decode("utf-8", "replace")
    if text.lstrip()[:1] in ("{", "["):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            tables = [{"headers": ["key", "value"], "rows": [[k, str(v)] for k, v in data.items()
                                                              if any(w in k.lower() for w in want)], "kind": "json"}]
            tables = [t for t in tables if t["rows"]]
            return _pick(tables, want, version, today)
    tables = [dict(t, kind="html table") for t in html_tables(text)] + [dict(t, kind="markdown table")
                                                                         for t in md_tables(text)]
    ranked = [(header_rank([h.lower() for h in t["headers"]], want), i, t) for i, t in enumerate(tables)]
    ranked = sorted([r for r in ranked if r[0]], key=lambda r: (r[0], r[1]))
    return _pick([r[2] for r in ranked], want, version, today)


def _pick(tables, want, version, today=None):
    if not tables:
        return {"state": "unparsed", "why": "no table or JSON key matches --want " + ",".join(want)}
    for t in tables:  # best-ranked table that holds our version
        rows = [r for r in t["rows"] if any(is_our_cell(c, version) for c in r)]
        if rows:
            headers = [h.lower() for h in t["headers"]]
            cols = [i for i, h in enumerate(headers) if EOL_HEADER.search(h) or any(w in h for w in want)]
            if any(re.search(r"\bsecurity\b", headers[i]) for i in cols):  # the end of life is the security end
                cols = [i for i in cols if not re.search(r"\b(active|bug\s*fix)", headers[i])]
            dates, terminal, live = set(), [], []
            for r in rows:
                for i in cols:
                    cell = r[i].strip() if i < len(r) else ""
                    if not cell or is_our_cell(cell, version):
                        continue
                    found = parse_dates(cell, today)
                    if found:
                        dates.update(found)
                    elif status_word(cell) == "terminal":
                        terminal.append(cell)
                    elif status_word(cell) == "live":
                        live.append(cell)
                    else:  # a non-empty end-of-life cell we cannot read must never become "none published"
                        return {"state": "unparsed", "why": f"end-of-life cell not understood: {cell!r} (row {r[0]!r})"}
            if live and not dates and not terminal:  # a live status carries no date; without one nothing is known
                return {"state": "unparsed", "why": f"status {live[0]!r} has no dated end of life in its row (row {rows[0][0]!r})"}
            return {"state": "rows", "kind": t["kind"], "headers": t["headers"], "rows": rows, "dates": sorted(dates),
                    "terminal": terminal}
    return {"state": "missing", "kind": tables[0]["kind"], "why": f"{len(tables)} table(s) match, none lists {version}"}


def floor_check(page, client, version, today):
    """Floor-style page: one row per client with a minimum supported version, not a row per version.
    Returns state `floor` (row found and its minimum read; `below` says whether ours is under it, `since` the date
    from which the minimum applies when the cell says `(as of <date>)`) or `unparsed` (anything else)."""
    text = page["body"].decode("utf-8", "replace")
    tables = html_tables(text) + md_tables(text)
    for t in tables:
        headers = [h.lower() for h in t["headers"]]
        cols = [i for i, h in enumerate(headers) if FLOOR_HEADER in h]
        rows = [r for r in t["rows"] if any(c.strip().lower() == client.lower() for c in r)]
        if not cols or not rows:
            continue
        if len(rows) > 1 or len(cols) > 1:
            return {"state": "unparsed", "why": f"floor table is ambiguous for {client!r} ({len(rows)} rows, {len(cols)} columns)"}
        row = rows[0]
        cell = row[cols[0]].strip() if cols[0] < len(row) else ""
        m = re.match(r"v?(\d+(?:\.\d+)*)\b", cell)
        if not m:
            return {"state": "unparsed", "why": f"minimum version cell not understood: {cell!r} (row {client!r})"}
        rest = cell[m.end():]
        since = parse_dates(rest, today) if re.search(r"\bas of\b", rest, re.I) else []
        if rest.strip() and not since and not re.fullmatch(r"\s*(\(?\s*or later\s*\)?)?\s*(\[\d+\]\s*)*", rest, re.I):
            return {"state": "unparsed", "why": f"minimum version cell not understood: {cell!r} (row {client!r})"}
        ours, minimum = (tuple(int(x) for x in v.split(".")) for v in (version, m[1]))
        pad = max(len(ours), len(minimum))
        below = ours + (0,) * (pad - len(ours)) < minimum + (0,) * (pad - len(minimum))
        return {"state": "floor", "headers": t["headers"], "rows": [row], "cell": cell, "minimum": m[1],
                "below": below, "since": since[0] if since else None}
    return {"state": "unparsed", "why": f"no table with a minimum-version column and a row {client!r}"}


def rows_hash(rows):
    s = json.dumps([[re.sub(r"\s+", " ", c).strip() for c in r] for r in rows], separators=(",", ":"))
    return hashlib.sha256(s.encode()).hexdigest()[:16]


# ---------------------------------------------------------------- one group


def check_group(root, folder, name, spec, today, cache):
    version, hits, why = derive(root, folder, spec["find"])
    res = {"group": name, "version": version, "source": [h[1] for h in hits], "pages": [], "notes": [], "hash": None}
    if version is None:
        res.update(verdict="indeterminate", reason=why)
        return res
    alert, unsure, parsed, dates, hashes = [], [], False, [], []
    for entry in spec["urls"]:
        url = entry["url"]
        if url not in cache:
            cache[url] = fetch(url)
        page = cache[url]
        item = {"url": url, "status": page["status"]}
        res["pages"].append(item)
        if page["status"] != 200 or not page["body"]:
            item["problem"] = page.get("error") or "empty or non-200 answer"
            unsure.append(f"{url}: {item['problem']}")
            continue
        want = [w.strip().lower() for w in entry.get("want", "").split(",") if w.strip()]
        if entry.get("floor"):
            if not re.fullmatch(r"\d+(\.\d+)*", version):
                unsure.append(f"{url}: our version {version!r} is not numeric, cannot compare with a minimum")
                continue
            lc = floor_check(page, entry["floor"], version, today)
            item["lifecycle"] = lc
            if lc["state"] != "floor":
                unsure.append(f"{url}: {lc['why']}")
                continue
            parsed = True
            hashes.append(rows_hash(lc["rows"]))
            if lc["below"] and lc["since"] and lc["since"] > today:  # the minimum is announced, not yet in force
                dates.append(lc["since"])
            elif lc["below"]:
                alert.append(f"{version} is below the minimum supported {lc['cell']!r} at {url}")
        elif want:
            lc = lifecycle(page, want, version, today)
            item["lifecycle"] = lc
            if lc["state"] == "rows":
                parsed = True
                dates += lc["dates"]
                if lc["terminal"]:
                    alert.append(f"{version} is marked {lc['terminal'][0]!r} at {url}")
                hashes.append(rows_hash(lc["rows"]))
            elif lc["state"] == "missing":
                alert.append(f"{version} is missing from the vendor list at {url}")
            else:
                unsure.append(f"{url}: {lc['why']}")
        else:  # a feed or release notes: reachable is all we require; show what mentions our version
            text = page["body"].decode("utf-8", "replace")
            token = re.compile(r"(?<![\w.])v?%s(?![\w])" % re.escape(version.lstrip("vV")), re.I)
            item["mentions"] = [t[:140] for t, body in feed_items(text) if token.search(body)][:3]
    soonest = min(dates) if dates else None
    if soonest and (soonest - today).days <= HORIZON_DAYS:
        alert.append(f"end of life {soonest} is {(soonest - today).days} days away (limit {HORIZON_DAYS})")
    res["eol"] = str(soonest) if soonest else None
    res["eol_days"] = (soonest - today).days if soonest else None
    if parsed:
        res["hash"] = hashlib.sha256("|".join(sorted(hashes)).encode()).hexdigest()[:16] if len(hashes) > 1 else hashes[0]
    if alert:
        res.update(verdict="alert", reason="; ".join(alert + unsure))
    elif unsure or not parsed:
        res.update(verdict="indeterminate", reason="; ".join(unsure) or "no lifecycle source (`want`) parsed")
    else:
        res.update(verdict="ok", reason=f"end of life {soonest}" if soonest else "no end of life published")
    return res


# ---------------------------------------------------------------- record (local state under .dev/)


def record(state_dir, data, group, version, source_hash, repo_sha, today, dry_run=False):
    """Write one observation. Refuses a group that is not watched and a run that observed nothing, so a failed
    run never overwrites a good record. `since` is kept while version and hash hold, reset when either moves."""
    if group not in data["watch"]:
        raise ValueError(f"group {group!r} is not in watch of {data['component_id']}")
    if version is None and not source_hash:
        raise ValueError("nothing observed: a failed run leaves the previous record untouched")
    path = Path(state_dir) / f"{data['component_id']}.json"
    doc = json.loads(path.read_text()) if path.exists() else {"component_id": data["component_id"], "observed": {}}
    prev = doc["observed"].get(group)
    moved = bool(prev) and (prev["version"] != version or bool(prev["source_hash"] and source_hash
                                                                and prev["source_hash"] != source_hash))
    since = prev["since"] if prev and not moved else str(today)
    rec = dict(zip(RECORD_FIELDS, (version, source_hash, repo_sha, str(today), since)))
    if not dry_run:
        doc["observed"][group] = rec
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=2) + "\n")
    return rec


# ---------------------------------------------------------------- verb


def run(root, components, folders, as_json=False, today=None):
    today = today or datetime.date.today()
    sha = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    cache, report = {}, []
    for folder in folders:
        ids = app_ids(components / folder / "component.yml")
        found = [(i, load_watch(i)) for i in ids]
        found = [(i, d) for i, d in found if d]
        if not found:
            report.append({"folder": folder, "app_id": None, "groups": [], "note": "no watch data (tools/api-versions/)"})
        for app_id, data in found:
            groups = [check_group(root, folder, n, s, today, cache) for n, s in data["watch"].items()]
            for g in groups:
                if g["verdict"] != "indeterminate":
                    g["record"] = record(root / ".dev" / "api-versions", data, g["group"], g["version"], g["hash"], sha, today)
            report.append({"folder": folder, "app_id": app_id, "groups": groups})
    if as_json:
        print(json.dumps(report, indent=1, default=str))
    else:
        print_report(report)
    return 0


def print_report(report):
    for r in report:
        print(f"== {r['folder']}" + (f" ({r['app_id']})" if r["app_id"] else ""))
        if r.get("note"):
            print(f"  {r['note']}")
        for g in r["groups"]:
            print(f"{g['group']}: {g['verdict'].upper()} - {g['reason']}")
            if g["version"]:
                print(f"  our version: {g['version']}")
                for s in g["source"][:3]:
                    print(f"    {s}")
                if len(g["source"]) > 3:
                    print(f"    ... and {len(g['source']) - 3} more")
            for p in g["pages"]:
                print(f"  {p['url']} -> {p['status'] or 'no answer'}" + (f" ({p['problem']})" if p.get("problem") else ""))
                lc = p.get("lifecycle")
                if lc and lc["state"] in ("rows", "floor"):
                    print(f"    {lc.get('kind', 'floor table')}: " + " | ".join(lc["headers"][:4]))
                    for row in lc["rows"]:
                        print("    " + " | ".join(row[:4]))
                for m in p.get("mentions", []):
                    print(f"    mentioned: {m}")
            if g.get("eol_days") is not None:
                print(f"  soonest end of life: {g['eol']} ({g['eol_days']} days)")
