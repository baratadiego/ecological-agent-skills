# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
Tests for the occurrence download scripts.
No live API calls — all tests use mock data and pure logic.
Run: pytest tests/python/test_download_sources.py -v
"""
import inspect
import json
import re
import sys
import importlib.util
import zipfile
import types
from collections import Counter
from pathlib import Path
import tempfile
from unittest.mock import MagicMock

import pandas as pd
import pytest
import requests

SCRIPTS = Path(__file__).parents[2] / "skills" / "ecological-data-foundation" / "scripts"

# ── Standard schema columns ───────────────────────────────────────────────────
STANDARD_SCHEMA = [
    "species", "decimalLatitude", "decimalLongitude", "eventDate",
    "countryCode", "basisOfRecord", "coordinateUncertaintyInMeters",
    "datasetName", "occurrenceID", "source", "download_doi",
]


def make_stub(name: str):
    mod = types.ModuleType(name)
    mod.__spec__ = MagicMock()
    mod.get_observations = MagicMock(return_value={"results": [], "total_results": 0})
    return mod


def inject_stubs(*names: str) -> list:
    added = [n for n in names if n not in sys.modules]
    for name in added:
        sys.modules[name] = make_stub(name)
    return added


def load_module(script_path: Path, mod_name: str):
    stubs = inject_stubs("pyinaturalist", "requests")
    spec = importlib.util.spec_from_file_location(mod_name, script_path)
    mod  = importlib.util.module_from_spec(spec)
    original_exit = sys.exit
    sys.exit = lambda code=0: None  # prevent sys.exit(1) from killing test collection
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.exit = original_exit
        for name in stubs:        # leave no fake package behind for the other test files
            sys.modules.pop(name, None)
    return mod


# ── Load modules once ─────────────────────────────────────────────────────────
inat_mod  = load_module(SCRIPTS / "download_from_inat.py",  "download_inat")
obis_mod  = load_module(SCRIPTS / "download_from_obis.py",  "download_obis")
iucn_mod  = load_module(SCRIPTS / "download_from_iucn.py",  "download_iucn")
ebird_mod = load_module(SCRIPTS / "download_from_ebird.py", "download_ebird")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Schema validation helpers
# ─────────────────────────────────────────────────────────────────────────────

class TestStandardSchema:
    """Verify that standardise_records functions produce the required column set."""

    def test_inat_standardise_produces_schema(self):
        obs = [{
            "location": "-5.0,-55.0",
            "observed_on": "2022-03-15",
            "place_guess": "Brazil",
            "id": 12345678,
            "positional_accuracy": 10,
        }]
        df = inat_mod.standardise_records(obs, "Panthera onca")
        missing = [c for c in STANDARD_SCHEMA if c not in df.columns]
        assert missing == [], f"Missing schema columns: {missing}"

    def test_inat_standardise_drops_missing_coords(self):
        obs = [
            {"location": "invalid", "observed_on": "2022-01-01", "place_guess": "", "id": 1, "positional_accuracy": None},
            {"location": "-5.0,-55.0", "observed_on": "2022-01-01", "place_guess": "BR", "id": 2, "positional_accuracy": 10},
        ]
        df = inat_mod.standardise_records(obs, "Panthera onca")
        assert len(df) == 1
        assert df.iloc[0]["occurrenceID"] == "2"

    def test_inat_source_column_is_inat(self):
        obs = [{"location": "-5.0,-55.0", "observed_on": "2022-01-01",
                "place_guess": "BR", "id": 99, "positional_accuracy": 5}]
        df = inat_mod.standardise_records(obs, "Myrmecophaga tridactyla")
        assert df.iloc[0]["source"] == "iNaturalist"

    def test_obis_standardise_produces_schema(self):
        records = [{
            "decimalLatitude": -5.0,
            "decimalLongitude": -55.0,
            "eventDate": "2020-06-01",
            "countryCode": "BR",
            "basisOfRecord": "HUMAN_OBSERVATION",
            "coordinateUncertaintyInMeters": 100,
            "datasetName": "OBIS Dataset",
            "occurrenceID": "urn:obis:1234",
            "depth": 0.0,
        }]
        df = obis_mod.standardise_records(records, "Chelonia mydas")
        missing = [c for c in STANDARD_SCHEMA if c not in df.columns]
        assert missing == [], f"Missing schema columns: {missing}"

    def test_obis_extra_columns_present(self):
        records = [{"decimalLatitude": -5.0, "decimalLongitude": -55.0,
                    "depth": 10.0, "occurrenceID": "x1"}]
        df = obis_mod.standardise_records(records, "Chelonia mydas")
        assert "depth" in df.columns
        assert "marine" in df.columns

    def test_obis_source_column_is_obis(self):
        records = [{"decimalLatitude": -5.0, "decimalLongitude": -55.0}]
        df = obis_mod.standardise_records(records, "Chelonia mydas")
        assert df.iloc[0]["source"] == "OBIS"

    def test_iucn_standardise_produces_schema_no_countries(self):
        assessment = {
            "result": [{
                "taxonid": 15951,
                "category": "NT",
                "criteria": "A2cd",
                "population_trend": "Decreasing",
                "assessment_date": "2018-01-01",
            }]
        }
        df = iucn_mod.standardise_records(assessment, [], "Panthera onca")
        missing = [c for c in STANDARD_SCHEMA if c not in df.columns]
        assert missing == [], f"Missing schema columns: {missing}"

    def test_iucn_standardise_with_countries(self):
        assessment = {
            "result": [{"taxonid": 15951, "category": "NT", "criteria": "",
                        "population_trend": "Decreasing", "assessment_date": "2018-01-01"}]
        }
        countries = [{"code": "BR"}, {"code": "CO"}, {"code": "PE"}]
        df = iucn_mod.standardise_records(assessment, countries, "Panthera onca")
        assert len(df) == 3
        assert set(df["countryCode"]) == {"BR", "CO", "PE"}

    def test_iucn_extra_columns_present(self):
        assessment = {"result": [{"taxonid": 1, "category": "LC", "criteria": "",
                                   "population_trend": "Stable", "assessment_date": "2020-01-01"}]}
        df = iucn_mod.standardise_records(assessment, [], "Thalurania furcata")
        assert "rl_category" in df.columns
        assert "assessment_year" in df.columns


# ─────────────────────────────────────────────────────────────────────────────
# 2. OBIS quality flag filtering
# ─────────────────────────────────────────────────────────────────────────────

class TestOBISQualityFlags:

    def test_no_coord_flag_removed(self):
        records = [
            {"decimalLatitude": -5.0, "decimalLongitude": -55.0, "flags": "NO_COORD"},
            {"decimalLatitude": -5.0, "decimalLongitude": -55.0, "flags": ""},
        ]
        filtered = obis_mod.apply_quality_flags(records)
        assert len(filtered) == 1

    def test_zero_coord_flag_removed(self):
        records = [{"decimalLatitude": 0.0, "decimalLongitude": 0.0, "flags": "ZERO_COORD"}]
        filtered = obis_mod.apply_quality_flags(records)
        assert len(filtered) == 0

    def test_on_land_flag_removed(self):
        records = [{"decimalLatitude": -5.0, "decimalLongitude": -55.0, "flags": "ON_LAND"}]
        filtered = obis_mod.apply_quality_flags(records)
        assert len(filtered) == 0

    def test_clean_records_pass_through(self):
        records = [
            {"decimalLatitude": -5.0, "decimalLongitude": -55.0, "flags": ""},
            {"decimalLatitude": -6.0, "decimalLongitude": -56.0, "flags": None},
        ]
        filtered = obis_mod.apply_quality_flags(records)
        assert len(filtered) == 2


# ─────────────────────────────────────────────────────────────────────────────
# 3. eBird EBD parsing helpers
# ─────────────────────────────────────────────────────────────────────────────

class TestEBirdParsing:

    def _make_ebd_df(self, species="Jabiru mycteria", protocol="Stationary",
                      approved="1", year=2021, lat=-5.0, lon=-55.0):
        return pd.DataFrame({
            "SCIENTIFIC NAME":           [species],
            "LATITUDE":                  [lat],
            "LONGITUDE":                 [lon],
            "OBSERVATION DATE":          [f"{year}-06-15"],
            "COUNTRY CODE":              ["BR"],
            "SAMPLING EVENT IDENTIFIER": ["S12345678"],
            "PROTOCOL TYPE":             [protocol],
            "EFFORT DISTANCE KM":        [1.5],
            "DURATION MINUTES":          [60],
            "OBSERVER ID":               ["obsr123"],
            "APPROVED":                  [approved],
            "REVIEWED":                  ["0"],
        })

    def test_standardise_ebd_schema(self):
        df = self._make_ebd_df()
        std = ebird_mod.standardise_ebd(df, "Jabiru mycteria")
        missing = [c for c in STANDARD_SCHEMA if c not in std.columns]
        assert missing == [], f"Missing: {missing}"

    def test_standardise_ebd_extra_columns(self):
        df = self._make_ebd_df()
        std = ebird_mod.standardise_ebd(df, "Jabiru mycteria")
        assert "effort_distance_km" in std.columns
        assert "duration_minutes"   in std.columns
        assert "observer_id"        in std.columns

    def test_standardise_ebd_source_is_ebird(self):
        df = self._make_ebd_df()
        std = ebird_mod.standardise_ebd(df, "Jabiru mycteria")
        assert std.iloc[0]["source"] == "eBird"

    def test_standardise_ebd_wrong_species_empty(self):
        df = self._make_ebd_df(species="Jabiru mycteria")
        std = ebird_mod.standardise_ebd(df, "Ara ararauna")
        assert len(std) == 0


# ─────────────────────────────────────────────────────────────────────────────
# 4. Metadata save functions (no network; writes to temp dir)
# ─────────────────────────────────────────────────────────────────────────────

class TestMetadataSave:

    def test_inat_metadata_written(self, tmp_path):
        inat_mod.save_metadata(tmp_path, "Panthera onca", 42, 2010, 2023, "research")
        meta_file = tmp_path / "download_metadata_iNat_Panthera_onca.txt"
        assert meta_file.exists()
        content = meta_file.read_text(encoding="utf-8")
        assert "iNaturalist" in content
        assert "42" in content

    def test_obis_metadata_written(self, tmp_path):
        obis_mod.save_metadata(tmp_path, "Chelonia mydas", 15, 1990, 2022, None)
        meta_file = tmp_path / "download_metadata_OBIS_Chelonia_mydas.txt"
        assert meta_file.exists()
        content = meta_file.read_text(encoding="utf-8")
        assert "OBIS" in content
        assert "CC0" in content

    def test_iucn_metadata_written(self, tmp_path):
        iucn_mod.save_metadata(tmp_path, "Panthera onca", 15951, "NT", "2018")
        meta_file = tmp_path / "download_metadata_IUCN_Panthera_onca.txt"
        assert meta_file.exists()
        content = meta_file.read_text(encoding="utf-8")
        assert "IUCN" in content
        assert "15951" in content


# ─────────────────────────────────────────────────────────────────────────────
# 5. Complete runs against stand-ins for the services (no network)
# ─────────────────────────────────────────────────────────────────────────────

def response(status, body):
    resp = requests.Response()
    resp.status_code = status
    resp._content = body if isinstance(body, bytes) else json.dumps(body).encode()
    resp.headers["Content-Type"] = "application/json"
    resp.url = "https://stand-in"
    return resp


def run_main(mod, monkeypatch, *args):
    """Run main() as the command line does and return the exit code."""
    monkeypatch.setattr(sys, "argv", ["script.py", *map(str, args)])
    try:
        mod.main()
    except SystemExit as e:
        return e.code or 0
    return 0


def read_csv(folder, pattern):
    return pd.read_csv(next(folder.glob(pattern)))


class TestInatRun:
    OBS = {"id": 7, "location": [-1.5, -50.2], "observed_on": "2022-03-15", "place_guess": "Para, BR",
           "positional_accuracy": 12, "public_positional_accuracy": 28000, "obscured": True}

    def test_location_list_is_read(self, tmp_path, monkeypatch):
        """get_observations() of pyinaturalist turns "lat,lon" into a list."""
        monkeypatch.setattr(inat_mod, "get_observations",
                            lambda **kw: {"results": [self.OBS], "total_results": 1})
        assert run_main(inat_mod, monkeypatch, "Panthera onca", tmp_path) == 0
        df = read_csv(tmp_path, "occurrences_raw_iNat_*.csv")
        assert list(df[["decimalLatitude", "decimalLongitude"]].iloc[0]) == [-1.5, -50.2]
        assert df["coordinateUncertaintyInMeters"][0] == 28000 and df["obscured"][0]

    def test_unreadable_coordinates_are_an_error(self, tmp_path, monkeypatch):
        monkeypatch.setattr(inat_mod, "get_observations",
                            lambda **kw: {"results": [{**self.OBS, "location": None}], "total_results": 1})
        assert run_main(inat_mod, monkeypatch, "Panthera onca", tmp_path) == 1
        assert not list(tmp_path.glob("*.csv"))

    def test_any_grade_sends_no_filter_and_the_cap_is_reported(self, tmp_path, monkeypatch):
        asked = []

        def page(**kw):
            asked.append(kw)
            return {"results": [self.OBS] * kw["per_page"], "total_results": 12000}
        monkeypatch.setattr(inat_mod, "get_observations", page)
        assert run_main(inat_mod, monkeypatch, "Panthera onca", tmp_path, 2000, 2024, "any") == 0
        assert asked[0]["quality_grade"] is None and len(asked) == 50
        assert "PARTIAL: 10000 of 12000" in next(tmp_path.glob("*.txt")).read_text(encoding="utf-8")

    def test_exit_code_when_nothing_came(self, tmp_path, monkeypatch):
        monkeypatch.setattr(inat_mod, "get_observations", lambda **kw: {"results": [], "total_results": 0})
        assert run_main(inat_mod, monkeypatch, "Panthera onca", tmp_path) == 1


class TestObisRun:
    """A stand-in that pages like OBIS: with `after`; it knows no offset."""

    def serve(self, monkeypatch, n, total=None, stuck=False):
        store = [{"id": f"{i:06d}", "occurrenceID": f"o{i}", "decimalLatitude": -5.0, "decimalLongitude": -35.0,
                  "flags": ["NO_DEPTH", "ON_LAND"] if i % 7 == 0 else ["NO_DEPTH"]} for i in range(n)]

        def get(url, params=None, timeout=None):
            after = "-1" if stuck else params.get("after", "-1")
            start = 0 if after == "-1" else int(after) + 1
            return response(200, {"total": total or n, "results": store[start:start + params["size"]]})
        monkeypatch.setattr(obis_mod, "requests",
                            types.SimpleNamespace(get=get, RequestException=requests.RequestException))

    def test_all_pages_and_flags_as_a_list(self, tmp_path, monkeypatch):
        self.serve(monkeypatch, 7000)
        assert run_main(obis_mod, monkeypatch, "Chelonia mydas", tmp_path) == 0
        df = read_csv(tmp_path, "occurrences_raw_OBIS_*.csv")
        assert len(df) == df["occurrenceID"].nunique() == 6000
        assert "n_flagged_removed: 1000" in next(tmp_path.glob("*.txt")).read_text(encoding="utf-8")

    def test_missing_records_are_reported(self, tmp_path, monkeypatch):
        self.serve(monkeypatch, 5100, total=6000)
        assert run_main(obis_mod, monkeypatch, "Chelonia mydas", tmp_path) == 0
        assert "PARTIAL: 5100 of 6000" in next(tmp_path.glob("*.txt")).read_text(encoding="utf-8")

    def test_repeated_page_is_an_error(self, tmp_path, monkeypatch):
        self.serve(monkeypatch, 7000, stuck=True)
        assert run_main(obis_mod, monkeypatch, "Chelonia mydas", tmp_path) == 1
        assert not list(tmp_path.glob("*.csv"))

    def test_exit_code_when_nothing_came(self, tmp_path, monkeypatch):
        self.serve(monkeypatch, 0)
        assert run_main(obis_mod, monkeypatch, "Chelonia mydas", tmp_path) == 1


class TestEbirdRun:
    HEAD = ["SCIENTIFIC NAME", "LATITUDE", "LONGITUDE", "OBSERVATION DATE", "COUNTRY CODE",
            "SAMPLING EVENT IDENTIFIER", "PROTOCOL TYPE", "APPROVED", "SPECIES COMMENTS"]

    def write(self, path, comments):
        rows = [["Jabiru mycteria", "-5", "-55", "2021-06-15", "BR", f"S{i}", "Stationary", "1", c]
                for i, c in enumerate(comments)]
        path.write_text("\n".join("\t".join(r) for r in [self.HEAD, *rows]) + "\n", encoding="utf-8")

    def test_quotation_mark_in_a_comment(self, tmp_path, monkeypatch):
        comments = ["ok"] * 100
        comments[10], comments[80] = '"Large white stork, close', '"another'
        self.write(tmp_path / "ebd.txt", comments)
        assert run_main(ebird_mod, monkeypatch, tmp_path / "ebd.txt", "Jabiru mycteria", tmp_path / "out") == 0
        assert len(read_csv(tmp_path / "out", "*.csv")) == 100

    def test_lines_left_out_are_reported(self, tmp_path, monkeypatch, caplog):
        self.write(tmp_path / "ebd.txt", ["ok", "one\ttab too many", "ok"])
        assert run_main(ebird_mod, monkeypatch, tmp_path / "ebd.txt", "Jabiru mycteria", tmp_path / "out") == 0
        assert len(read_csv(tmp_path / "out", "*.csv")) == 2
        assert "EBD lines left out" in caplog.text and "line 3" in caplog.text

    def test_exit_code_without_records(self, tmp_path, monkeypatch):
        self.write(tmp_path / "ebd.txt", ["ok"])
        assert run_main(ebird_mod, monkeypatch, tmp_path / "ebd.txt", "Ara ararauna", tmp_path / "out") == 1


@pytest.mark.skipif(importlib.util.find_spec("pygbif") is None, reason="pygbif not installed")
class TestGbifRun:
    """A stand-in for api.gbif.org with its real rules, below pygbif and requests."""

    @pytest.fixture
    def gbif(self, tmp_path, monkeypatch):
        mod = load_module(SCRIPTS / "download_from_gbif.py", "download_gbif")
        for name in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr(mod.time, "sleep", lambda s: None)
        world = types.SimpleNamespace(mod=mod, n=10, fail_at=None, fails=99, posted=[], searches=[], out=tmp_path,
                                      one_month=False)

        def when(i):   # 30,000 records in 2020, then 4,000 in each earlier year
            year = 2020 if i < 30000 else 2019 - (i - 30000) // 4000
            return {"year": year, "month": 1 if world.one_month else i % 12 + 1}

        def record(i):   # 1 in 10 states 50 km, 1 in 10 states 5 m, the others state nothing
            rec = {"key": i, "gbifID": str(i), "species": "Panthera onca", "eventDate": "2020-01-01",
                   "decimalLatitude": -5.0, "decimalLongitude": -55.0, "issues": [],
                   "media": [{"type": "StillImage"}], "extensions": {"a": [1]}}
            return {**rec, **{0: {"coordinateUncertaintyInMeters": 50000.0},
                              1: {"coordinateUncertaintyInMeters": 5.0}}.get(i % 10, {})}

        def search(params):
            q = {}
            for k, v in (params.items() if isinstance(params, dict) else params):
                q.setdefault(k, []).append(v)
            world.searches.append(q)
            if any("," in str(b) for b in q.get("basisOfRecord", [])):
                return response(400, b"Invalid basisOfRecord")
            limit, offset = int(q.get("limit", [20])[0]), int(q.get("offset", [0])[0])
            assert offset < 10000, "GBIF takes minutes for each page from here on"
            if offset == world.fail_at and world.fails > 0:
                world.fails -= 1
                return response(503, b"busy")
            ids = range(world.n)
            if "coordinateUncertaintyInMeters" in q:   # a range leaves out the records without a value
                ids = [i for i in ids if i % 10 == 1]
            if world.n > 10000:
                first, last = (str(q["year"][0]).split(",") * 2)[:2]
                ids = [i for i in ids if int(first) <= when(i)["year"] <= int(last)
                       and when(i)["month"] == int(q.get("month", [when(i)["month"]])[0])]
            page = ids[offset:offset + min(limit, 300)]
            facets = [{"field": f.upper(), "counts": [{"name": str(k), "count": c} for k, c in
                                                      Counter(when(i)[f] for i in ids).most_common()]}
                      for f in q.get("facet", [])]
            return response(200, {"offset": offset, "limit": limit, "count": len(ids), "facets": facets,
                                  "endOfRecords": offset + len(page) >= len(ids),
                                  "results": [record(i) for i in page]})

        known = set(inspect.signature(requests.Session.request).parameters)

        def request(session, method, url, params=None, data=None, **kw):
            if set(kw) - known:   # pygbif passes on arguments it does not know
                raise TypeError(f"Session.request() got an unexpected keyword argument {(set(kw) - known).pop()!r}")
            if "species/match" in url:
                name = (params or {}).get("name") or (params or {}).get("scientificName")
                if name == "Panthera onca":
                    return response(200, {"usageKey": 5219426, "rank": "SPECIES", "matchType": "EXACT",
                                          "scientificName": "Panthera onca (Linnaeus, 1758)"})
                if name == "Panthera oncca":
                    return response(200, {"usageKey": 5219426, "rank": "SPECIES", "matchType": "FUZZY",
                                          "canonicalName": "Panthera onca", "scientificName": "Panthera onca (Linnaeus, 1758)"})
                if name == "Felis onca":
                    return response(200, {"usageKey": 2435226, "acceptedUsageKey": 5219426, "rank": "SPECIES",
                                          "matchType": "EXACT", "status": "SYNONYM", "species": "Panthera onca",
                                          "scientificName": "Felis onca Linnaeus, 1758"})
                return response(200, {"usageKey": 1, "rank": "KINGDOM", "matchType": "HIGHERRANK",
                                      "scientificName": "Animalia"})
            if "occurrence/count" in url:
                return response(400, b"Invalid parameter name: hasCoordinate")
            if "occurrence/search" in url:
                return search(params or {})
            if url.endswith("occurrence/download/request"):
                world.posted.append(json.loads(data))
                return response(201, b"0000001-270101")
            raise AssertionError(f"unexpected request: {url}")
        monkeypatch.setattr(requests.Session, "request", request)

        zipped = tmp_path / "0000001-270101.zip"
        rows = ["gbifID\tspecies\tdecimalLatitude\tdecimalLongitude\teventDate\tcoordinateUncertaintyInMeters\tlocality",
                "1\tPanthera onca\t-5\t-55\t2020-01-01\t50000\tx", '2\tPanthera onca\t-5\t-55\t2020-01-01\t5\t"open',
                "3\tPanthera onca\t-5\t-55\t2020-01-01\t\ty"]
        with zipfile.ZipFile(zipped, "w") as z:
            z.writestr("0000001-270101.csv", "\n".join(rows) + "\n")
        monkeypatch.setattr(mod.occ, "download_meta", lambda key: {
            "status": "SUCCEEDED", "doi": "10.15468/dl.test", "totalRecords": 3, "downloadLink": zipped.as_uri()})
        return world

    def run(self, world, monkeypatch, *args, species="Panthera onca"):
        return run_main(world.mod, monkeypatch, species, world.out, *args)

    def meta(self, world):
        return (world.out / "download_metadata_Panthera_onca.txt").read_text(encoding="utf-8")

    def set_credentials(self, monkeypatch):
        for name in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"):
            monkeypatch.setenv(name, "x")

    def check_uncertainty(self, world, within, missing, above):
        df = read_csv(world.out, "occurrences_raw_GBIF_*.csv")
        assert len(df) == within + missing
        assert (df["coordinateUncertaintyStated"] == df["coordinateUncertaintyInMeters"].notna()).all()
        assert not (df["coordinateUncertaintyInMeters"] > 10000).any()
        assert re.findall(r"n_uncertainty\S+ \(\w+\): (\d+)", self.meta(world)) == [
            str(within), str(missing), str(above)]
        return df

    def test_search_keeps_records_without_uncertainty(self, gbif, monkeypatch):
        gbif.n = 700
        assert self.run(gbif, monkeypatch, "BR") == 0
        df = self.check_uncertainty(gbif, within=70, missing=560, above=70)
        assert {"species", "eventDate"} <= set(df.columns) and "extensions" not in df.columns
        assert all(q["country"] == ["BR"] and len(q["basisOfRecord"]) == 3 for q in gbif.searches)
        assert "PARTIAL" not in self.meta(gbif)

    def test_large_species_without_credentials_uses_the_search(self, gbif, monkeypatch, caplog):
        gbif.n = 100500
        assert self.run(gbif, monkeypatch) == 0
        self.check_uncertainty(gbif, within=10000, missing=80000, above=10000)
        assert "PARTIAL: 100000 of 100500" in self.meta(gbif)
        assert "credentials are missing" in caplog.text and not gbif.posted
        assert read_csv(gbif.out, "occurrences_raw_GBIF_*.csv")["key"].is_unique
        assert sum(q.get("offset") == [0] for q in gbif.searches) == 21   # 12 months of 2020, 18 years two by two

    def test_spelling_error_gives_a_warning_and_the_correct_name(self, gbif, monkeypatch, caplog):
        gbif.n = 20
        assert self.run(gbif, monkeypatch, "br", species="Panthera oncca") == 0
        assert "GBIF has no 'Panthera oncca'. Downloading the closest name, Panthera onca" in caplog.text
        assert "Name in GBIF: Panthera onca (match: FUZZY)" in self.meta(gbif)
        assert all(q["country"] == ["BR"] and q["checklistKey"] == [gbif.mod.BACKBONE] for q in gbif.searches)

    def test_month_above_the_fast_part_of_a_search_is_cut(self, gbif, monkeypatch):
        gbif.n, gbif.one_month = 12000, True
        assert self.run(gbif, monkeypatch) == 0
        assert "PARTIAL: 10000 of 12000" in self.meta(gbif)

    def test_large_species_with_credentials_uses_the_download(self, gbif, monkeypatch):
        gbif.n = 50001
        self.set_credentials(monkeypatch)
        assert self.run(gbif, monkeypatch, "BR") == 0
        self.check_uncertainty(gbif, within=1, missing=1, above=1)
        predicates = {p["key"]: p.get("values", p.get("value")) for p in gbif.posted[0]["predicate"]["predicates"]}
        if "checklistKey" in inspect.signature(gbif.mod.occ.download).parameters:      # pygbif 0.7: another taxonomy by default
            assert gbif.posted[0]["checklistKey"] == gbif.mod.BACKBONE
        assert predicates["BASIS_OF_RECORD"] == ["HUMAN_OBSERVATION", "MACHINE_OBSERVATION", "PRESERVED_SPECIMEN"]
        assert predicates["COUNTRY"] == "BR" and "COORDINATE_UNCERTAINTY_IN_METERS" not in predicates
        assert "DOI: 10.15468/dl.test" in self.meta(gbif)
        assert "Download key: 0000001-270101" in self.meta(gbif)

    def test_doi_option(self, gbif, monkeypatch):
        assert self.run(gbif, monkeypatch, "--doi") == 1           # no credentials: no silent change of method
        assert not gbif.searches and not gbif.posted
        self.set_credentials(monkeypatch)
        assert self.run(gbif, monkeypatch, "", "2000", "--doi") == 0
        assert len(gbif.posted) == 1 and "year_from: 2000" in self.meta(gbif)

    def test_failed_page(self, gbif, monkeypatch):
        gbif.n, gbif.fail_at, gbif.fails = 700, 300, 2             # passing failure: try again
        assert self.run(gbif, monkeypatch) == 0
        assert "n_records: 630" in self.meta(gbif)
        for f in gbif.out.glob("*.csv"):
            f.unlink()
        gbif.fails = 99                                            # lasting failure: no partial file
        assert self.run(gbif, monkeypatch) == 1
        assert not list(gbif.out.glob("*.csv"))

    def test_synonym_warns_with_the_accepted_name(self, gbif, monkeypatch, caplog):
        self.run(gbif, monkeypatch, species="Panthera onca")
        assert "synonym" not in caplog.text
        self.run(gbif, monkeypatch, species="Felis onca")
        assert "'Felis onca' is a synonym of Panthera onca" in caplog.text

    def test_exit_code(self, gbif, monkeypatch):
        assert self.run(gbif, monkeypatch, species="Panthera onka") == 1   # matches only "Animalia"
        assert not gbif.searches
        two = gbif.out / "two.csv"
        two.write_text("scientificName\nPanthera onka\nPanthera onca\n")
        assert self.run(gbif, monkeypatch, species=two) == 0
        gbif.n = 0
        assert self.run(gbif, monkeypatch, species="Panthera onca") == 1
