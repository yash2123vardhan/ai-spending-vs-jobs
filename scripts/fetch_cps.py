#!/usr/bin/env python3
"""Count hires in the Current Population Survey (CPS) by year, age group and occupation.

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
                            dtype=id_types(raw), low_memory=False))


def id_types(raw: bytes) -> dict[str, type]:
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


def occupations(raw: bytes) -> pd.DataFrame:
    """Census occupation codes with the SOC codes each one covers, joined by spaces."""
    df = pd.read_csv(io.BytesIO(raw), dtype=str, encoding="utf-8-sig").fillna("")
    df.columns = ["row", "occ", "soc", "title"]
    rows = []
    for r in df.itertuples():
        if r.row == "detail":
            rows.append({"occ": int(r.occ), "title": r.title.strip(), "listed": r.soc.strip(), "parts": []})
        elif r.row == "combines-item" and rows:
            rows[-1]["parts"].append(r.soc.strip())
    return pd.DataFrame([{"occ": r["occ"], "title": r["title"], "group": r["listed"][:2],
                          "soc": " ".join(r["parts"] or [r["listed"]])} for r in rows])


def by_year(df: pd.DataFrame) -> pd.DataFrame:
    """Add up months. Years run December to November, so each starts just after ChatGPT's anniversary."""
    y, m = df.month.str[:4].astype(int), df.month.str[5:].astype(int)
    df = df.assign(year=y + (m == 12)).groupby(["year", "age", "occ", "what"])[["n", "people"]].sum().reset_index()
    return df.astype({"occ": int, "n": int}).assign(people=df.people.round(0).astype(int))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    occupations(download(CODES)).to_csv(OUT / "occupations.csv", index=False, lineterminator="\n")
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
    df = by_year(pd.concat(out))
    df.to_csv(OUT / "cells.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    pd.DataFrame(log).to_csv(OUT / "months.csv", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
