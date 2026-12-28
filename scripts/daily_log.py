#!/usr/bin/env python3
"""Add today's row to data/daily_log.csv.

    python scripts/daily_log.py

One row per day (Chicago date), copied from docs/live_layoffs.json. It shows what each source
said on that day, so new releases and later revisions can be traced.
A second run on the same day changes nothing.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from update_layoffs import estimate

ROOT = Path(__file__).resolve().parents[1]
LIVE, LOG = ROOT / "docs" / "live_layoffs.json", ROOT / "data" / "daily_log.csv"


def row(live: dict, now: datetime) -> dict:
    us, ai, states = live["us"], live["ai"], live["states"]
    return {
        "date": f"{now:%Y-%m-%d}",
        "us_layoffs_this_year_estimate": round(estimate(us, now)["count"], -4),
        "us_layoffs_latest_month": us["latest_month"],
        "us_layoffs_in_latest_month": us["months"][us["latest_month"]],
        "ai_cited_cuts_through": ai["through"],
        "ai_cited_cuts_that_year": ai["count"],
        "texas_newest_notice": states["Texas"]["last"],
        "texas_jobs_in_notices": states["Texas"]["total_jobs"],
        "oregon_newest_notice": states["Oregon"]["last"],
        "sources_failed": " ".join(sorted(live["errors"])),
    }


def add(log: Path, new: dict) -> bool:
    """Append the row unless its date is already there."""
    old = list(csv.DictReader(log.open(encoding="utf-8"))) if log.exists() else []
    if any(r["date"] == new["date"] for r in old):
        return False
    with log.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(new), lineterminator="\n")
        w.writeheader()
        w.writerows(old + [new])
    return True


if __name__ == "__main__":
    live = json.loads(LIVE.read_text(encoding="utf-8"))
    done = add(LOG, row(live, datetime.now(ZoneInfo("America/Chicago"))))
    print("Logged today." if done else "Today is already logged.")
