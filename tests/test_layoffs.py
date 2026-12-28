import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import update_layoffs as ul


def workbook(stated=110):
    """Made-up companies in the layout the state uses."""
    b = openpyxl.Workbook()
    s = b.active
    s.title = "WARN Report Summary"
    s.append(["Report Summary", "Total"])
    s.append(["Employees Affected", stated])
    d = b.create_sheet("Detailed WARN Report ")
    d.append(["WARN REPORT - 07/01/2026 to 12/24/2026"])
    d.append(["County/Parish", "Notice\nDate", "Processed\nDate", "Effective\nDate", "Company", "Layoff/\nClosure", "No. Of\nEmployees", "Address"])
    for i in range(5):
        d.append(["Alameda County", datetime(2026, 7, 1 + i), datetime(2026, 7, 3 + i), "09/01/2026", f"Test Co {i}", "Layoff  Permanent", 10 * i + 2, "x"])
    d.append([None, None, None, None, "Report total", None, 110, None])
    out = io.BytesIO()
    b.save(out)
    return out.getvalue()


def bls(*rows):
    return json.dumps({"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"data": [
        {"year": y, "period": p, "value": v} for y, p, v in rows]}]}}).encode()


def test_warn_is_parsed_newest_first():
    r = ul.parse_warn(workbook())
    assert (r["total_jobs"], r["total_notices"]) == (110, 5)
    assert r["notices"][0] == {"company": "Test Co 4", "jobs": 42, "county": "Alameda", "type": "Layoff Permanent",
                               "noticed": "2026-07-05", "processed": "2026-07-07", "effective": "2026-09-01"}


def test_warn_rejects_a_total_that_does_not_match():
    with pytest.raises(ValueError, match="summary says"):
        ul.parse_warn(workbook(stated=500))


def test_jolts_and_estimate():
    us = ul.parse_jolts(bls(("2026", "M02", "1,400"), ("2026", "M01", "1600"), ("2025", "M12", "1700"), ("2025", "M13", "9")))
    assert us["latest_month"] == "2026-02" and us["months"]["2026-02"] == 1_400_000
    e = ul.estimate(us, datetime(2026, 3, 29, tzinfo=timezone.utc))  # 28 days after February
    assert e["count"] == pytest.approx(3_000_000 + 1_400_000, abs=1)


def test_estimate_restarts_in_january():
    us = ul.parse_jolts(bls(("2026", "M11", "1500")))
    e = ul.estimate(us, datetime(2027, 1, 2, tzinfo=timezone.utc))
    assert e["count"] == 50_000


def test_a_failed_source_keeps_old_data(tmp_path, monkeypatch):
    out, readme = tmp_path / "live.json", tmp_path / "README.md"
    out.write_text(json.dumps({"us": {"months": {"2026-10": 1567000}, "latest_month": "2026-10"}, "california": None}))
    readme.write_text("a\n<!-- LIVE:START --><!-- LIVE:END -->\nb")
    monkeypatch.setattr(ul, "OUT", out)
    monkeypatch.setattr(ul, "README", readme)
    monkeypatch.setattr(ul, "download", lambda url: 1 / 0)
    ul.main()
    saved = json.loads(out.read_text())
    assert saved["us"]["latest_month"] == "2026-10" and set(saved["errors"]) == {"us", "california"}
    assert "142,393" in readme.read_text()
