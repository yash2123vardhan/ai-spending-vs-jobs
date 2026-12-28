#!/usr/bin/env python3
"""Validate the datasets, compute the results and draw the charts.

    python scripts/analysis.py            # everything
    python scripts/analysis.py --check    # validation only

Money is in billions of US dollars. Assumptions live in ASSUMPTIONS below.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "data", ROOT / "output"
STATUSES = {"REPORTED", "DERIVED", "[EST]", "[VERIFY]"}
FLAGS = {"justified", "partly_justified", "overstated", "overstated_near_term",
         "misaligned", "context"}
AI_ROLES = {"main_reason": "AI named as the main reason", "one_of_several": "AI one of several reasons",
            "paying_for_ai": "Cut linked to paying for AI", "disputed": "Company gave mixed messages",
            "not_cited": "AI not mentioned"}
BIG_FOUR = ["Microsoft", "Alphabet", "Amazon", "Meta"]
BIG_FIVE = BIG_FOUR + ["Oracle"]
XAI = "xAI (SpaceX AI segment)"


@dataclass(frozen=True)
class Assumptions:
    """Model inputs. None of these is an observed fact."""

    roic: float = 0.15             # target after-tax return on invested capital
    margin: float = 0.35           # operating margin after depreciation
    tax_rate: float = 0.18         # cash tax rate on operating profit
    short_lived_share: float = 0.65  # servers, chips, network
    short_life: float = 5.5        # years
    long_life: float = 20.0        # years; buildings, power, cooling
    ai_native_share: float = 1.0   # AI share of xAI and CoreWeave capex
    loaded_cost_usd: float = 300_000  # yearly cost per job cut
    customer_return: float = 0.5   # surplus value a buyer needs over price
    seat_price_month: float = 30.0  # illustrative AI subscription price


ASSUMPTIONS = Assumptions()


# ---------------------------------------------------------------- loading
def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name, keep_default_na=True)


def validate(main: pd.DataFrame, events: pd.DataFrame, sent: pd.DataFrame) -> list[str]:
    """Raise on broken data. Return warnings for gaps that need a person."""
    errors: list[str] = []
    for name, df, value in (("main", main, "value"), ("sentiment", sent, "value"),
                            ("events", events, "headcount_cut")):
        bad = set(df["status"]) - STATUSES
        if bad:
            errors.append(f"{name}: unknown status {bad}")
        blank = df[value].isna()
        if (blank & (df["status"] != "[VERIFY]")).any():
            errors.append(f"{name}: blank value not marked [VERIFY]")
        url = "source_url"
        if (~blank & ~df[url].fillna("").str.startswith("https://")).any():
            errors.append(f"{name}: value without a source link")
    for name, df in (("main", main), ("sentiment", sent)):
        if df["record_id"].duplicated().any():
            errors.append(f"{name}: duplicate record_id")
    if main.duplicated(["entity", "metric", "period"]).any():
        errors.append("main: duplicate entity/metric/period")
    if sent["metric_key"].duplicated().any():
        errors.append("sentiment: duplicate metric_key")
    if set(sent["perception_vs_reality_flag"]) - FLAGS:
        errors.append("sentiment: unknown perception flag")
    if set(events["ai_role"]) - set(AI_ROLES):
        errors.append("events: unknown ai_role")

    get = lambda metric, period: lookup(main, "US employers", metric, period)
    for year in ("2024", "2025"):
        total = sum(get("announced_job_cuts", f"{year}Q{q}") for q in range(1, 5))
        if total != get("announced_job_cuts", year):
            errors.append(f"{year} job-cut quarters do not add up")
    ai25 = sum(get("ai_cited_job_cuts", p) for p in ("2025-01..06", "2025Q3", "2025Q4"))
    if ai25 != get("ai_cited_job_cuts", "2025"):
        errors.append("2025 AI-cited cuts do not add up")
    ai26 = sum(get("ai_cited_job_cuts", p) for p in ("2026Q1", "2026Q2", "2026Q3", "2026-10..11"))
    if ai26 != get("ai_cited_job_cuts", "2026-01..11"):
        errors.append("2026 AI-cited cuts do not add up")
    if errors:
        raise ValueError("Validation failed:\n- " + "\n- ".join(errors))
    n = sum(int(df["status"].eq("[VERIFY]").sum()) for df in (main, events, sent))
    return [f"{n} rows are marked [VERIFY] and need a manual check"]


def lookup(df: pd.DataFrame, entity: str, metric: str, period: str) -> float:
    hit = df[(df.entity == entity) & (df.metric == metric) & (df.period == str(period))]
    if len(hit) != 1 or pd.isna(hit["value"].iloc[0]):
        raise KeyError(f"No value for {entity} / {metric} / {period}")
    return float(hit["value"].iloc[0])


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    main = _read("ai_layoffs_capex.csv")
    main["period"] = main["period"].astype(str)
    live = DATA / "live_capex.csv"
    if live.exists():  # add only quarters the curated file does not have yet
        extra = pd.read_csv(live)
        keys = set(zip(main.entity, main.metric, main.period))
        new = [k not in keys for k in zip(extra.entity, extra.metric, extra.period)]
        if any(new):
            main = pd.concat([main, extra[new]], ignore_index=True)
    return main, _read("layoff_events.csv"), _read("workforce_sentiment.csv")


# ---------------------------------------------------------------- metrics
def quarterly_capex(main: pd.DataFrame) -> pd.DataFrame:
    rows = main[main.metric.isin(["capex_cash_ppe", "capex_segment"])
                & main.period.str.fullmatch(r"\d{4}Q[1-4]")]
    return rows.pivot(index="period", columns="entity", values="value").sort_index()


def annual_capex(main: pd.DataFrame) -> pd.DataFrame:
    """Calendar-year capex. 2026 is an outlook [EST], not a reported year."""
    q = quarterly_capex(main)
    years = q.groupby(q.index.str[:4]).agg(lambda s: s.sum() if s.notna().sum() == 4 else np.nan)
    years = years.drop(index="2026", errors="ignore")
    out = main[main.metric == "capex_2026_outlook"].set_index("entity")["value"]
    years.loc["2026"] = out
    years["CoreWeave"] = pd.Series({"2026": out["CoreWeave"]})
    return years.T


def layoffs_summary(main: pd.DataFrame) -> pd.DataFrame:
    get = lambda e, m, p: lookup(main, e, m, p)
    us, tech = "US employers", "US technology sector"
    rows = []
    for label, p in (("2024", "2024"), ("2025", "2025"), ("2025 Jan-Nov", "2025-01..11"),
                     ("2026 Jan-Nov", "2026-01..11")):
        total, ai = get(us, "announced_job_cuts", p), get(us, "ai_cited_job_cuts", p)
        rows.append([label, total, get(tech, "announced_job_cuts", p), ai, 100 * ai / total])
    df = pd.DataFrame(rows, columns=["period", "all_cuts", "tech_cuts", "ai_cited", "ai_share_pct"])
    df = df.set_index("period")
    for col in ("all_cuts", "tech_cuts", "ai_cited"):
        df[f"{col}_yoy_pct"] = np.nan
        for now, before in (("2025", "2024"), ("2026 Jan-Nov", "2025 Jan-Nov")):
            df.loc[now, f"{col}_yoy_pct"] = 100 * (df.loc[now, col] / df.loc[before, col] - 1)
    return df


def concentration(annual: pd.DataFrame) -> tuple[pd.Series, float]:
    """2026 shares and the Herfindahl-Hirschman index (0 to 10,000)."""
    share = (annual["2026"] / annual["2026"].sum() * 100).sort_values(ascending=False)
    return share, float((share ** 2).sum())


def ai_role_totals(events: pd.DataFrame) -> pd.DataFrame:
    """Jobs cut in the listed announcements, by the part the company gave AI."""
    g = events.groupby("ai_role")["headcount_cut"].agg(announcements="count", jobs_cut="sum")
    g = g.reindex(AI_ROLES).rename(index=AI_ROLES)
    g["share_pct"] = 100 * g["jobs_cut"] / g["jobs_cut"].sum()
    return g


def payroll_offset(events: pd.DataFrame, annual: pd.DataFrame, a: Assumptions) -> pd.DataFrame:
    """Yearly payroll saved by 2026 cuts, set against the 2026 capex outlook."""
    e = events[events.date.astype(str).str.startswith("2026") & events.company.isin(annual.index)]
    df = e.groupby("company")["headcount_cut"].sum().to_frame("jobs_cut_2026")
    df["payroll_saved_bn"] = df["jobs_cut_2026"] * a.loaded_cost_usd / 1e9
    df["capex_2026_bn"] = annual["2026"]
    df["offset_pct"] = 100 * df["payroll_saved_bn"] / df["capex_2026_bn"]
    # Savings repeat every year but capex is spent once, so also value the savings as if they lasted for ever,
    # after tax, at the target return.
    df["lasting_value_bn"] = df["payroll_saved_bn"] * (1 - a.tax_rate) / a.roic
    df["lasting_offset_pct"] = 100 * df["lasting_value_bn"] / df["capex_2026_bn"]
    return df


# ---------------------------------------------------------------- hurdle model
def ai_vintages(main: pd.DataFrame, annual: pd.DataFrame, a: Assumptions) -> pd.Series:
    """AI capex by year. Unlocated xAI and CoreWeave years count as zero."""
    out = {}
    for y in ("2024", "2025", "2026"):
        share = lookup(main, "Big Five hyperscalers", "ai_share_of_capex", y) / 100
        native = annual.loc[[XAI, "CoreWeave"], y].fillna(0).sum() * a.ai_native_share
        out[int(y)] = annual.loc[BIG_FIVE, y].sum() * share + native
    return pd.Series(out)


def capital_base(vintages: pd.Series, a: Assumptions, end: int = 2026) -> dict[str, float]:
    """Net invested capital at year end (mid-year spending) and run-rate depreciation."""
    s, net, dep = a.short_lived_share, 0.0, 0.0
    for year, k in vintages.items():
        age = end - year + 0.5
        net += k * (s * max(0, 1 - age / a.short_life) + (1 - s) * max(0, 1 - age / a.long_life))
        dep += k * (s / a.short_life * (age < a.short_life) + (1 - s) / a.long_life)
    return {"gross": float(vintages.sum()), "net": net, "depreciation": dep}


def required_revenue(capital: dict[str, float], a: Assumptions) -> tuple[float, bool]:
    """Annual revenue needed to earn the target return, and whether a floor binds.

    EBIT = ROIC * capital / (1 - tax).  Revenue = EBIT / margin, but never less
    than EBIT + depreciation, since costs cannot be below depreciation.
    """
    ebit = a.roic * capital["net"] / (1 - a.tax_rate)
    by_margin, floor = ebit / a.margin, ebit + capital["depreciation"]
    return max(by_margin, floor), floor > by_margin


def sensitivity(capital: dict[str, float], a: Assumptions) -> tuple[pd.DataFrame, pd.DataFrame]:
    roics = [0.10, 0.125, 0.15, 0.175, 0.20]
    margins = [0.25, 0.30, 0.35, 0.40, 0.45]
    cells = [[required_revenue(capital, replace(a, roic=r, margin=m)) for m in margins] for r in roics]
    kw = dict(index=pd.Index(roics, name="roic"), columns=pd.Index(margins, name="margin"))
    return (pd.DataFrame([[c[0] for c in row] for row in cells], **kw),
            pd.DataFrame([[c[1] for c in row] for row in cells], **kw))


def life_sensitivity(vintages: pd.Series, a: Assumptions) -> pd.DataFrame:
    """Shorter hardware life. The margin is held after depreciation in one column
    and before depreciation in the other, because the two answers differ a lot."""
    rows = []
    for life in (3.0, 4.0, 5.0, 5.5, 6.0):
        b = replace(a, short_life=life)
        cap = capital_base(vintages, b)
        ebit = b.roic * cap["net"] / (1 - b.tax_rate)
        rows.append([life, cap["net"], cap["depreciation"], required_revenue(cap, b)[0],
                     (ebit + cap["depreciation"]) / b.margin])
    return pd.DataFrame(rows, columns=["server_life_years", "net_capital", "depreciation",
                                       "revenue_margin_after_dep", "revenue_margin_before_dep"])


def actual_revenue(main: pd.DataFrame) -> dict[str, float]:
    """Two bounds: model developers only, and a gross sum that double counts."""
    r = main[(main.domain == "ai_revenue") & main.value.notna()].set_index("entity")["value"]
    return {"developers_only": float(r["OpenAI"] + r["Anthropic"]), "gross_overlapping": float(r.sum())}


def years_to_close(required: float, actual: float, growth: float) -> float:
    return max(0.0, float(np.log(required / actual) / np.log(1 + growth)))


# ---------------------------------------------------------------- sentiment
def perception_gaps(sent: pd.DataFrame) -> pd.DataFrame:
    v = sent.set_index("metric_key")["value"]
    rows = [
        ("Hiring managers minus students: AI will create jobs",
         v["manager_ai_creates_jobs"] - v["student_ai_creates_jobs"], "pp", "at least"),
        ("Class of 2026 pessimism that involves AI",
         v["student_pessimism"] * v["student_pessimism_ai_share"] / 100, "percent", "about"),
        ("Employers considering replacing entry-level workers with AI",
         v["employers_replace_entry_ai"], "percent", "exactly"),
        ("Pessimism gap: students who do not use AI minus users",
         v["student_pessimism_nonusers"] - v["student_pessimism_users"], "pp", "exactly"),
        ("Fear of obsolescence: under 45 divided by 45+",
         v["fear_obsolete_under45"] / v["fear_obsolete_45plus"], "ratio", "exactly"),
        ("Layoff risk in tech: infrequent divided by regular AI users",
         v["layoff_prob_nonusers"] / v["layoff_prob_users"], "ratio", "about"),
        ("Fear of job loss: frequent divided by infrequent AI users",
         v["fear_ratio_frequent_users"], "ratio", "more than"),
    ]
    return pd.DataFrame(rows, columns=["gap", "value", "unit", "precision"])


# ---------------------------------------------------------------- charts
BG, INK, MUTED, GRID = "#191919", "#efefef", "#9c9c9c", "#303030"
BLUE, ORANGE, AQUA = "#338ced", "#e76624", "#00a888"


def style() -> None:
    plt.rcParams.update({
        "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
        "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.edgecolor": "#474747", "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID,
        "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
        "font.family": "DejaVu Sans", "xtick.major.size": 0, "ytick.major.size": 0})


def finish(fig, name: str, title: str, subtitle: str, note: str) -> None:
    h = fig.get_figheight()
    fig.text(0.02, 1 - 0.18 / h, title, fontsize=15, weight="bold", va="top")
    fig.text(0.02, 1 - 0.52 / h, subtitle, fontsize=10, color=MUTED, va="top")
    fig.text(0.02, 0.12 / h, note, fontsize=8, color=MUTED, va="bottom")
    fig.tight_layout(rect=(0.01, 0.55 / h, 0.99, 1 - 0.85 / h))
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / name, dpi=160)
    plt.close(fig)


def chart_trend(main: pd.DataFrame) -> None:
    totals = quarterly_capex(main)[BIG_FOUR].dropna().sum(axis=1)
    quarters = [q for q in totals.index if q >= "2024Q1"]  # grows as live data arrives
    pos = {q: i for i, q in enumerate(quarters)}
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7.4), sharex=True)
    get = lambda p: lookup(main, "US employers", "ai_cited_job_cuts", p) / 1000
    top.bar(1, get("2024-01..09") / 3, width=2.8, color=BLUE, alpha=0.4)
    top.bar(4.5, get("2025-01..06") / 2, width=1.8, color=BLUE, alpha=0.4)
    top.text(1, get("2024-01..09") / 3 + 1.5, "average of\n3 quarters", ha="center", fontsize=8, color=MUTED)
    top.text(4.5, 1.5, "75 cuts in\nthe half year", ha="center", fontsize=8, color=MUTED)
    cited = main[(main.metric == "ai_cited_job_cuts") & main.value.notna()]
    for q in (q for q in quarters if q in set(cited.period)):
        top.bar(pos[q], get(q), width=0.8, color=BLUE)
        top.text(pos[q], get(q) + 1.2, f"{get(q):.0f}k" if get(q) else "0", ha="center", fontsize=9)
    top.set_ylim(0, 86)
    top.set_title("US job cuts where the employer cited AI (thousands)", loc="left", fontsize=10.5)
    capex = totals.reindex(quarters)
    fcf = main[(main.metric == "free_cash_flow") & main.entity.isin(BIG_FOUR)]
    fcf = fcf.groupby("period")["value"].agg(["sum", "count"]).query("count == 4")["sum"].reindex(quarters)
    x = range(len(quarters))
    bottom.plot(x, capex, color=ORANGE, lw=2, marker="o", ms=5)
    bottom.plot(x, fcf, color=AQUA, lw=2, marker="o", ms=5)
    bottom.axhline(0, color="#707070", lw=1)
    last = len(quarters) - 1
    bottom.text(last + 0.15, capex.iloc[-1], f"Capex\n${capex.iloc[-1]:.0f}bn", va="center")
    known = fcf.dropna()
    bottom.text(quarters.index(known.index[-1]) + 0.15, known.iloc[-1],
                f"Free cash flow\n{'-' if known.iloc[-1] < 0 else ''}${abs(known.iloc[-1]):.0f}bn", va="center")
    bottom.set_xlim(-0.6, last + 1.7)
    bottom.set_ylim(-55, max(225, capex.max() * 1.1))
    bottom.set_xticks(list(x), [q[:4] + "\n" + q[4:] if q.endswith("Q1") else q[4:] for q in quarters])
    bottom.set_title("Microsoft, Alphabet, Amazon and Meta combined ($bn a quarter)", loc="left", fontsize=10.5)
    for ax in (top, bottom):
        ax.grid(axis="x", visible=False)
    finish(fig, "01_layoffs_vs_capex.png", "AI spending kept climbing while AI-cited layoffs came in waves",
           f"Quarterly, {quarters[0]} to {quarters[-1]}. The two series are shown together for timing, not as cause and effect.",
           "Sources: Challenger, Gray & Christmas; SEC cash-flow statements via MoverTape and AI Industry Reviews. "
           "Pale bars: quarterly split not located.\nFree cash flow data starts in 2024 Q4.")


def chart_spenders(annual: pd.DataFrame) -> None:
    df = annual.sort_values("2026")
    share, hhi = concentration(annual)
    fig, ax = plt.subplots(figsize=(10, 6.6))
    y = np.arange(len(df))
    for off, year, color in ((-0.27, "2024", "#1757ac"), (0, "2025", BLUE), (0.27, "2026", "#9dc8f7")):
        # reversed so 2024 sits on top within each company
        bars = ax.barh(y - off, df[year].fillna(0), height=0.24, color=color,
                       label=year + (" outlook" if year == "2026" else ""))
        for bar, value, name in zip(bars, df[year], df.index):
            text = "not located" if pd.isna(value) else f"{value:.0f}"
            if year == "2026":
                text += f"  ({share[name]:.0f}% of total)"
            ax.text(bar.get_width() + 2, bar.get_y() + bar.get_height() / 2, text, va="center",
                    fontsize=8.5, color=MUTED if pd.isna(value) else INK)
    ax.set_yticks(y, [n.replace(" (SpaceX AI segment)", "") for n in df.index], color=INK)
    ax.set_xlim(0, df["2026"].max() * 1.2)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("$bn")
    ax.legend(frameon=False, loc="lower right")
    finish(fig, "02_top_spenders.png", f"Seven companies are on course to spend ${annual['2026'].sum():.0f}bn in 2026",
           f"Capital expenditure by calendar year, all purposes. Four companies make up "
           f"{share[BIG_FOUR].sum():.0f}% of the 2026 total.",
           "2024-25: cash purchases of property and equipment. 2026: guidance midpoints, reported quarters (Oracle) "
           "or an estimate (xAI). Microsoft and Meta\n2026 figures include finance leases, so their growth is "
           "overstated. OpenAI is left out because it mostly rents capacity counted here.")


def chart_hurdle(grid: pd.DataFrame, floor: pd.DataFrame, actual: dict[str, float], base: float) -> None:
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", ["#0e3d7e", "#257de0", "#cce3fd"])
    fig, ax = plt.subplots(figsize=(9, 6.4))
    ax.imshow(grid.values, cmap=cmap, aspect="auto")
    mid = (grid.values.min() + grid.values.max()) / 2
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            v = grid.iat[i, j]
            ink = "#0b0b0b" if v > mid else "#ffffff"
            star = "*" if floor.iat[i, j] else ""
            ax.text(j, i - 0.1, f"${v:,.0f}bn{star}", ha="center", va="center", color=ink, fontsize=12, weight="bold")
            ax.text(j, i + 0.2, f"{v / actual['developers_only']:.1f}x today", ha="center", va="center", color=ink, fontsize=9)
    ax.set_xticks(range(grid.shape[1]), [f"{m:.0%}" for m in grid.columns])
    ax.set_yticks(range(grid.shape[0]), [f"{r:.1%}" for r in grid.index])
    ax.set_xlabel("Operating margin (after depreciation)")
    ax.set_ylabel("Target after-tax ROIC")
    ax.grid(False)
    ax.spines[:].set_visible(False)
    finish(fig, "03_revenue_hurdle.png", f"AI needs about ${base:.0f}bn of yearly revenue in the base case",
           f"Base case: 15% ROIC, 35% margin. 'Today' is the OpenAI plus Anthropic run-rate, about "
           f"${actual['developers_only']:.0f}bn.",
           "Model output, not a forecast. Capital is estimated AI capex for 2024-26, net of depreciation.\n"
           "* The stated margin is impossible because depreciation alone is too large, so the minimum that covers it is shown.")


def chart_sentiment(sent: pd.DataFrame) -> None:
    v = sent.set_index("metric_key")["value"]
    pairs = [
        ("Workers", "Worry technology will make their job obsolete", v["fear_obsolete_all"],
         "Laid-off workers who name AI as the main reason", v["laidoff_blame_ai"], ""),
        ("Tech workers", "", np.nan, "Tech layoff probability, regular AI users", v["layoff_prob_users"], ""),
        ("", "", np.nan, "Tech layoff probability, infrequent AI users", v["layoff_prob_nonusers"], ""),
        ("Students", "Seniors who think AI will create jobs", v["student_ai_creates_jobs"],
         "Hiring managers who think so", v["manager_ai_creates_jobs"], ">"),
        ("Students", "Seniors pessimistic about their career", v["student_pessimism"],
         "Recent graduates in jobs that need no degree", v["grad_underemployment"], ""),
        ("Students", "Pessimistic seniors who point to AI", v["student_pessimism_ai_share"],
         "Employers considering replacing juniors with AI", v["employers_replace_entry_ai"], ""),
    ]
    rows = []
    for _, plabel, p, rlabel, r, sign in pairs:
        if not np.isnan(p):
            rows.append((plabel, p, ORANGE, ""))
        rows.append((rlabel, r, BLUE, sign))
    gaps = [0, 0, 0.6, 0, 0.6, 0, 0.6, 0, 0.6, 0]
    y = -np.cumsum(np.array([1.0] * len(rows)) + np.array(gaps))
    fig, ax = plt.subplots(figsize=(10, 6.8))
    ax.barh(y, [r[1] for r in rows], color=[r[2] for r in rows], height=0.7)
    for yi, (_, val, _, sign) in zip(y, rows):
        ax.text(val + 0.8, yi, f"{sign}{val:g}%", va="center")
    ax.set_yticks(y, [r[0] for r in rows], color=INK)
    ax.set_xlim(0, 70)
    ax.set_xticks([])
    ax.grid(False)
    ax.spines["bottom"].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (ORANGE, BLUE)]
    ax.legend(handles, ["What people feel", "Outcome or employer view"], frameon=False, loc="lower right")
    finish(fig, "04_sentiment_vs_reality.png", "Fear runs ahead of AI layoffs, but tight hiring is real",
           "Share of each group, percent. Paired bars compare related questions, not the same question.",
           "Sources: Gallup (Feb and Aug 2026), Handshake (Jul 2025), NACE (Aug-Sep 2026), New York Fed (2026 Q3). "
           "Full links in data/workforce_sentiment.csv.")


# ---------------------------------------------------------------- run
def run(a: Assumptions = ASSUMPTIONS) -> dict:
    main, events, sent = load()
    warnings = validate(main, events, sent)
    annual = annual_capex(main)
    vint = ai_vintages(main, annual, a)
    cap = capital_base(vint, a)
    req, _ = required_revenue(cap, a)
    grid, floor = sensitivity(cap, a)
    share, hhi = concentration(annual)
    return dict(main=main, events=events, sent=sent, warnings=warnings, annual=annual, vintages=vint,
                capital=cap, required=req, grid=grid, floor=floor, share=share, hhi=hhi,
                layoffs=layoffs_summary(main), offset=payroll_offset(events, annual, a),
                roles=ai_role_totals(events),
                life=life_sensitivity(vint, a), actual=actual_revenue(main), gaps=perception_gaps(sent))


def write_report(r: dict, a: Assumptions) -> str:
    big4 = r["annual"].loc[BIG_FOUR].sum()
    req, act = r["required"], r["actual"]
    parts = ["# Results", "Generated by `scripts/analysis.py`. Do not edit by hand.",
             "## Job cuts", r["layoffs"].round(1).to_markdown(),
             "## Capex by calendar year ($bn; 2026 is an outlook)", r["annual"].round(1).to_markdown(),
             f"Big Four growth: 2025 {100 * (big4['2025'] / big4['2024'] - 1):.0f}%, 2026 outlook "
             f"{100 * (big4['2026'] / big4['2025'] - 1):.0f}% (part of the 2026 rise is a wider definition).",
             f"Concentration index (HHI) for 2026: {r['hhi']:.0f}",
             f"## Payroll saved against capex (assumes ${a.loaded_cost_usd:,.0f} per job)",
             r["offset"].round(1).to_markdown(),
             "`offset_pct` compares one year of savings with one year of capex. `lasting_offset_pct` values the savings as if they "
             f"lasted for ever, after tax, at a {a.roic:.0%} return. That is generous: savings can fade and severance is left out.",
             "## AI's stated role in ten company layoffs", r["roles"].round(1).to_markdown(),
             "## Revenue hurdle ($bn)", pd.Series(asdict(a), name="assumption").to_markdown(),
             f"AI capex by year: {r['vintages'].round(0).to_dict()}",
             f"Gross capital {r['capital']['gross']:.0f}, net {r['capital']['net']:.0f}, "
             f"run-rate depreciation {r['capital']['depreciation']:.0f}",
             f"**Required yearly revenue: {req:.0f}**",
             f"Model developers' run-rate: {act['developers_only']:.0f} ({100 * act['developers_only'] / req:.0f}% of the hurdle). "
             f"Gross sum with double counting: {act['gross_overlapping']:.0f} ({100 * act['gross_overlapping'] / req:.0f}%).",
             "Years to close the gap if the capital base stood still: "
             + ", ".join(f"{years_to_close(req, act['developers_only'], g):.1f} at {g:.0%} growth" for g in (0.25, 0.5, 1.0)),
             f"Customer value needed, if buyers need {a.customer_return:.0%} more than they pay: {req * (1 + a.customer_return):.0f}",
             f"Equivalent paid seats at ${a.seat_price_month:.0f} a month: {req / (a.seat_price_month * 12):.2f} billion",
             "### ROIC (rows) by margin (columns)", r["grid"].round(0).to_markdown(),
             "### Server life", r["life"].round(0).assign(server_life_years=r["life"].server_life_years).to_markdown(index=False),
             "## Perception gaps", r["gaps"].round(1).to_markdown(index=False)]
    return "\n\n".join(parts) + "\n"


def main_cli() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="validate the data and stop")
    args = p.parse_args()
    if args.check:
        print("Data valid.", *validate(*load()), sep="\n")
        return
    r = run()
    style()
    chart_trend(r["main"])
    chart_spenders(r["annual"])
    chart_hurdle(r["grid"], r["floor"], r["actual"], r["required"])
    chart_sentiment(r["sent"])
    text = write_report(r, ASSUMPTIONS)
    (OUT / "results.md").write_text(text, encoding="utf-8")
    print(text, *r["warnings"], sep="\n")


if __name__ == "__main__":
    main_cli()
