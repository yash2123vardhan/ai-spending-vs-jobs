import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import update_layoffs as ul


def texas_rows():
    """Made-up companies in the Texas open-data layout."""
    return json.dumps([{"notice_date": f"2026-07-0{1 + i}T00:00:00.000", "job_site_name": f"Test  Co {i}", "county_name": "Travis",
                        "total_layoff_number": str(10 * i + 2), "layoff_date": "2026-09-01T00:00:00.000", "city_name": "Austin"}
                       for i in range(5)] + [{"job_site_name": "No date or count"}]).encode()


def bls(*rows):
    return json.dumps({"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"data": [
        {"year": y, "period": p, "value": v} for y, p, v in rows]}]}}).encode()


def test_texas_is_parsed_newest_first():
    n = ul.parse_texas(texas_rows())
    assert len(n) == 5
    assert n[0] == {"company": "Test Co 4", "jobs": 42, "place": "Austin", "noticed": "2026-07-05", "effective": "2026-09-01"}


def test_texas_uses_last_year_until_january_has_data(monkeypatch):
    monkeypatch.setattr(ul, "download", lambda url: texas_rows())
    assert ul.state_record(ul.texas(2027))["year"] == 2026


def test_oregon_table():
    rows = "".join(f"<tr><td>{i}</td><td>12/{i}/2026</td><td>Large</td><td>1,0{i}0</td><td>Test &amp; Co</td><td>Salem</td></tr>" for i in range(1, 7))
    html = f"<table><tr><th>Track #</th><th>Notification Date</th><th>Layoff Type</th><th>Count</th><th>Employer</th><th>City</th></tr>{rows}</table>"
    n = ul.parse_oregon(html.encode())
    assert (n[0]["company"], n[0]["jobs"], n[0]["noticed"]) == ("Test & Co", 1060, "2026-12-06")


def test_a_changed_layout_is_reported():
    with pytest.raises(ValueError, match="header row not found"):
        ul.parse_oregon(b"<table><tr><th>Something else</th></tr></table>")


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
    out.write_text(json.dumps({"us": {"months": {"2026-10": 1567000}, "latest_month": "2026-10"}}))
    readme.write_text("a\n<!-- LIVE:START --><!-- LIVE:END -->\nb")
    monkeypatch.setattr(ul, "OUT", out)
    monkeypatch.setattr(ul, "README", readme)
    monkeypatch.setattr(ul, "download", lambda url: 1 / 0)
    ul.main()
    saved = json.loads(out.read_text())
    assert saved["us"]["latest_month"] == "2026-10" and set(saved["errors"]) == {"US", "Texas", "Oregon"}
    assert "142,393" in readme.read_text()
