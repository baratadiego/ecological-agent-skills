# Do the skills help? A test with known answers

An agent (Claude Code) solves the same analyses with and without the skills. The data are simulated, so the true
answer is known and code gives the score. Nobody grades by hand.

## Results

| Date | Tasks | Model | Runs | Without skills | With skills |
|---|---|---|---|---|---|
| 2026-12-31 | `sdm`, `occupancy` | Claude Opus | 1 per task and condition | 1.00 in both | 1.00 in both, at 1.6 to 2.2 times the cost |
| 2027-01-01 | `sdm_bias`, `sdm_future`, `occupancy_detection` | Claude Opus | 1 per task and condition | 1.00 in all | 1.00 in all, at 1.2 to 2.7 times the cost |

**The skills did not improve the score.** The model avoided every trap by itself, so there is no evidence that the
skills make this model more correct. They cost more. In both SDM tasks of the second run, the agent read the skills and
then wrote its own code. One run per task cannot exclude a small difference, and other models were not tested.

## Tasks

| Task | What the agent gets | What is checked |
|---|---|---|
| `sdm` | Unchecked records of a plant, four rasters (two nearly identical, one without effect) | Files delivered, bad records removed, most important predictor, spatial validation, map close to the truth, reported AUC close to the AUC with new records, area correct for the map delivered |
| `occupancy` | Detections of a bird at 600 sites with missing visits, two site covariates (one without effect), wind | Files delivered, naive occupancy, occupancy corrected for detection, detection, effect of forest, covariates supported, sites ranked as in the truth |

In the hard tasks the data hold a trap that the prompt does not name. Everything needed to avoid it is there.

| Hard task | Trap | What is checked |
|---|---|---|
| `sdm_bias` | People collect near farmland, which does not affect the species. The records of all other species show where people go | Files delivered, most important predictor, map close to the truth, also where few people go |
| `sdm_future` | Part of the future climate is hotter than anything observed | Files delivered, both maps close to the truth, novel climate flagged as unreliable and the rest not, areas correct for the maps |
| `occupancy_detection` | Forest makes the bird more frequent and harder to detect, so both effects nearly cancel out | As in `occupancy`, without detection |

For each hard task, a careless analysis failed and a careful one passed, in seeds 1, 2 and 5. The tasks and limits
were set that way, before any model tried them, and must not change after seeing what a model does.

The score is the share of the checks that pass. The prompts name the files to deliver but give no hint on method.

## Run

```bash
# Shows the plan and the most it can use. Calls nothing.
python benchmark/simulated/run.py --model MODEL --max-usd 3 --out ~/skills-benchmark

# Calls the model. Start with one seed (6 runs) to see how much it uses.
export CLAUDE_CODE_OAUTH_TOKEN=...   # Claude subscription: run `claude setup-token` to get it
# or export ANTHROPIC_API_KEY=...    # paid by use
python benchmark/simulated/run.py --model MODEL --max-usd 3 --out ~/skills-benchmark --seeds 1 --execute
```

It needs Claude Code (`claude`), Node.js, and the R and Python packages in `environment.yaml` on the PATH. With a
subscription, the USD values are what the same use would cost at API prices, not a bill. If usage credits are turned on
in your Claude settings, use beyond the plan can be charged. The limit per run is checked between steps of the agent,
so a run can pass it by a little.

Without `--tasks`, it runs the hard ones. `results.csv` has one row per run. Each run also keeps `checks.json`, the files delivered and `log.jsonl`.

### On GitHub

The workflow **Benchmark (by hand)** does the same on a GitHub machine, with every package installed. It never
starts by itself.

1. In Settings > Secrets and variables > Actions, add the secret `CLAUDE_CODE_OAUTH_TOKEN`, with
   the token that `claude setup-token` prints. Without a subscription, add `ANTHROPIC_API_KEY`, from a key with a low
   spending limit. Delete the secret afterwards: the agent runs commands with it within reach.
2. In Actions > Benchmark, choose Run workflow and give the model. The default is one seed of the
   hard tasks: 6 runs of at most 3 USD.
3. The summary shows the table. The files are attached to the run, with the token removed. In a public repository,
   anyone signed in to GitHub can download them.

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
