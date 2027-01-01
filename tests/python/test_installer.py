# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""bin/install.mjs --claude must put each skill where Claude Code looks for it."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def install(cwd, *args):
    return subprocess.run([NODE, str(ROOT / "bin/install.mjs"), *args], cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8")


def test_version_is_the_one_of_the_package(tmp_path):
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    assert install(tmp_path, "--version").stdout.strip() == version


def test_claude_install_keeps_foreign_skills_and_updates_its_own(tmp_path):
    skills = tmp_path / ".claude" / "skills"
    mine = skills / "occupancy-and-detection" / "SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("mine", encoding="utf-8")

    first = install(tmp_path, "--claude")
    assert first.returncode == 0, first.stderr
    assert "occupancy-and-detection" in first.stderr
    assert mine.read_text(encoding="utf-8") == "mine"
    ids = {p.parent.name for p in ROOT.glob("skills/*/SKILL.md")}
    assert {p.parent.name for p in skills.glob("*/SKILL.md")} == ids
    shared = tmp_path / ".claude" / "ecological-agent-skills"
    for f in ("AGENT_CONTEXT.md", "requirements.txt", "environment-python.yaml", "KNOWN_ISSUES.md", "workflows"):
        assert (shared / f).exists(), f

    own = skills / "species-distribution-modeling" / "SKILL.md"
    own.write_text("old version", encoding="utf-8")
    assert install(tmp_path, "--claude").returncode == 0
    assert own.read_text(encoding="utf-8") == (ROOT / "skills/species-distribution-modeling/SKILL.md").read_text(encoding="utf-8")
    assert not list(tmp_path.rglob("__pycache__"))


def removed(kind):
    """The names of one of the lists in REMOVED."""
    block = re.search(rf"^  {kind}: \[(.*?)\]", (ROOT / "bin/install.mjs").read_text(encoding="utf-8"), re.M | re.S)
    return re.findall(r'"([\w-]+)"', block.group(1))


def old_installation(shared, skills=None):
    """Leaves the folders as an earlier version did: the files first, then the marker and AGENT_CONTEXT.md."""
    def write(path, text="old", age=100):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        then = path.stat().st_mtime - age
        os.utime(path, (then, then))
    index = {"_metadata": {"repository": "ecological-agent-skills"},
             "skills": [{"skill_id": s, "called_by_workflows": removed("workflows")} for s in removed("skills")]}
    for s in removed("skills"):
        for root in [shared / "skills"] + ([skills] if skills else []):
            write(root / s / "SKILL.md")
            write(root / s / "scripts" / "a.R")
            write(root / s / "scripts" / "__pycache__" / "a.pyc", age=0)      # not a change by the user
        if skills:
            write(skills / s / ".ecological-agent-skills", "3.2.1\n", age=50)
    for w in removed("workflows"):
        write(shared / "workflows" / w / "WORKFLOW.md")
    write(shared / "skills" / "SKILL_INDEX.json", json.dumps(index))
    write(shared / "AGENT_CONTEXT.md", age=50)


def test_removed_names_are_not_in_the_package():
    assert len(removed("skills")) == 8 and len(removed("workflows")) == 3
    for kind in ("skills", "workflows"):
        assert not [n for n in removed(kind) if (ROOT / kind / n / {"skills": "SKILL.md", "workflows": "WORKFLOW.md"}[kind]).exists()]


def test_removed_skills_of_an_older_version_go_away(tmp_path):
    skills, shared = tmp_path / ".claude" / "skills", tmp_path / ".claude" / "ecological-agent-skills"
    old_installation(shared, skills)
    foreign = skills / "landscape-connectivity"                     # same name, but not written by the installer
    (foreign / ".ecological-agent-skills").unlink()
    edited = skills / "acoustic-monitoring"                         # ours, with a note of the user
    (edited / "scripts" / "my_notes.md").write_text("mine", encoding="utf-8")
    other = skills / "my-own-skill" / "SKILL.md"
    other.parent.mkdir()
    other.write_text("mine", encoding="utf-8")

    r = install(tmp_path, "--claude")
    assert r.returncode == 0, r.stderr
    ids = {p.parent.name for p in ROOT.glob("skills/*/SKILL.md")}
    assert {p.name for p in skills.iterdir()} == ids | {"landscape-connectivity", "acoustic-monitoring", "my-own-skill"}
    assert (edited / "scripts" / "my_notes.md").exists() and str(edited) in r.stderr and str(foreign) not in r.stderr
    assert {p.name for p in (shared / "skills").iterdir() if p.is_dir()} == ids
    assert {p.name for p in (shared / "workflows").iterdir()} == {p.parent.name for p in ROOT.glob("workflows/*/WORKFLOW.md")}


def test_custom_path_loses_only_what_an_older_version_left(tmp_path):
    mine = tmp_path / "a" / "skills" / "landscape-connectivity" / "SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("mine", encoding="utf-8")
    assert install(tmp_path, "--path", "a").returncode == 0         # never installed here before
    assert mine.read_text(encoding="utf-8") == "mine"

    old_installation(tmp_path / "b")
    changed = tmp_path / "b" / "workflows" / removed("workflows")[0] / "WORKFLOW.md"
    os.utime(changed)
    r = install(tmp_path, "--path", "b")
    assert r.returncode == 0, r.stderr
    assert {p.name for p in (tmp_path / "b" / "skills").iterdir() if p.is_dir()} == {p.parent.name for p in ROOT.glob("skills/*/SKILL.md")}
    assert changed.exists() and str(changed.parent) in r.stderr
