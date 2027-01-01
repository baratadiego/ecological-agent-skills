# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""The commands an agent reads in SKILL.md must be the ones the scripts accept."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = sorted(p.parent for p in ROOT.glob("skills/*/SKILL.md"))
RUNNER = {".R": "Rscript", ".py": "python", ".sh": "bash"}
INDEX = {s["skill_id"]: s for s in json.loads((ROOT / "skills/SKILL_INDEX.json").read_text(encoding="utf-8"))["skills"]}


def read(path):
    return path.read_text(encoding="utf-8")


def section(text, title):
    m = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_scripts_section_matches_the_scripts(skill):
    text = section(read(skill / "SKILL.md"), "Scripts").replace("\\|", "|")     # a pipe is escaped in tables
    scripts = {p.name: p for p in (skill / "scripts").iterdir() if p.suffix in RUNNER and "_common." not in p.name}
    assert set(re.findall(r"scripts/([\w.-]+\.(?:R|py|sh))", text)) == set(scripts)
    commands = re.findall(r"`((?:Rscript|python|bash) scripts/[^`]+)`", text)
    for command in commands:
        runner, path, *args = command.split(" ")
        name = path.removeprefix("scripts/")
        assert runner == RUNNER[Path(name).suffix]
        usage = [line for line in read(scripts[name]).splitlines()[:12] if "Usage:" in line]
        assert len(usage) == 1, f"{name}: one Usage line expected in the header, found {usage}"
        assert usage[0].lstrip("# ") == " ".join(["Usage:", runner, name, *args])


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_maturity_is_the_same_everywhere(skill):
    text = read(skill / "SKILL.md")
    maturity = re.search(r"^maturity: (\w+)$", text, re.M).group(1)
    assert maturity in ("core", "experimental")
    assert INDEX[skill.name]["maturity"] == maturity
    assert re.search(rf"^\| \d+ \| \[{skill.name}\].*\| {maturity} \|$", read(ROOT / "CATALOG.md"), re.M)
    assert ("**Maturity: experimental.**" in text) == (maturity == "experimental")


@pytest.mark.parametrize("workflow", sorted(ROOT.glob("workflows/*/WORKFLOW.md")), ids=lambda p: p.parent.name)
def test_commands_in_workflows_exist(workflow):
    for path in re.findall(r"(?:Rscript|python|bash) (skills/\S+)", read(workflow)):
        assert (ROOT / path).exists(), path


DOCS = sorted((ROOT / "docs").glob("*.md")) + sorted((ROOT / "skills/species-distribution-modeling/resources").glob("*.md"))


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_documents_cite_only_files_that_exist(doc):
    text = doc.read_text(encoding="utf-8")
    known = {p.name for p in ROOT.glob("skills/*/scripts/*")} | {p.name for p in (ROOT / "tests").rglob("*")}
    cited = set(re.findall(r"scripts/(\w+\.(?:R|py))\b", text))
    assert not cited - known, f"scripts that do not exist: {sorted(cited - known)}"
    links = [x.split("#")[0] for x in re.findall(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)", text)]
    assert not [x for x in links if x and not (doc.parent / x).exists()]


def test_smoke_cases_name_skills_and_workflows_that_exist():
    cases = json.loads((ROOT / "tests/agent_smoke/smoke_test_cases.json").read_text(encoding="utf-8"))["cases"]
    assert len({c["test_id"] for c in cases}) == len(cases)
    named = {s for c in cases for s in c["expected_skills_invoked"] + c["should_NOT_invoke"]}
    assert named == set(INDEX), "every skill needs a case, and a case cannot name another"
    assert all((ROOT / "workflows" / c["expected_workflow"]).is_dir() for c in cases if "expected_workflow" in c)
