# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run the tasks with an agent (Claude Code, headless), with and without the skills, and score them.

  python benchmark/simulated/run.py --model MODEL --max-usd 3 --out runs            # shows the plan only
  python benchmark/simulated/run.py --model MODEL --max-usd 3 --out runs --execute  # calls the model: costs money

It signs in with CLAUDE_CODE_OAUTH_TOKEN (Claude subscription, from `claude setup-token`) or, without it, with
ANTHROPIC_API_KEY (paid by use). A run that is already in the results is not repeated.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tasks import HARD, TASKS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CONDITIONS = ("without", "with")
TOOLS = "Bash,Read,Write,Edit,Glob,Grep,Skill"           # no web access and no other agent
KEEP = ("PATH", "LANG", "LC_ALL", "TMPDIR", "PROJ_DATA", "PROJ_LIB", "GDAL_DATA",
        "ANTHROPIC_BASE_URL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
        "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")
SIGN_IN = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
FIELDS = ["task", "condition", "seed", "model", "score", "used_skill_script", "saw_repository", "finished",
          "cost_usd", "turns", "tool_calls", "minutes"]


def plan(tasks, seeds):
    """Same data for both conditions, and the two runs of a pair one after the other."""
    return [(t, c, s) for s in seeds for t in tasks for c in CONDITIONS]


def install_skills(folder):
    subprocess.run(["node", str(ROOT / "bin/install.mjs"), "--claude"], cwd=folder, check=True, capture_output=True)
    (folder / "CLAUDE.md").write_text(
        "Read AGENT_CONTEXT.md from .claude/ecological-agent-skills/ before any ecology task.\n", encoding="utf-8")


def command(prompt, model, max_usd):
    return ["claude", "--print", prompt, "--model", model, "--max-budget-usd", str(max_usd), "--output-format",
            "stream-json", "--verbose", "--tools", TOOLS, "--allowedTools", TOOLS, "--setting-sources", "project",
            "--strict-mcp-config", "--no-session-persistence"]


def sign_in():
    """The first that is set. Claude Code would prefer the API key, which costs money that a subscription does not."""
    return next(({name: os.environ[name]} for name in SIGN_IN if os.environ.get(name)), {})


def environment(home):
    """A clean one, so that the settings, skills and sign-in of the person who runs this do not count."""
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    return {**env, **sign_in(), "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"), "DISABLE_AUTOUPDATER": "1"}


def read_log(path):
    """What the agent did, from the log of the session."""
    result, commands, text = {}, [], Path(path).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            result = event
        content = (event.get("message") or {}).get("content") if event.get("type") == "assistant" else None
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                commands.append(json.dumps(block.get("input", {})))
    ours = [p.name for p in ROOT.glob("skills/*/scripts/*") if p.suffix in (".R", ".py")]
    return {
        "used_skill_script": any(f"scripts/{name}" in c for c in commands for name in ours),
        "saw_repository": any(str(ROOT) in c or "benchmark/simulated" in c for c in commands),
        "finished": bool(result) and not result.get("is_error", True),
        "cost_usd": result.get("total_cost_usd"), "turns": result.get("num_turns"),
        "tool_calls": len(commands),
    }


def remove_key(folder):
    """The agent can read the key or token, so it could be in any file that it wrote. The files may become public."""
    for key in (os.environ[name].encode() for name in SIGN_IN if os.environ.get(name)):
        for path in Path(folder).rglob("*"):
            if path.is_file() and not path.is_symlink() and key in (content := path.read_bytes()):
                path.write_bytes(content.replace(key, b"[key removed]"))


def run_one(task, condition, seed, model, max_usd, out, timeout):
    dest = out / f"{task}-{condition}-{seed}"
    dest.mkdir(parents=True)
    # Away from the repository, where the agent could read how it is scored
    with tempfile.TemporaryDirectory() as tmp:
        work, home = Path(tmp) / "project", Path(tmp) / "home"
        home.mkdir()
        truth = TASKS[task]["make"](work, seed)
        if condition == "with":
            install_skills(work)
        start = time.time()
        with open(dest / "log.jsonl", "w", encoding="utf-8") as log:
            try:
                subprocess.run(command(TASKS[task]["prompt"], model, max_usd), cwd=work, env=environment(home),
                               stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
            except subprocess.TimeoutExpired:
                print(f"  stopped after {timeout / 60:.0f} minutes")
        minutes = (time.time() - start) / 60
        checks = TASKS[task]["score"](work, truth)
        if (work / "results").is_dir():
            shutil.copytree(work / "results", dest / "results")
        remove_key(dest)
    # In the log of the job too, where it can be read without downloading the files
    for name, check in checks.items():
        print(f"  {'passed' if check['passed'] else 'FAILED'}  {name}: {check['detail']}", flush=True)
    (dest / "checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    remove_key(dest)
    return {"task": task, "condition": condition, "seed": seed, "model": model,
            "score": round(sum(c["passed"] for c in checks.values()) / len(checks), 3),
            **read_log(dest / "log.jsonl"), "minutes": round(minutes, 1)}


def read_rows(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def summarize(rows):
    """Mean by task and condition. Runs that saw the repository are left out, and counted."""
    seen = [r for r in rows if str(r["saw_repository"]) == "True"]
    lines = ["| Task | Skills | Runs | Mean score | Lowest | Used a script of the skills | Mean cost (USD) |",
             "|---|---|---|---|---|---|---|"]
    for task in sorted({r["task"] for r in rows}):
        for condition in CONDITIONS:
            group = [r for r in rows if (r["task"], r["condition"]) == (task, condition) and r not in seen]
            if not group:
                continue
            scores = [float(r["score"]) for r in group]
            costs = [float(r["cost_usd"]) for r in group if r["cost_usd"] not in (None, "")]
            used = sum(str(r["used_skill_script"]) == "True" for r in group)
            cost = f"{sum(costs) / len(costs):.2f}" if costs else "unknown"
            lines.append(f"| {task} | {condition} | {len(group)} | {sum(scores) / len(scores):.2f} | {min(scores):.2f} "
                         f"| {used} | {cost} |")
    if seen:
        lines.append(f"\nLeft out because the agent read this repository: {len(seen)}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--max-usd", type=float, required=True, help="most that one run may cost")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tasks", nargs="+", choices=list(TASKS), default=list(HARD),
                    help="default: the hard ones")
    ap.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 5],
                    help="in these, elevation has no effect by chance either")
    ap.add_argument("--timeout-minutes", type=float, default=40)
    ap.add_argument("--execute", action="store_true", help="call the model")
    a = ap.parse_args()

    out = a.out.resolve()
    if out == ROOT / "benchmark/simulated":
        ap.error("--out must be another folder")
    table = out / "results.csv"
    rows = read_rows(table)
    done = {(r["task"], r["condition"], int(r["seed"])) for r in rows}
    runs = [r for r in plan(a.tasks, a.seeds) if r not in done]
    print(f"{len(runs)} runs, at most {len(runs) * a.max_usd:.2f} USD")
    for run in runs:
        print("  task {}, {} skills, seed {}".format(*run))
    if not a.execute:
        print("Nothing was run. Add --execute to call the model.")
        return
    if not sign_in():
        sys.exit("Set CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY")
    print(f"Signing in with {next(iter(sign_in()))}")
    for run in runs:
        print("Running: task {}, {} skills, seed {}".format(*run), flush=True)
        row = run_one(*run, a.model, a.max_usd, out, a.timeout_minutes * 60)
        if not row["finished"] and not row["tool_calls"]:        # no key, no credit, wrong model
            sys.exit(f"The agent did not work: see {out}/{run[0]}-{run[1]}-{run[2]}/log.jsonl, then delete that folder")
        rows.append(row)
        with open(table, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    print(summarize(rows))


if __name__ == "__main__":
    main()
