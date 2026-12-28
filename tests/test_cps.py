"""Linking and counting in the CPS script, on people made up for the test."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_cps as fc


def month(rows):
    cols = ["HRHHID", "HRHHID2", "PULINENO", "HRMIS", "PRTAGE", "PESEX", "PEMLR", "PRPERTYP", "PWSSWGT", "PUIODP1", "PTIO1OCD"]
    return fc.tidy(pd.DataFrame(rows, columns=cols))


BEFORE = month([
    ["a", "1", 1, 1, 23, 1, 4, 2, 1000, -1, -1],     # unemployed, then hired
    ["b", "1", 1, 1, 24, 2, 1, 2, 1000, -1, 1021],   # stays with the same employer
    ["c", "1", 1, 2, 25, 1, 1, 2, 1000, 1, 1021],    # leaves work
    ["d", "1", 1, 3, 40, 1, 1, 2, 1000, 1, 4020],    # changes employer
    ["e", "1", 1, 1, 23, 1, 7, 2, 1000, -1, -1]])    # a different person next month
NOW = month([
    ["a", "1", 1, 2, 23, 1, 1, 2, 1000, -1, 1021],
    ["b", "1", 1, 2, 25, 2, 1, 2, 1000, 1, 1021],
    ["c", "1", 1, 3, 25, 1, 5, 2, 1000, -1, -1],
    ["d", "1", 1, 4, 40, 1, 1, 2, 1000, 2, 4110],
    ["e", "1", 1, 2, 48, 1, 1, 2, 1000, -1, 1021],
    ["f", "1", 1, 1, 23, 1, 1, 2, 1000, -1, 1021]])  # first interview: no month before


def get(what):
    c, _ = fc.cells(NOW, BEFORE)
    return {(r.age, int(r.occ)): r.n for r in c[c.what == what].itertuples()}


def test_only_true_hires_are_counted():
    assert get("hired_from_nonwork") == {("22-23", 1021): 1}
    assert get("hired_from_other_job") == {("35-49", 4110): 1}


def test_leaving_work_is_counted_in_the_old_occupation():
    assert get("left_work") == {("24-25", 1021): 1}


def test_different_people_are_not_linked():
    assert len(fc.link(BEFORE, NOW)) == 4
