# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""The package lists must hold what the scripts load: nothing missing, nothing left over."""
import ast
import json
import re
import runpy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = sorted(p.parent for p in ROOT.glob("skills/*/SKILL.md"))
CHECK = runpy.run_path(str(ROOT / "setup/check_packages.py"), run_name="registry")
PIP = CHECK["PIP_NAMES"]
R_BASE = {"base", "stats", "utils", "tools", "methods", "graphics", "grDevices", "grid", "parallel"}
WITH_SKLEARN = {"joblib"}            # installed by scikit-learn
NOT_A_SCRIPT = {"renv", "dismo"}     # renv itself; dismo has the data of examples/sdm/bradypus_real


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def python_loaded(skill):
    found = set()
    for path in (skill / "scripts").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and not node.level:
                found.add(node.module.split(".")[0])
    own = {p.stem for p in (skill / "scripts").glob("*.py")}
    return found - set(sys.stdlib_module_names) - own - WITH_SKLEARN


def r_loaded(skill):
    found = set()
    for path in (skill / "scripts").glob("*.R"):
        code = re.sub(r"^\s*#.*$", "", path.read_text(encoding="utf-8"), flags=re.M)
        found |= set(re.findall(r"""\b(?:library|require|requireNamespace)\(["']?([\w.]+)["']?\s*[,)]""", code))
        found |= set(re.findall(r"\b([A-Za-z][\w.]*)::", re.sub(r'"(?:\\.|[^"\\])*"', '""', code)))
    return found - R_BASE - {"p", "pkg"}          # p and pkg: names held in a variable


def r_registry():
    text = read("setup/packages.R")
    return {name: set(re.findall(r'"([\w.]+)"', packages)) for name, packages in
            re.findall(r"`([\w-]+)` = list\(.*?packages = (c\(.*?\)|character\(0\))", text, re.S)}


def test_registries_name_every_skill():
    names = {p.name for p in SKILLS}
    assert set(CHECK["SKILL_PACKAGES"]) == names
    assert set(r_registry()) == names


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.name)
def test_registry_holds_what_the_scripts_load(skill):
    assert set(CHECK["SKILL_PACKAGES"][skill.name]["packages"]) == python_loaded(skill)
    assert r_registry()[skill.name] == r_loaded(skill)


def test_python_environments():
    needed = {PIP.get(p, p) for s in SKILLS for p in python_loaded(s)}
    name = r"([A-Za-z][\w-]*)>="
    assert set(re.findall(rf"^{name}", read("requirements.txt"), re.M)) == needed
    for env in ("environment.yaml", "environment-python.yaml"):
        listed = set(re.findall(rf"^ +- {name}", read(env), re.M))
        assert {p for p in listed if not p.startswith("r-")} - {"python"} == needed, env


def test_r_environments():
    needed = {p for s in SKILLS for p in r_loaded(s)}
    assert set(json.loads(read("renv.lock"))["Packages"]) - NOT_A_SCRIPT == needed
    env = read("environment.yaml")
    conda = set(re.findall(r"^ +- r-([\w.]+)>=", env, re.M)) - {"base", "dismo"}
    others = re.search(r"Not on conda-forge.*?\n +# ((?:\w+, )+\w+)\n", env, re.S).group(1).split(", ")
    assert conda | {p.lower() for p in others} == {p.lower() for p in needed}


def ci_job(name):
    """The commands of one job of ci.yml."""
    return re.search(rf"^  {name}:\n(.*?)(?=^  [\w-]+:\n|\Z)", read(".github/workflows/ci.yml"), re.M | re.S).group(1)


def test_ci_installs_what_the_r_tests_ask_for():
    """A test skips when a package is missing, so a package that CI does not install hides the test for good."""
    installed = {p for line in re.findall(r"install\.packages\((c\(.*?\))\)", ci_job("r-tests")) for p in re.findall(r"'([\w.]+)'", line)}
    asked = set()
    for path in ROOT.glob("tests/r/test-*.R"):
        text = path.read_text(encoding="utf-8")
        for call in re.findall(r"(?:skip_if_not_installed|\bneeds)\((.*?)\)", text):
            asked |= set(re.findall(r'"([\w.]+)"', call))
        for names in re.findall(r"for \(\w+ in c\(([^)]*)\)\) skip_if_not_installed", text):
            asked |= set(re.findall(r'"([\w.]+)"', names))
    assert len(asked) > 10 and asked <= installed, sorted(asked - installed)


def test_ci_installs_what_the_python_tests_ask_for():
    both = ci_job("python-tests") + ci_job("r-tests")           # some tests run in the second job, with R
    installed = {w.strip("'").split(">")[0] for line in re.findall(r"pip install (.*)", both) for w in line.split()}
    asked = {m.split(".")[0] for path in ROOT.glob("tests/python/test_*.py")
             for m in re.findall(r'importorskip\("([\w.]+)"\)', path.read_text(encoding="utf-8"))}
    names = PIP | {"skbio": "scikit-bio"}
    assert asked and {names.get(m, m) for m in asked} <= installed
