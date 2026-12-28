#!/usr/bin/env python3
"""Refresh docs/live_layoffs.json and the live block in README.md.

    python scripts/update_layoffs.py

Both sources are free and need no key or account:
- US layoffs, monthly: Bureau of Labor Statistics public API, version 1 (JOLTS)
- Named company notices, twice a week: California EDD WARN report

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
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "live_layoffs.json"
README = ROOT / "README.md"
BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/JTS000000000000000LDL"
WARN_URL = "https://edd.ca.gov/siteassets/files/jobs_and_training/warn/warn_report1.xlsx"
AGENT = "ai-spending-vs-jobs layoff tracker (open-source research project)"
KEEP = 250  # newest notices to publish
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


def parse_warn(raw: bytes) -> dict:
    """Notices from the 'Detailed WARN Report' sheet, newest first."""
    book = openpyxl.load_workbook(io.BytesIO(raw), read_only=False, data_only=True)
    sheet = next(book[n] for n in book.sheetnames if "detailed" in n.lower())
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    clean = lambda c: re.sub(r"[^a-z]+", " ", str(c or "").lower()).strip()
    want = {"county": "county", "noticed": "notice date", "processed": "processed", "effective": "effective",
            "company": "company", "type": "layoff closure", "jobs": "employees"}
    for top, row in enumerate(rows):
        heads = [clean(c) for c in row]
        col = {k: next((i for i, h in enumerate(heads) if v in h), None) for k, v in want.items()}
        if None not in col.values():
            break
    else:
        raise ValueError("WARN: header row not found; the file layout may have changed")
    notices = []
    for row in rows[top + 1:]:
        jobs, company = row[col["jobs"]], str(row[col["company"]] or "").strip()
        jobs = str(jobs).replace(",", "").strip() if jobs is not None else ""
        noticed = _day(row[col["noticed"]])
        if not company or not noticed or not re.fullmatch(r"\d+(\.0)?", jobs):
            continue
        notices.append({"company": re.sub(r"\s+", " ", company), "jobs": int(float(jobs)),
                        "county": re.sub(r"\s*County$", "", str(row[col["county"]] or "").strip()),
                        "type": re.sub(r"\s+", " ", str(row[col["type"]] or "").strip()),
                        "noticed": noticed, "processed": _day(row[col["processed"]]),
                        "effective": _day(row[col["effective"]])})
    if len(notices) < 5:
        raise ValueError(f"WARN: only {len(notices)} readable rows")
    total = sum(n["jobs"] for n in notices)
    stated = _stated_total(book)
    if stated and abs(total - stated) > 0.05 * stated:
        raise ValueError(f"WARN: rows add to {total}, but the state's summary says {stated}")
    notices.sort(key=lambda n: (n["processed"] or n["noticed"], n["jobs"]), reverse=True)
    dates = [n["processed"] or n["noticed"] for n in notices]
    return {"total_jobs": total, "total_notices": len(notices), "first": min(dates), "last": max(dates),
            "notices": notices[:KEEP]}


def _stated_total(book) -> int | None:
    for sheet in book:
        if "summary" in sheet.title.lower() and "relocation" not in sheet.title.lower():
            for row in sheet.iter_rows(values_only=True):
                cells = [c for c in row if c is not None]
                if len(cells) >= 2 and "employees affected" in str(cells[0]).lower():
                    return int(float(str(cells[1]).replace(",", "")))
    return None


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
    if data.get("california"):
        c = data["california"]
        lines.append(f"| California layoff notices since {c['first']} | {c['total_jobs']:,} | {c['last']} |")
        lines += ["", "**Newest California notices**", "", "| Company | Jobs | Filed | Takes effect |", "|---|---:|---|---|"]
        for n in c["notices"][:10]:
            name = n["company"].replace("|", "/").replace("<", "").replace("[", "(").replace("]", ")")
            lines.append(f"| {name} | {n['jobs']:,} | {n['noticed']} | {n['effective'] or 'not given'} |")
    return "\n".join(lines)


def main() -> int:
    now = datetime.now(timezone.utc)
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    new = {"us": old.get("us"), "california": old.get("california"), "ai": ai_cited(), "errors": {}}
    for key, url, parse in (("us", BLS_URL, parse_jolts), ("california", WARN_URL, parse_warn)):
        try:
            new[key] = parse(download(url))
        except Exception as exc:  # keep the last good data and say what broke
            new["errors"][key] = f"{type(exc).__name__}: {exc}"[:200]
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
