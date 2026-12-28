#!/usr/bin/env python3
"""Party votes on past tax laws, from Voteview (UCLA). Writes data/votes_candidates.csv and data/chambers.csv.

    python token-tax-ubi/scripts/fetch_votes.py

Lists every roll call near the date a law was signed, so that the final vote can be picked and checked by hand.
"""
import io
import re
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data"
BASE = "https://voteview.com/static/data/out"
LAWS = [  # law, congress, bill, date signed
    ("Revenue Act of 1940", 76, "HR10039", "1940-06-25"), ("Second Revenue Act of 1940", 76, "HR10413", "1940-10-08"),
    ("Revenue Act of 1941", 77, "HR5417", "1941-09-20"), ("Revenue Act of 1942", 77, "HR7378", "1942-10-21"),
    ("Current Tax Payment Act of 1943", 78, "HR2570", "1943-06-09"), ("Revenue Act of 1943", 78, "HR3687", "1944-02-25"),
    ("Revenue Act of 1950", 81, "HR8920", "1950-09-23"), ("Excess Profits Tax of 1950", 81, "HR9827", "1951-01-03"),
    ("Revenue Act of 1951", 82, "HR4473", "1951-10-20"), ("Tax Adjustment Act of 1966", 89, "HR12752", "1966-03-15"),
    ("Revenue and Expenditure Control Act of 1968", 90, "HR15414", "1968-06-28"), ("Tax Reform Act of 1969", 91, "HR13270", "1969-12-30"),
    ("Crude Oil Windfall Profit Tax Act of 1980", 96, "HR3919", "1980-04-02"),
    ("Tax Equity and Fiscal Responsibility Act of 1982", 97, "HR4961", "1982-09-03"),
    ("Social Security Amendments of 1983", 98, "HR1900", "1983-04-20"), ("Deficit Reduction Act of 1984", 98, "HR4170", "1984-07-18"),
    ("Tax Reform Act of 1986", 99, "HR3838", "1986-10-22"), ("Omnibus Budget Reconciliation Act of 1987", 100, "HR3545", "1987-12-22"),
    ("Omnibus Budget Reconciliation Act of 1990", 101, "HR5835", "1990-11-05"),
    ("Omnibus Budget Reconciliation Act of 1993", 103, "HR2264", "1993-08-10"),
    ("Patient Protection and Affordable Health Care Act of 2010", 111, "HR3590", "2010-03-23")]
PARTY = {100: "D", 200: "R"}


def get(path: str) -> pd.DataFrame:
    for i in range(4):
        try:
            req = urllib.request.Request(f"{BASE}/{path}", headers={"User-Agent": "ai-spending-vs-jobs (open research project)"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return pd.read_csv(io.BytesIO(r.read()), low_memory=False)
        except OSError:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows, chambers, cache = [], [], {}
    for law, cong, bill, signed in LAWS:
        for ch, name in (("H", "House"), ("S", "Senate")):
            if (cong, ch) not in cache:
                cache[cong, ch] = (get(f"rollcalls/{ch}{cong:03d}_rollcalls.csv"), get(f"votes/{ch}{cong:03d}_votes.csv"),
                                   get(f"members/{ch}{cong:03d}_members.csv"))
                time.sleep(1)
                m = cache[cong, ch][2].query("chamber == @name").drop_duplicates("icpsr")
                chambers.append({"congress": cong, "chamber": name, "democrats": int((m.party_code == 100).sum()),
                                 "republicans": int((m.party_code == 200).sum())})
            rc, votes, mem = cache[cong, ch]
            d = pd.to_datetime(rc.date)
            end = pd.Timestamp(signed) + timedelta(days=2)
            near = rc[(d <= end) & (d >= end - timedelta(days=120))]
            text = near[[c for c in ("bill_number", "vote_desc", "vote_question", "dtl_desc") if c in near]].fillna("").astype(str).agg(" | ".join, axis=1)
            num = re.sub(r"\D", "", bill)
            keep = text.str.replace(r"[^A-Za-z0-9| ]", "", regex=True).str.contains(rf"\bH\s?R\s?{num}\b|\b{num}\b", regex=True)
            for r, t in zip(near[keep].itertuples(), text[keep]):
                v = votes[votes.rollnumber == r.rollnumber].merge(mem[["icpsr", "party_code"]].drop_duplicates("icpsr"), on="icpsr")
                v = v.assign(p=v.party_code.map(PARTY).fillna("O"), yes=v.cast_code.isin([1, 2, 3]), no=v.cast_code.isin([4, 5, 6]))
                n = {f"{k}_{p}": int(v[(v.p == p)][k].sum()) for k in ("yes", "no") for p in "DRO"}
                rows.append({"law": law, "chamber": name, "congress": cong, "roll": r.rollnumber, "date": r.date, **n,
                             "yea": r.yea_count, "nay": r.nay_count, "text": t[:400]})
            print(law, name, int(keep.sum()), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "votes_candidates.csv", index=False)
    pd.DataFrame(chambers).to_csv(OUT / "chambers.csv", index=False)


if __name__ == "__main__":
    main()
