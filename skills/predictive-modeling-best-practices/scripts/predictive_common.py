# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Table reading shared by collinearity_check.py and spatial_cv.py. collinearity_check.R has the same rules."""
import csv
import re

import pandas as pd

MISSING = {"", "na", "n/a", "nan", "null"}          # in any letter case
LON_NAMES = {"decimallongitude", "longitude", "lon"}
LAT_NAMES = {"decimallatitude", "latitude", "lat"}
RESPONSES = ("pa", "presence")
NOT_PREDICTORS = LON_NAMES | LAT_NAMES | {"x", "y", "cv_fold", "cv_block", "fold", *RESPONSES}


def not_predictor(name):
    """Coordinates, response, folds and identifiers such as ID, site_id or siteID."""
    return (name.lower() in NOT_PREDICTORS or re.search(r"(^|[_. ])(id|fid|objectid)$", name.lower()) is not None
            or re.search(r"[a-z]I[dD]$", name) is not None)


def read_table(path):
    """Read a CSV. Returns the table, without columns that have no name, and the number of those columns."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [[cell.strip() for cell in row] for row in csv.reader(f) if row]
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not in UTF-8. Save the file as CSV UTF-8") from None
    if len(rows) < 2:
        raise ValueError(f"{path} has no data rows")
    names = rows[0]
    if len(names) == 1 and (";" in names[0] or "\t" in names[0]):
        raise ValueError(f"{path} has one column. Save it with commas between columns and a decimal point")
    bad = [i for i, row in enumerate(rows[1:], 1) if len(row) != len(names)]
    if bad:
        raise ValueError(f"{path}: {len(names)} columns in the header, but data row {bad[0]} has {len(rows[bad[0]])}. "
                         "Correct the commas")
    repeated = sorted({n for n in names if n and names.count(n) > 1})
    if repeated:
        raise ValueError(f"repeated column names: {', '.join(repeated)}. Give each column its own name")
    table = pd.DataFrame(rows[1:], columns=names, dtype=object)
    table = table.mask(table.apply(lambda col: col.str.lower().isin(MISSING)))
    table = table.loc[:, [n != "" for n in names]]
    for name in table.columns:
        value = pd.to_numeric(table[name], errors="coerce")
        if (value.notna() | table[name].isna()).all():
            table[name] = value
    return table, names.count("")


def number(text, name):
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{name} must be a number, not '{text}'") from None
