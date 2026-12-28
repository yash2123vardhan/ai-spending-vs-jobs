#!/usr/bin/env python3
"""Does AI reduce entry-level hiring? Runs the test set out in research/PLAN.md.

    python scripts/hiring_test.py     # writes research/results.csv, yearly.csv and the chart

Uses the counts in data/cps/cells.csv.gz (made by fetch_cps.py) and published AI exposure scores.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf

ROOT = Path(__file__).resolve().parents[1]
CPS, OUT = ROOT / "data" / "cps", ROOT / "research"
YOUNG, OLDER, OLDEST = ["22-23", "24-25"], ["35-49"], ["50-64"]
BASE = 2022  # years run December to November, so 2022 is December 2021 to November 2022


# ---------------------------------------------------------------- exposure
def soc_scores() -> pd.DataFrame:
    """Scores by 6-digit SOC code: the average of the detailed O*NET jobs inside it."""
    df = pd.read_csv(CPS / "exposure_gpts_are_gpts.csv")
    df["soc"] = df["O*NET-SOC Code"].str[:7]
    return df.groupby("soc")[["dv_rating_beta", "human_rating_beta"]].mean()


def score(soc: str, scores: pd.DataFrame) -> pd.Series | None:
    """Average score of the SOC codes in a census code. X and trailing zeros stand for any digit (15-124X, 29-1000)."""
    found = []
    for code in soc.split():
        hit = scores[scores.index == code]
        for stem in (code.rstrip("X"), code.rstrip("X").rstrip("0")):
            if hit.empty and len(stem) >= 4:
                hit = scores[scores.index.str.startswith(stem)]
        if len(hit):
            found.append(hit.mean())
    return pd.concat(found, axis=1).mean(axis=1) if found else None


def exposure() -> pd.DataFrame:
    codes = pd.read_csv(CPS / "occupations.csv", dtype={"soc": str, "group": str}).fillna("")
    s = soc_scores()
    rows = {r.occ: score(r.soc, s) for r in codes.itertuples()}
    out = pd.DataFrame({k: v for k, v in rows.items() if v is not None}).T
    out.index.name = "occ"
    out.columns = ["ai", "ai_human"]
    return out.join(codes.set_index("occ")[["title", "group"]])


# ---------------------------------------------------------------- panel
def load() -> pd.DataFrame:
    return pd.read_csv(CPS / "cells.csv.gz")


def with_exposure(cells: pd.DataFrame) -> pd.DataFrame:
    e = exposure()
    base = cells[(cells.what == "employed") & (cells.year == BASE)].groupby("occ").people.sum()
    e["base"] = base.reindex(e.index).fillna(0)
    e = e.sort_values("ai")
    e["high"] = (e.base.cumsum() / e.base.sum() > 0.6).astype(int)  # top two fifths of employment
    z = np.average(e.ai, weights=e.base), np.average(e.ai_human, weights=e.base)
    e["ai_z"] = (e.ai - z[0]) / np.sqrt(np.average((e.ai - z[0]) ** 2, weights=e.base))
    e["human_z"] = (e.ai_human - z[1]) / np.sqrt(np.average((e.ai_human - z[1]) ** 2, weights=e.base))
    return e


def panel(cells: pd.DataFrame, e: pd.DataFrame, what: list[str], young=YOUNG, older=OLDER, years=None) -> pd.DataFrame:
    df = cells[cells.what.isin(what) & cells.occ.isin(e.index) & cells.age.isin(young + older)].copy()
    df["young"] = df.age.isin(young).astype(int)
    years = years or sorted(df.year.unique())
    index = pd.MultiIndex.from_product([e.index, [0, 1], years], names=["occ", "young", "year"])
    df = df.groupby(["occ", "young", "year"])[["people", "n"]].sum().reindex(index, fill_value=0).reset_index()
    df = df.merge(e[["high", "ai_z", "human_z", "group"]], left_on="occ", right_index=True)
    for name, parts in {"oa": ("occ", "young"), "oy": ("occ", "year"), "ay": ("young", "year"), "gay": ("group", "young", "year")}.items():
        df[name] = df[list(parts)].astype(str).agg("_".join, axis=1)
    return df


def estimate(df: pd.DataFrame, exposed="high", after=lambda y: y > BASE, fixed="oa + oy + ay") -> dict:
    df = df.assign(x=df[exposed] * df.young * after(df.year).astype(int))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = pf.fepois(f"people ~ x | {fixed}", df, vcov={"CRV1": "occ"})
    b, se = fit.coef()["x"], fit.se()["x"]
    pct = lambda v: 100 * (np.exp(v) - 1)
    return {"change_pct": pct(b), "low": pct(b - 1.96 * se), "high": pct(b + 1.96 * se), "p_value": fit.pvalue()["x"],
            "log_estimate": b, "std_error": se, "detectable_fall_pct": pct(-2.8 * se)}


def yearly(df: pd.DataFrame) -> pd.DataFrame:
    others = [y for y in sorted(df.year.unique()) if y != BASE]
    for y in others:
        df[f"x{y}"] = df.high * df.young * (df.year == y).astype(int)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = pf.fepois("people ~ " + " + ".join(f"x{y}" for y in others) + " | oa + oy + ay", df, vcov={"CRV1": "occ"})
    b, se = fit.coef(), fit.se()
    out = pd.DataFrame({"year": others, "b": b.values, "se": se.values})
    out = pd.concat([out, pd.DataFrame({"year": [BASE], "b": [0.0], "se": [0.0]})]).sort_values("year")
    for name, v in {"change_pct": out.b, "low": out.b - 1.96 * out.se, "high": out.b + 1.96 * out.se}.items():
        out[name] = 100 * (np.exp(v) - 1)
    return out[["year", "change_pct", "low", "high"]].reset_index(drop=True)


def run() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cells = load()
    e = with_exposure(cells)
    hires = ["hired_from_nonwork"]
    rows = []

    def add(kind, name, df, **kw):
        used = df[df.young == 1]
        rows.append({"kind": kind, "test": name, **estimate(df, **kw), "young_records": int(used.n.sum())})

    main = panel(cells, e, hires)
    computer = e[e.group != "15"]
    add("Main", "Hires from non-employment, ages 22-25", main)
    add("Secondary", "All hires, including moves between employers", panel(cells, e, hires + ["hired_from_other_job"]))
    add("Secondary", "Employment", panel(cells, e, ["employed"]))
    add("Secondary", "Leaving work", panel(cells, e, ["left_work"]))
    before = panel(cells, e, hires, years=[y for y in sorted(cells.year.unique()) if y <= BASE])
    add("Check", "Placebo date: December 2021", before, after=lambda y: y == BASE)
    add("Check", "Placebo group: ages 50-64 against 35-49", panel(cells, e, hires, young=OLDEST))
    add("Check", "Without computer occupations", panel(cells, computer, hires))
    add("Check", "Without 2020 and 2021", panel(cells, e, hires, years=[y for y in sorted(cells.year.unique()) if y >= BASE]))
    add("Check", "Only within broad occupation groups", main, fixed="oa + oy + gay")
    add("Check", "Exposure as a score, per standard deviation", main, exposed="ai_z")
    add("Check", "Human-rated exposure, per standard deviation", main, exposed="human_z")
    add("Check", "Ages 22-27", panel(cells, e, hires, young=YOUNG + ["26-27"]))
    # Added after seeing the results, because the two score checks disagreed with the main test (see research/PLAN.md).
    add("Added later", "Score, placebo date: December 2021", before, exposed="ai_z", after=lambda y: y == BASE)
    add("Added later", "Score, only within broad occupation groups", main, exposed="ai_z", fixed="oa + oy + gay")
    add("Added later", "Score, without 2020 and 2021", main[main.year >= BASE], exposed="ai_z")
    return pd.DataFrame(rows), yearly(main), e


def chart(y: pd.DataFrame) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.axhline(0, color="#888", lw=1)
    ax.axvline(BASE + 0.5, color="#888", lw=1, ls="--")
    ax.errorbar(y.year, y.change_pct, yerr=[y.change_pct - y.low, y.high - y.change_pct], fmt="o", color="#1f5fbf", capsize=4, lw=2, ms=7)
    ax.set_ylim(-45, 45)
    ax.text(BASE + 0.45, -43, "ChatGPT released", ha="right", color="#555")
    ax.set_xticks(y.year)
    ax.set_ylabel("Difference from 2022, %")
    ax.set_xlabel("Year (December to November; 2020 starts in February)")
    ax.set_title("Hiring of 22-25s in AI-exposed jobs, relative to less exposed jobs and ages 35-49", loc="left", fontsize=12, weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.01, 0.01, "Bars show 95% ranges. Source: Current Population Survey, people linked month to month.", fontsize=9, color="#555")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "hiring_by_year.png", dpi=160)
    plt.close(fig)


def main() -> None:
    res, by_year, e = run()
    res.round(4).to_csv(OUT / "results.csv", index=False, lineterminator="\n")
    by_year.round(2).to_csv(OUT / "yearly.csv", index=False, lineterminator="\n")
    chart(by_year)
    print(res.drop(columns=["log_estimate"]).round(3).to_string(index=False), by_year.round(1).to_string(index=False), sep="\n\n")


if __name__ == "__main__":
    main()
