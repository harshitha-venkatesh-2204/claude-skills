<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Noise floor

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that measures how much an eval score moves when nothing changes, so that a change can be judged against the eval's own noise.

## Overview

Rerun an eval with nothing changed and the score still moves. The model samples a different answer, or the judge grades the same answer differently. A gain smaller than that movement shows nothing about the change. This skill gives Claude a script that lines up two or more reruns item by item and reports:

- each run's score, and the gap that reruns alone can open between two runs, with 1 to 10 runs averaged per side
- the items that changed between runs, and how often two runs disagree on an item
- pass@k and pass^k for pass/fail scores
- whether one run is unlike the others, from a test that shuffles each item's scores across the runs. It is meant to catch a run hit by an outage, or by a model that changed behind the same name
- how much of the spread between items is stable, and the most that more runs per item can narrow the interval around the score

Claude then explains the numbers in plain words and reads the items that flip.

[On Randomness in Agentic Evals](https://arxiv.org/abs/2602.07150) (Bjarnason, Silva and Monperrus, 2026) found pass@1 from a single run on SWE-bench Verified moving by 2.2 to 6.0 points depending on which run was picked. [How Much Can Repeated Running Buy?](https://arxiv.org/abs/2606.00920) (Zhou et al., 2026) found that on their code benchmark, more runs per problem could narrow the interval by at most 14 to 23%, and that 2 or 3 runs are enough to measure the noise. The script reports the same limit for any data it is given. pass^k comes from [tau-bench](https://arxiv.org/abs/2406.12045) (Yao et al., 2024).

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/noise_floor.py` | The measurement. Python standard library only |
| `example/input-runs.csv` | An invented 200-item pass/fail eval, run five times with nothing changed |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/noise-floor` for all projects, or to `.claude/skills/noise-floor` inside one project.
- Claude apps: zip the folder so that `noise-floor/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "I ran our eval five times without changing anything. How much does it move, and which items are flaky?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/noise_floor.py --table example/input-runs.csv
```

| Option | Use |
| --- | --- |
| `run1.csv run2.csv run3.csv` | One file per run. Each run is named after its file |
| `--table results.csv --run-col run` | One table with a row per item per run. A column called run, trial, epoch, seed, attempt or repeat is found without the option |
| `--table results.csv --run-cols r1,r2,r3` | One table with a column per run. Without the option, every column of numbers except the id is read as a run |
| `--id`, `--score` | The id column and the score column, when the script can't tell which they are |
| `--threshold 4` | Count a score of 4 or more as a pass |
| `--drop-run NAME` | Leave a run out, such as one that hit an outage |
| `--resamples`, `--seed` | Shuffles for the run test (default 10,000) and the random seed (default 2026) |
| `--json` | Print the result as JSON |

Files can be CSV or JSON lines. Scores can be 0/1, true/false, pass/fail or any number.

## Results

On the example, five runs of one unchanged setup score between 69.0% and 74.0%:

| | |
| --- | --- |
| Mean pass rate | 72.0% |
| Gap reruns alone can open between two single runs (95%) | 4.2 points |
| The same gap with 3 runs averaged per side | 2.4 points |
| Items that changed at least once | 36 of 200 |
| Items two runs disagree on, on average | 9.1% |
| pass^5, items passed in all five runs | 63.0% |

The run test finds no run that stands out (p = 0.182). The reliability of a single run (ICC) is 0.78, so averaging more runs per item can narrow the interval around the score by at most 12%. The full report is in [example/output-report.md](example/output-report.md), and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked against independent calculations. Its pass@k and pass^k match a brute force average over every subset of runs, and its ICC gives the published .17 for the Shrout and Fleiss (1979) example. On simulated reruns with nothing changed, the run test raised a false alarm in 18 of 400 data sets with pass/fail scores and 12 of 200 with judge scores, and it caught a run where 15 items failed together (p below 0.01). On simulated data, 4.7% of the gaps between two new single runs fell outside the 95% gap. 5,000 items run ten times took about 3 seconds.

## Notes

- It measures how much one setup moves when rerun on these items. It doesn't tell whether the grader is right, or whether two different setups differ. [eval-compare](../eval-compare) compares two setups item by item.
- The gap table assumes the other setup is about as noisy as this one.
- The number of items that changed grows with the number of runs. Compare evals by how often two runs disagree.
- Reruns served from a response cache replay the same answers and show no noise.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
