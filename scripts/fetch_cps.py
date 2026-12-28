#!/usr/bin/env python3
"""Count hires in the Current Population Survey (CPS) by month, age group and occupation.

    python scripts/fetch_cps.py            # downloads about 9 GB, one month at a time

Links each person to the month before and writes data/cps/cells.csv.gz: small counts, no personal records.
The plan is in research/PLAN.md.
"""
from __future__ import annotations

import io
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "cps"
URL = "https://www2.census.gov/programs-surveys/cps/datasets/{y}/basic/{m}{yy:02d}pub.csv"
CODES = "https://www2.census.gov/programs-surveys/cps/datasets/2026/basic/cps_occupation_codes.csv"
CROSSWALK = "https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
KEY = ["hrhhid", "hrhhid2", "pulineno"]
COLS = KEY + ["hrmis", "prtage", "pesex", "pemlr", "prpertyp", "pwsswgt", "puiodp1"]
START = 2020
AGES = [(22, 23, "22-23"), (24, 25, "24-25"), (26, 27, "26-27"), (28, 34, "28-34"), (35, 49, "35-49"), (50, 64, "50-64")]


def download(url: str, tries: int = 4) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-spending-vs-jobs (open research project)"})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            if i == tries - 1:
                raise
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(10 * (i + 1))
    raise RuntimeError(url)


def tidy(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep adult civilians, with one consistent set of columns."""
    df = raw.rename(columns=str.lower)
    occ = next(c for c in ("ptio1ocd", "peio1ocd") if c in df)
    df = df[COLS + [occ]].rename(columns={occ: "occ"})
    for c in df.columns.difference(["hrhhid", "hrhhid2"]):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[(df.prpertyp == 2) & (df.pwsswgt > 0) & df.prtage.between(21, 65) & df.pemlr.between(1, 7)].copy()
    if df.pwsswgt.median() > 100_000:  # four implied decimals in some files
        df["pwsswgt"] /= 10_000
    df["emp"] = df.pemlr <= 2
    return df.drop_duplicates(KEY, keep=False)


def read(y: int, m: int) -> pd.DataFrame | None:
    try:
        raw = download(URL.format(y=y, m=MONTHS[m - 1], yy=y % 100))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    want = set(COLS) | {"ptio1ocd", "peio1ocd"}
    return tidy(pd.read_csv(io.BytesIO(raw), usecols=lambda c: c.lower() in want,
                            dtype=lambda_str(raw), low_memory=False))


def lambda_str(raw: bytes) -> dict[str, type]:
    """Household identifiers must stay text: they are too long for numbers."""
    head = raw[: raw.index(b"\n")].decode("utf-8-sig").strip().split(",")
    return {c: str for c in head if c.lower() in ("hrhhid", "hrhhid2")}


def age_group(age: pd.Series) -> pd.Series:
    out = pd.Series(pd.NA, index=age.index, dtype="object")
    for lo, hi, name in AGES:
        out[age.between(lo, hi)] = name
    return out


def link(before: pd.DataFrame, now: pd.DataFrame) -> pd.DataFrame:
    """Match people across two consecutive months. Rotation groups 1 and 5 have no month before."""
    now = now[~now.hrmis.isin([1, 5])]
    j = now.merge(before[KEY + ["hrmis", "prtage", "pesex", "emp", "occ"]], on=KEY, suffixes=("", "_b"))
    return j[(j.hrmis == j.hrmis_b + 1) & (j.pesex == j.pesex_b) & (j.prtage - j.prtage_b).between(-1, 2)]


def count(df: pd.DataFrame, what: str, occ: str = "occ") -> pd.DataFrame:
    g = df.assign(age=age_group(df.prtage)).dropna(subset=["age"])
    g = g[g[occ] > 0].groupby(["age", occ]).pwsswgt.agg(["size", "sum"]).reset_index()
    return g.set_axis(["age", "occ", "n", "people"], axis=1).assign(what=what)


def cells(now: pd.DataFrame, before: pd.DataFrame | None) -> tuple[pd.DataFrame, dict]:
    parts, info = [count(now[now.emp], "employed")], {"people": len(now)}
    if before is not None:
        j = link(before, now)
        info |= {"could_link": int((~now.hrmis.isin([1, 5])).sum()), "linked": len(j)}
        stayed = j.emp & j.emp_b
        asked = stayed & j.puiodp1.isin([1, 2])
        parts += [count(j[j.emp], "linked_employed"), count(j[j.emp & ~j.emp_b], "hired_from_nonwork"),
                  count(j[stayed & (j.puiodp1 == 2)], "hired_from_other_job"), count(j[asked], "asked_same_employer"),
                  count(j[j.emp_b], "linked_employed_before", "occ_b"), count(j[j.emp_b & ~j.emp], "left_work", "occ_b")]
    return pd.concat(parts), info


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "occupation_codes_raw.csv").write_bytes(download(CODES))
    try:
        for name, sheet in pd.read_excel(io.BytesIO(download(CROSSWALK)), sheet_name=None, header=None, dtype=str).items():
            sheet.to_csv(OUT / f"crosswalk_{re_safe(name)}.csv", index=False, header=False)
    except Exception as exc:
        print("crosswalk not saved:", type(exc).__name__, exc)
    today = date.today()
    months = [(y, m) for y in range(START, today.year + 1) for m in range(1, 13) if (y, m) < (today.year, today.month)]
    out, log, before = [], [], None
    with ThreadPoolExecutor(3) as pool:
        waiting = {}
        for i, (y, m) in enumerate(months):
            for k in months[i:i + 3]:
                waiting.setdefault(k, pool.submit(read, *k))
            now = waiting.pop((y, m)).result()
            if now is None:
                print(y, m, "no file")
                log.append({"month": f"{y}-{m:02d}", "people": 0})
                before = None
                continue
            c, info = cells(now, before)
            out.append(c.assign(month=f"{y}-{m:02d}"))
            log.append({"month": f"{y}-{m:02d}", **info})
            print(log[-1], flush=True)
            before = now
    df = pd.concat(out)[["month", "age", "occ", "what", "n", "people"]]
    df["occ"], df["people"] = df.occ.astype(int), df.people.round(0).astype(int)
    df.to_csv(OUT / "cells.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    pd.DataFrame(log).to_csv(OUT / "months.csv", index=False)
    return 0


def re_safe(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name).strip("_").lower()


if __name__ == "__main__":
    sys.exit(main())
