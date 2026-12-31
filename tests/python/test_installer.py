# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""bin/install.mjs --claude must put each skill where Claude Code looks for it."""
import json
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
