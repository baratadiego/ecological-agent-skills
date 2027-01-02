# GBIF Credentials Setup

GBIF credentials are **optional**. With them, `download_from_gbif.py` and `download_from_gbif.R`
can use the asynchronous download, which has a citable DOI. A publication needs that DOI.

The scripts use the asynchronous download for species with more than **50,000 records** (counted
with the filters of the script). For smaller species they use the occurrence search, which has
**no DOI**, unless you add `--doi`:

```bash
python skills/ecological-data-foundation/scripts/download_from_gbif.py "Panthera onca" data/raw/gbif BR --doi
Rscript skills/ecological-data-foundation/scripts/download_from_gbif.R "Panthera onca" data/raw/gbif BR --doi
```

Without credentials, the scripts use the occurrence search for every species (no DOI, at most
100,000 records) and stop if `--doi` was given.

---

## Step 1 — Create a free GBIF account

1. Go to https://www.gbif.org
2. Click **Login** > **Register**
3. Fill in username, email, and password
4. Confirm your email address

---

## Step 2 — Set environment variables

Set these three variables in your shell before running any skill:

```bash
# Linux / macOS — add to ~/.bashrc or ~/.zshrc
export GBIF_USER="your_gbif_username"
export GBIF_PWD="your_gbif_password"
export GBIF_EMAIL="your_email@example.com"
```

```powershell
# Windows — PowerShell (current session only)
$env:GBIF_USER  = "your_gbif_username"
$env:GBIF_PWD   = "your_gbif_password"
$env:GBIF_EMAIL = "your_email@example.com"
```

```powershell
# Windows — PowerShell (permanent, per user)
[System.Environment]::SetEnvironmentVariable("GBIF_USER",  "your_gbif_username", "User")
[System.Environment]::SetEnvironmentVariable("GBIF_PWD",   "your_gbif_password", "User")
[System.Environment]::SetEnvironmentVariable("GBIF_EMAIL", "your_email@example.com", "User")
```

If using conda, you can also add them to `environment.yaml` under `variables:`
(not recommended for shared/committed files — use a `.env` file instead).

---

## Step 3 — Verify

```bash
python -c "import os; print(os.getenv('GBIF_USER'))"
```

Should print your GBIF username.

---

## When credentials are used vs. not used

| Scenario | Method used | DOI | Max records |
|----------|-------------|-----|-------------|
| Credentials set, `--doi` given | Asynchronous download | Yes | No limit |
| Credentials set, more than 50,000 records | Asynchronous download | Yes | No limit |
| Credentials set, 50,000 records or fewer | Occurrence search | No | 50,000 |
| No credentials | Occurrence search | No | 100,000 |
| No credentials, `--doi` given | None: the script stops | - | - |

When the script gets fewer records than GBIF has, it warns and writes `completeness: PARTIAL: n of N records`
in the metadata file. Those records are not a random sample: split the download by country or years,
or use `--doi`.

GBIF sends the results after the first 10,000 of a search very slowly (minutes for each page). For
larger species the scripts make one search for each group of years, newest first, and one for each
month of a year with more than 10,000 records. 100,000 records take about 10 to 20 minutes. In such
a year, a month is cut at 10,000 records and records without a month are left out: both count as
`PARTIAL`.

Every method treats coordinate uncertainty in the same way: records above 10 km are removed, and
records that do not state it are kept, with `False` in the column `coordinateUncertaintyStated`.
The metadata file has the three counts (within the limit, not stated, above the limit).

---

## Citing GBIF downloads

After an asynchronous download, the `download_metadata_*.txt` file has the DOI. Cite it in publications as:

> GBIF.org (YYYY) GBIF Occurrence Download https://doi.org/10.15468/dl.XXXXXX

---

## Troubleshooting

**"GBIF async download requires environment variables"** or **"GBIF credentials not set"** —
see Step 2 above.

**"GBIF has no species '...', only the KINGDOM Animalia"** — the name is misspelled or not in
the GBIF taxonomy. The species is skipped.

**Exit code 1** — no species was downloaded. With a list, the log names the species without records.

**"GBIF has no '...'. Downloading the closest name, ..."** — the name has a small spelling error. Check that the name
GBIF chose is the species you want. It is also in `download_metadata_*.txt`.
