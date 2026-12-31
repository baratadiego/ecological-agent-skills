# Do the skills help? A test with known answers

An agent (Claude Code) solves the same two analyses with and without the skills. The data are simulated, so the true
answer is known and code gives the score. Nobody grades by hand.

**Status:** ready to run, no result yet.

| Task | What the agent gets | What is checked |
|---|---|---|
| `sdm` | Unchecked records of a plant, four rasters (two nearly identical, one without effect) | Files delivered, bad records removed, most important predictor, spatial validation, map close to the truth, reported AUC close to the AUC with new records, area correct for the map delivered |
| `occupancy` | Detections of a bird at 600 sites with missing visits, two site covariates (one without effect), wind | Files delivered, naive occupancy, occupancy corrected for detection, detection, effect of forest, covariates supported, sites ranked as in the truth |

The score is the share of the checks that pass. The prompts name the files to deliver but give no hint on method.

## Run

```bash
# Shows the plan and the most it can cost. Calls nothing.
python benchmark/simulated/run.py --model MODEL --max-usd 3 --out ~/skills-benchmark

# Calls the model, and costs money. Start with one seed (4 runs) to see the real cost.
export ANTHROPIC_API_KEY=...
python benchmark/simulated/run.py --model MODEL --max-usd 3 --out ~/skills-benchmark --seeds 1 --execute
```

It needs Claude Code (`claude`), Node.js, and the R and Python packages in `environment.yaml` on the PATH. The limit
per run is checked between steps of the agent, so a run can pass it by a little.

`results.csv` has one row per run. Each run also keeps `checks.json`, the files delivered and `log.jsonl`.

## What makes the comparison fair

- Both conditions get the same prompt, data, model, tools and computer. Only the skills and one line in `CLAUDE.md` differ.
- The agent works in an empty folder, with none of the settings, skills or memories of the person who runs it, and
  with no web tools.
- The truth is not written to disk. A run in which the agent opened this repository is left out and counted.
- `used_skill_script` tells whether a script of the skills was used. It does not count for the score.

## Limits

- With three seeds per condition, only a large difference means something. Report every run, also when the skills do
  not help.
- The tasks are simulated and well behaved. They do not show how an agent does with messy field data.
- The checks were written by the author of the skills. Spatial validation is one of them, and the skills ask for it.
- `tests/python/test_benchmark_simulated.py` shows that right answers get full marks and that each kind of error is caught.
