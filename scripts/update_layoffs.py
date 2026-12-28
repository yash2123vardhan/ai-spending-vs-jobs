#!/usr/bin/env python3
"""Refresh docs/live_layoffs.json and the live block in README.md.

    python scripts/update_layoffs.py

The sources are free and need no key or account:
- US layoffs, monthly: Bureau of Labor Statistics public API, version 1 (JOLTS)
- Named company notices: Texas Workforce Commission files and Oregon's WARN list

If a source fails, its last good data is kept and the error is recorded.
The files change only when the data does.
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
from calendar import monthrange
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "live_layoffs.json"
README = ROOT / "README.md"
BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/JTS000000000000000LDL"
TEXAS_URL = "https://www.twc.texas.gov/data-reports/warn-notice"
OREGON_URL = "https://ccwd.hecc.oregon.gov/Layoff/WARN"
AGENT = "ai-spending-vs-jobs layoff tracker (open-source research project)"
KEEP = 250  # newest notices to publish per state
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def parse_jolts(raw: bytes) -> dict:
    """Monthly US layoffs and discharges, seasonally adjusted, as people."""
    payload = json.loads(raw)
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError(f"BLS: {payload.get('message') or payload.get('status')}")
    months = {}
    for d in payload["Results"]["series"][0]["data"]:
        if re.fullmatch(r"M(0[1-9]|1[0-2])", d["period"]) and re.fullmatch(r"[\d.,]+", d["value"]):
            months[f"{d['year']}-{d['period'][1:]}"] = int(float(d["value"].replace(",", "")) * 1000)
    if not months:
        raise ValueError("BLS: no monthly values")
    if not all(500_000 < v < 30_000_000 for v in months.values()):
        raise ValueError("BLS: values outside the plausible range")
    return {"months": dict(sorted(months.items())), "latest_month": max(months)}


def _day(value) -> str | None:
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value or ""))
    return f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}" if m else None


class Page(HTMLParser):
    """Collect table rows and links from a plain HTML page."""

    def __init__(self, html: str):
        super().__init__()
        self.rows, self.links, self._cell = [], [], None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            self._cell = ""
        elif tag == "a" and dict(attrs).get("href"):
            self.links.append(dict(attrs)["href"])

    def handle_data(self, data):
        if self._cell is not None:
            self._cell += data

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self.rows[-1].append(re.sub(r"\s+", " ", self._cell).strip())
            self._cell = None


def read_notices(rows: list[list], want: dict[str, tuple]) -> list[dict]:
    """Find the header row by name, then read the rows under it, newest first."""
    clean = lambda c: re.sub(r"[^a-z]+", " ", str(c or "").lower()).strip()
    find = lambda heads, names: next((i for n in names for i, h in enumerate(heads) if n in h), None)
    must = ("company", "jobs", "noticed")
    for top, row in enumerate(rows):
        col = {k: find([clean(c) for c in row], names) for k, names in want.items()}
        if all(col[k] is not None for k in must):
            break
    else:
        raise ValueError(f"header row not found; first rows: {rows[:3]}")
    out = []
    for row in rows[top + 1:]:
        cell = lambda k: row[col[k]] if col.get(k) is not None and col[k] < len(row) else None
        text = lambda k: re.sub(r"\s+", " ", str(cell(k) or "")).strip()
        jobs, noticed = text("jobs").replace(",", ""), _day(cell("noticed"))
        if text("company") and noticed and re.fullmatch(r"\d+(\.0)?", jobs):
            out.append({"company": text("company"), "jobs": int(float(jobs)), "place": text("place"),
                        "noticed": noticed, "effective": _day(cell("effective"))})
    if len(out) < 5:
        raise ValueError(f"only {len(out)} readable rows")
    return sorted(out, key=lambda n: (n["noticed"], n["jobs"]), reverse=True)


def texas(year: int) -> dict:
    """This year's Texas file, or last year's until the new one has data."""
    links = Page(download(TEXAS_URL).decode("utf-8", "replace")).links
    error = None
    for y in (year, year - 1):
        for link in (l for l in links if str(y) in l and re.search(r"\.xlsx?($|\?)", l)):
            try:
                return {"complete": True, "year": y, "notices": parse_texas(download(urljoin(TEXAS_URL, link)))}
            except ValueError as exc:
                error = error or exc
    raise ValueError(error or f"no {year} file found; links seen: {[l for l in links if 'warn' in l.lower()][:4]}")


def parse_texas(raw: bytes) -> list[dict]:
    book = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    rows = [list(r) for r in book.worksheets[0].iter_rows(values_only=True)]
    return read_notices(rows, {"company": ("job site", "company", "employer"), "jobs": ("total layoff", "number"),
                               "place": ("city",), "noticed": ("notice date",), "effective": ("layoff date", "lay off date")})


def oregon(year: int) -> dict:
    """The newest page of Oregon's public list."""
    return {"complete": False, "year": year, "notices": parse_oregon(download(OREGON_URL))}


def parse_oregon(raw: bytes) -> list[dict]:
    return read_notices(Page(raw.decode("utf-8", "replace")).rows,
                        {"company": ("employer", "company"), "jobs": ("count",), "place": ("city",),
                         "noticed": ("notification date", "notice date", "received date")})


def state_record(found: dict) -> dict:
    n = found.pop("notices")
    return {**found, "total_jobs": sum(x["jobs"] for x in n), "total_notices": len(n),
            "last": n[0]["noticed"], "notices": n[:KEEP]}


def ai_cited() -> dict:
    """Latest year-to-date count of cuts citing AI, from the curated file."""
    df = pd.read_csv(ROOT / "data" / "ai_layoffs_capex.csv", dtype={"period": str})
    df = df[(df.metric == "ai_cited_job_cuts") & df.value.notna()]
    ytd = df[df.period.str.fullmatch(r"\d{4}-01\.\.\d{2}|\d{4}")].copy()
    ytd["end"] = ytd.period.map(lambda p: p[:4] + "-" + (p[-2:] if ".." in p else "12"))
    r = ytd.sort_values("end").iloc[-1]
    return {"count": int(r.value), "year": r.end[:4], "through": r.end, "source_url": r.source_url}


def estimate(jolts: dict, now: datetime) -> dict:
    """US layoffs so far this year: reported months plus the latest monthly pace."""
    months, latest = jolts["months"], jolts["latest_month"]
    y, m = map(int, latest.split("-"))
    reported = sum(v for k, v in months.items() if k.startswith(str(now.year)))
    after = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc)
    since = max(after, datetime(now.year, 1, 1, tzinfo=timezone.utc))
    per_second = months[latest] / (monthrange(y, m)[1] * 86400)
    return {"year": now.year, "reported": reported, "since": since.isoformat(), "per_second": per_second,
            "count": int(reported + per_second * max(0.0, (now - since).total_seconds()))}


def nice(month: str) -> str:
    return f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}"


def readme_block(data: dict, now: datetime) -> str:
    lines = ["| Live count | People | Data through |", "|---|---:|---|"]
    if data.get("us"):
        e = estimate(data["us"], now)
        lines.append(f"| US layoffs in {e['year']}, all causes *(estimate)* | about {round(e['count'], -4):,} | "
                     f"{nice(data['us']['latest_month'])} official, then projected |")
        lines.append(f"| US layoffs in the latest official month | {data['us']['months'][data['us']['latest_month']]:,} | "
                     f"{nice(data['us']['latest_month'])} |")
    a = data["ai"]
    lines.append(f"| US job cuts where the employer cited AI, {a['year']} | {a['count']:,} | {nice(a['through'])} |")
    states = data.get("states") or {}
    for name, st in states.items():
        if st["complete"]:
            lines.append(f"| Jobs in {name} layoff notices filed in {st['year']} | {st['total_jobs']:,} | {st['last']} |")
    newest = sorted(({**n, "state": k} for k, st in states.items() for n in st["notices"]),
                    key=lambda n: n["noticed"], reverse=True)[:10]
    if newest:
        lines += ["", f"**Newest company notices ({' and '.join(states)})**", "",
                  "| Company | Jobs | State | Filed |", "|---|---:|---|---|"]
        for n in newest:
            name = n["company"].replace("|", "/").replace("<", "").replace("[", "(").replace("]", ")")
            lines.append(f"| {name} | {n['jobs']:,} | {n['state']} | {n['noticed']} |")
    return "\n".join(lines)


def main() -> int:
    now = datetime.now(timezone.utc)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    new = {"us": old.get("us"), "states": dict(old.get("states") or {}), "ai": ai_cited(), "errors": {}}
    jobs = {"US": lambda: parse_jolts(download(BLS_URL)), "Texas": lambda: state_record(texas(now.year)),
            "Oregon": lambda: state_record(oregon(now.year))}
    for key, job in jobs.items():
        try:
            if key == "US":
                new["us"] = job()
            else:
                new["states"][key] = job()
        except Exception as exc:  # keep the last good data and say what broke
            new["errors"][key] = f"{type(exc).__name__}: {exc}"[:300]
    for key, message in new["errors"].items():
        print(f"WARNING {key}: {message}")
    if {k: v for k, v in old.items() if k != "updated"} == new:
        print("No new data.")
        return 0
    new["updated"] = now.strftime("%Y-%m-%dT%H:%MZ")
    OUT.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    text = README.read_text(encoding="utf-8")
    block = f"<!-- LIVE:START -->\n{readme_block(new, now)}\n\nUpdated {now:%Y-%m-%d}.\n<!-- LIVE:END -->"
    text, n = re.subn(r"<!-- LIVE:START -->.*?<!-- LIVE:END -->", lambda _: block, text, flags=re.S)
    if n != 1:
        raise RuntimeError("README.md needs exactly one LIVE block")
    README.write_text(text, encoding="utf-8")
    print("Updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
