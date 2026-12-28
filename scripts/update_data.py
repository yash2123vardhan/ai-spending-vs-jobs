#!/usr/bin/env python3
"""Fetch the latest quarterly capex from SEC EDGAR into data/live_capex.csv.

    SEC_USER_AGENT="Your Name you@example.com" python scripts/update_data.py

SEC asks automated callers to identify themselves, so SEC_USER_AGENT is required.
Curated figures are never overwritten: analysis.py uses a live row only for a
quarter the curated file lacks. Layoffs, surveys, guidance and AI revenue have no
free official feed, so those rows are updated by hand (this script lists them).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
API = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{tag}.json"
PPE = "PaymentsToAcquirePropertyPlantAndEquipment"
COMPANIES = {
    "Microsoft": (789019, PPE),
    "Alphabet": (1652044, PPE),
    "Amazon": (1018724, "PaymentsToAcquireProductiveAssets"),
    "Meta": (1326801, PPE),
    "Oracle": (1341439, PPE),
}
START = "2024Q1"


def fetch(cik: int, tag: str, agent: str) -> dict:
    req = urllib.request.Request(API.format(cik=cik, tag=tag), headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def quarterly(payload: dict) -> dict[str, float]:
    """Turn SEC facts into single quarters, in $bn.

    Cash-flow statements report year-to-date totals, so a quarter is this total
    minus the previous one with the same start date.
    """
    facts = pd.DataFrame(payload["units"]["USD"])
    facts["start"], facts["end"] = pd.to_datetime(facts["start"]), pd.to_datetime(facts["end"])
    facts = facts.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
    facts["days"] = (facts["end"] - facts["start"]).dt.days
    out: dict[str, float] = {}
    for f in facts.itertuples():
        if f.days > 380:
            continue
        value = f.val if 80 <= f.days <= 100 else None
        if value is None:
            gap = (f.end - facts["end"]).dt.days
            before = facts[(facts["start"] == f.start) & gap.between(80, 100)]
            if len(before) == 1:
                value = f.val - before["val"].iloc[0]
        if value is not None:
            out[f"{f.end.year}Q{f.end.quarter}"] = round(value / 1e9, 3)
    return out


def main() -> int:
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if not agent:
        print("Set SEC_USER_AGENT to a name and contact email first.", file=sys.stderr)
        return 1
    rows = []
    for name, (cik, tag) in COMPANIES.items():
        quarters = quarterly(fetch(cik, tag, agent))
        if not quarters:
            raise RuntimeError(f"No quarterly data for {name}; the SEC tag may have changed")
        for q, value in sorted(quarters.items()):
            if q >= START:
                rows.append([f"LIVE-{name[:3].upper()}-{q}", "capex", name, "capex_cash_ppe", q, value, "USD_bn",
                             "REPORTED", "primary", "SEC EDGAR XBRL API", "", API.format(cik=cik, tag=tag), "Fetched automatically"])
        time.sleep(0.5)
    curated = pd.read_csv(ROOT / "data" / "ai_layoffs_capex.csv")
    live = pd.DataFrame(rows, columns=curated.columns)
    live.to_csv(ROOT / "data" / "live_capex.csv", index=False, lineterminator="\n")
    both = live.merge(curated, on=["entity", "metric", "period"], suffixes=("_live", "_curated"))
    off = both[(both.value_live - both.value_curated).abs() > 0.06]
    for r in off.itertuples():
        print(f"CHECK {r.entity} {r.period}: SEC {r.value_live}, curated {r.value_curated}")
    print(f"Wrote {len(live)} rows; {len(off)} differ from the curated file.")
    print(f"Update by hand as of {date.today()}: Challenger report (monthly), 2026 outlooks, AI run-rates, surveys.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
