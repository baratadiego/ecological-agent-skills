# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""The numbers in the README of an example must be those that tests/run_examples.sh checks."""
import csv
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = sorted(ROOT.glob("examples/*/*_real"))


def test_there_are_two():
    assert len(EXAMPLES) == 2


@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda p: p.name)
def test_readme_matches_expected(folder):
    table = dict(re.findall(r"^\| ([^|]+) \| (-?[\d.]+) \|$", (folder / "README.md").read_text(encoding="utf-8"), re.M))
    with open(folder / "expected.csv", encoding="utf-8") as f:
        expected = {r["result"]: float(r["value"]) for r in csv.DictReader(f)}
    assert set(table) == set(expected)
    for name, value in expected.items():
        assert float(table[name]) == pytest.approx(value / (1e6 if "(million" in name else 1))
