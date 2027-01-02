# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""The package lists must hold what the scripts load: nothing missing, nothing left over."""
import ast
import json
import os
import re
import runpy
import shutil
import subprocess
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


def test_one_command_installs_what_conda_forge_does_not_have():
    """README, INSTALL, environment.yaml and the installer give the same command, and it names the same packages."""
    command = re.search(r"^ +# (Rscript -e .*)$", read("environment.yaml"), re.M).group(1)
    others = re.search(r"Not on conda-forge.*?\n +# ((?:\w+, )+\w+)\n", read("environment.yaml"), re.S).group(1)
    assert re.findall(r"'(\w+)'", command) == others.split(", ")
    for path in ("README.md", "INSTALL.md", "bin/install.mjs"):
        assert command in read(path), path


def script(path, text):
    path.write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
    path.chmod(0o755)


@pytest.mark.skipif(sys.platform != "linux", reason="runs the commands of the container")
def test_devcontainer_message_works_without_setuptools(tmp_path):
    script(tmp_path / "R", "echo 'R version 4.5.3 (2026-03-11)'")
    script(tmp_path / "Rscript", "echo '100 R packages installed'")
    script(tmp_path / "python", f'exec "{sys.executable}" "$@"')
    (tmp_path / "pkg_resources.py").write_text("raise ImportError('not in a new venv')", encoding="utf-8")
    command = json.loads(read(".devcontainer/devcontainer.json"))["postCreateCommand"]
    env = os.environ | {"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "PYTHONPATH": str(tmp_path)}
    r = subprocess.run(command, shell=True, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert re.search(r"R 4\.5\.3 \+ Python 3\.\d+", r.stdout) and re.search(r"\d+ Python packages installed", r.stdout)


@pytest.mark.skipif(sys.platform != "linux", reason="checks the packages of Debian and Ubuntu")
def test_system_check_finds_proj_without_its_command_line_tool(tmp_path):
    """libproj-dev, which the script tells the user to install, has the library and not the `proj` command."""
    for tool in ("bash", "head"):
        (tmp_path / tool).symlink_to(shutil.which(tool))
    script(tmp_path / "apt-get", "")
    script(tmp_path / "pkg-config", 'case "$*" in *proj*) echo 9.4.0 ;; *) exit 1 ;; esac')
    r = subprocess.run([str(tmp_path / "bash"), str(ROOT / "setup/check_system_deps.sh")], capture_output=True,
                       text=True, env={"PATH": str(tmp_path), "NO_COLOR": "1"})
    assert re.search(r"^ +PROJ\b.* FOUND", r.stdout, re.M), r.stdout + r.stderr


@pytest.mark.skipif(sys.platform != "linux", reason="checks the packages of Debian and Ubuntu")
def test_system_check_finds_proj_of_the_conda_environment(tmp_path):
    """The conda environment has the library and no pkg-config."""
    for tool in ("bash", "head"):
        (tmp_path / tool).symlink_to(shutil.which(tool))
    script(tmp_path / "apt-get", "")
    (tmp_path / "include").mkdir()
    (tmp_path / "include" / "proj.h").touch()
    r = subprocess.run([str(tmp_path / "bash"), str(ROOT / "setup/check_system_deps.sh")], capture_output=True,
                       text=True, env={"PATH": str(tmp_path), "NO_COLOR": "1", "CONDA_PREFIX": str(tmp_path)})
    assert re.search(rf"^ +PROJ\b.* FOUND +\({re.escape(str(tmp_path))}/include/proj.h\)", r.stdout, re.M), r.stdout + r.stderr


def test_index_has_the_keywords_of_each_skill():
    """An agent searches the index by keyword, so it must have the ones that SKILL.md lists."""
    index = {s["skill_id"]: set(s["trigger_keywords"]) for s in json.loads(read("skills/SKILL_INDEX.json"))["skills"]}
    for skill in SKILLS:
        line = re.search(r"^\*\*trigger_keywords:\*\*(.*)$", read(f"skills/{skill.name}/SKILL.md"), re.M)
        if line:
            assert set(re.findall(r"`([^`]+)`", line.group(1))) <= index[skill.name], skill.name
    found = [s for s, words in index.items() if any(w.lower() in "extinction probability over 100 years" for w in words)]
    assert found == ["population-viability-analysis"]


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


def test_ci_runs_the_regression_suite_and_can_only_read():
    job = ci_job("python-tests")
    assert "bash tests/regression/run_regression_tests.sh" in job and "continue-on-error" not in job
    assert re.search(r"^permissions:\n  contents: read$", read(".github/workflows/ci.yml"), re.M)
