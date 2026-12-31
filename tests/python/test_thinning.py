# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Spatial thinning in clean_occurrences.py: real distances, reproducible, species kept apart."""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")
SCRIPT = Path(__file__).resolve().parents[2] / "skills/ecological-data-foundation/scripts/clean_occurrences.py"


def clean(tmp_path, df, *args, name="out"):
    df.to_csv(tmp_path / "raw.csv", index=False)
    r = subprocess.run([sys.executable, str(SCRIPT), "raw.csv", name, *map(str, args)], cwd=tmp_path,
                       capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path / name, r.stdout


def min_km(d):
    lat, lon = np.radians(d["decimalLatitude"].to_numpy()), np.radians(d["decimalLongitude"].to_numpy())
    h = (np.sin((lat[:, None] - lat) / 2) ** 2
         + np.cos(lat[:, None]) * np.cos(lat) * np.sin((lon[:, None] - lon) / 2) ** 2)
    dist = 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))
    return dist[np.triu_indices(len(d), 1)].min()


@pytest.mark.parametrize("lon,lat", [(0.05, 0.05), (179.9, 10.0), (-50.0, 65.0)],
                         ids=["equator-greenwich", "date-line", "high-latitude"])
def test_no_pair_is_closer_than_the_distance(tmp_path, lon, lat):
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"species": "Aa bb", "decimalLatitude": lat + rng.uniform(-.4, .4, 300),
                       "decimalLongitude": (lon + rng.uniform(-.4, .4, 300) + 180) % 360 - 180})
    out, _ = clean(tmp_path, df, "--thin-km", 10)
    kept = pd.read_csv(out / "data_clean.csv")
    assert len(kept) > 10 and min_km(kept) >= 10
    assert len(kept) + len(pd.read_csv(out / "thinned_records.csv")) + len(pd.read_csv(out / "flagged_records.csv")) == 300
    assert "Raw records: 300" in (out / "qa_report.md").read_text(encoding="utf-8")
    again, _ = clean(tmp_path, df, "--thin-km", 10, name="again")
    assert (again / "data_clean.csv").read_text() == (out / "data_clean.csv").read_text()


def test_keeps_the_largest_set_and_separates_species(tmp_path):
    # Three points in a line 8 km apart: dropping the middle one keeps two, not one
    line = pd.DataFrame({"decimalLatitude": [1.0] * 3, "decimalLongitude": [10, 10 + 8 / 111.3, 10 + 16 / 111.3]})
    df = pd.concat([line.assign(species="Aa bb"), line.assign(species="Cc dd")])
    out, _ = clean(tmp_path, df, "--thin-km", 10)
    kept = pd.read_csv(out / "data_clean.csv")
    assert kept.groupby("species").size().to_dict() == {"Aa bb": 2, "Cc dd": 2}


def test_degrees_still_work_with_a_warning(tmp_path):
    df = pd.DataFrame({"decimalLatitude": [1.0, 1.05, 3.0], "decimalLongitude": [10.0, 10.05, 12.0]})
    out, log = clean(tmp_path, df, "0.1")
    assert "deprecated" in log and len(pd.read_csv(out / "data_clean.csv")) == 2
