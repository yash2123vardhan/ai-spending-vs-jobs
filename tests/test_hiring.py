"""The hiring test: it finds an effect built into made-up data, and the write-up matches the results."""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import hiring_test as ht


@pytest.fixture(scope="module")
def data():
    cells = ht.load()
    return cells, ht.with_exposure(cells)


def test_high_exposure_is_two_fifths_of_employment(data):
    e = data[1]
    assert e[e.high == 1].base.sum() / e.base.sum() == pytest.approx(0.4, abs=0.02)


@pytest.mark.parametrize("built_in", [0.0, -0.3])
def test_it_finds_an_effect_that_was_built_in(data, built_in):
    cells, e = data
    size = cells[(cells.what == "linked_employed") & (cells.year == ht.BASE) & cells.occ.isin(e.index)
                 & cells.age.isin(ht.YOUNG + ht.OLDER)]
    rows = [(y, r.age, r.occ, "hired_from_nonwork", r.n, r.n * 100 * (1 + built_in * (e.high[r.occ] * (r.age in ht.YOUNG) * (y > ht.BASE))))
            for r in size.itertuples() for y in range(2020, 2027)]
    fake = pd.DataFrame(rows, columns=["year", "age", "occ", "what", "n", "people"])
    assert ht.estimate(ht.panel(fake, e, ["hired_from_nonwork"]))["change_pct"] == pytest.approx(100 * built_in, abs=0.1)


def test_write_up_matches_the_results():
    fresh = ht.run()[0]
    saved = pd.read_csv(ht.OUT / "results.csv")
    assert np.allclose(fresh.change_pct, saved.change_pct, atol=0.01)
    text = (ht.OUT / "README.md").read_text(encoding="utf-8").replace("**", "")
    for r in saved.itertuples():
        row = f"| {r.change_pct:+.0f}% | {r.low:+.0f}% to {r.high:+.0f}% |"
        assert row in text, f"{r.test}: {row}"
    assert f"{saved.young_records[0]:,} young hires" in text
