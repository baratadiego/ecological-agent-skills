# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""clean_occurrences.py: dates as GBIF writes them, and a report that counts every record."""
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).resolve().parents[2] / "skills/ecological-data-foundation/scripts/clean_occurrences.py"


def clean(tmp_path, dates, repeat=0):
    df = pd.DataFrame({"species": "Aa bb", "decimalLatitude": [-10 - i / 10 for i in range(len(dates))],
                       "decimalLongitude": -50.5, "eventDate": dates})
    pd.concat([df, df.head(repeat)]).to_csv(tmp_path / "raw.csv", index=False)
    r = subprocess.run([sys.executable, str(SCRIPT), "raw.csv", "out"], cwd=tmp_path, capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    flagged = pd.read_csv(tmp_path / "out/flagged_records.csv", dtype=str)
    assert (flagged["QA_status"] == "DATE_FUTURE").all()
    return flagged["eventDate"].tolist(), (tmp_path / "out/qa_report.md").read_text(encoding="utf-8"), r.stdout


def test_dates_with_and_without_time_zone_are_compared(tmp_path):
    future, _, _ = clean(tmp_path, ["2020-01-01T10:00:00Z", "2020-01-01T10:00:00-03:00", "2020-01-01", "2990-01-01",
                                    "2150-01-01T00:00:00Z"])
    assert future == ["2990-01-01", "2150-01-01T00:00:00Z"]


def test_partial_dates_and_intervals_are_read_whatever_the_first_row_is(tmp_path):
    future, report, _ = clean(tmp_path, ["2020-01-01T10:00:00", "2150-01-01", "2150-05", "2150", "1998", "1998-07",
                                         "2001-01-01/2001-02-01"])
    assert future == ["2150-01-01", "2150-05", "2150"]
    assert "Dates that could not be read: 0" in report


def test_years_alone_are_dates(tmp_path):
    future, report, _ = clean(tmp_path, [1998, None, 2150])          # pandas reads this column as decimal numbers
    assert [float(y) for y in future] == [2150]
    assert "Dates that could not be read: 0" in report


def test_unreadable_dates_are_counted_but_empty_ones_are_not(tmp_path):
    future, report, log = clean(tmp_path, ["2020-01-01", "summer 2019", "15/03/2020", None])
    assert future == []
    assert "Dates that could not be read: 2" in report and "could not be read" in log


def test_report_counts_the_records_of_the_input_and_the_duplicates(tmp_path):
    _, report, _ = clean(tmp_path, ["2020-01-01"] * 5, repeat=2)
    assert "Raw records: 7" in report
    assert "Exact duplicates removed: 2" in report
    assert "Clean records: 5" in report
