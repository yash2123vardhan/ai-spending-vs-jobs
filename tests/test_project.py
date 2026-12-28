import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import analysis as an
import update_data as up


@pytest.fixture(scope="module")
def result():
    return an.run()


def test_data_is_valid():
    assert an.validate(*an.load())


def test_validation_catches_an_unsourced_value():
    main, events, sent = an.load()
    main.loc[0, "source_url"] = None
    with pytest.raises(ValueError, match="source link"):
        an.validate(main, events, sent)


def test_readme_role_table_matches_the_data(result):
    readme = (an.ROOT / "README.md").read_text(encoding="utf-8")
    labels = {"main_reason": "Main reason", "paying_for_ai": "Paying for AI", "not_cited": "Not mentioned",
              "disputed": "Mixed messages", "one_of_several": "One of several reasons"}
    for role, label in labels.items():
        row = result["roles"].loc[an.AI_ROLES[role]]
        assert f"| {label} | {row.jobs_cut:,.0f} | {row.share_pct:.0f}% |" in readme


def test_lasting_savings_in_readme(result):
    o = result["offset"]
    assert o.loc["Oracle", "lasting_value_bn"] == pytest.approx(21000 * 300_000 / 1e9 * 0.82 / 0.15)
    readme = (an.ROOT / "README.md").read_text(encoding="utf-8")
    for company in ("Microsoft", "Meta", "Amazon", "Oracle"):
        assert f"{o.loc[company, 'lasting_offset_pct']:.0f}% at {company}" in readme


def test_big_five_capex_comes_from_sec_filings():
    main = an.load()[0]
    q = main[(main.metric == "capex_cash_ppe") & main.entity.isin(an.BIG_FIVE) & main.value.notna()]
    assert q.source_url.str.startswith("https://data.sec.gov/").all() and (q.source_tier == "primary").all()
    # Calendar-year totals printed in the 10-K filings, $bn
    for company, year, total in (("Alphabet", 2025, 91.447), ("Amazon", 2025, 131.819), ("Meta", 2025, 69.691), ("Alphabet", 2024, 52.535)):
        got = q[(q.entity == company) & q.period.str.startswith(str(year))].value.sum()
        assert got == pytest.approx(total, abs=0.002)


def test_annual_capex_adds_up(result):
    assert result["annual"].loc["Amazon", "2025"] == pytest.approx(131.819)
    assert result["annual"].loc["Alphabet", "2025"] == pytest.approx(91.4, abs=0.15)


def test_hurdle_by_hand():
    a = replace(an.ASSUMPTIONS, roic=0.10, margin=0.25, tax_rate=0.20)
    revenue, floor = an.required_revenue({"net": 800, "depreciation": 50}, a)
    assert revenue == pytest.approx(400) and not floor  # EBIT 100 / 0.25


def test_hurdle_covers_depreciation():
    a = replace(an.ASSUMPTIONS, roic=0.10, margin=0.50, tax_rate=0.20)
    assert an.required_revenue({"net": 800, "depreciation": 150}, a) == (pytest.approx(250), True)


def test_capital_base_one_vintage():
    import pandas as pd
    a = replace(an.ASSUMPTIONS, short_lived_share=0.5, short_life=5, long_life=20)
    cap = an.capital_base(pd.Series({2026: 100.0}), a)
    assert cap["net"] == pytest.approx(50 * 0.9 + 50 * 0.975)
    assert cap["depreciation"] == pytest.approx(12.5)


def test_hurdle_moves_the_right_way(result):
    g = result["grid"]
    assert (g.diff().dropna() > 0).all().all()
    assert (g.diff(axis=1).iloc[:, 1:] < 0).all().all()


def test_sec_year_to_date_becomes_quarters():
    f = lambda s, e, v, filed="2025-01-01": dict(start=s, end=e, val=v * 1e9, filed=filed)
    payload = {"units": {"USD": [
        f("2024-01-01", "2024-03-31", 10), f("2024-01-01", "2024-06-30", 25),
        f("2024-01-01", "2024-09-30", 45), f("2024-01-01", "2024-12-31", 70),
        f("2024-01-01", "2024-12-31", 71, "2026-01-01")]}}  # later restatement wins
    assert up.quarterly(payload) == {"2024Q1": 10, "2024Q2": 15, "2024Q3": 20, "2024Q4": 26}
