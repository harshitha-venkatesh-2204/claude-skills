<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Eval compare

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that compares two eval runs on the same items and says whether the gap between them is real or within the noise.

## Overview

Two runs of an eval differ on some items by chance, so a gain of a few points on a few hundred items can be noise. The average hides how many items changed and in which direction. This skill gives Claude a script that pairs the items by id and reports:

- the two scores and the difference, with a 95% paired bootstrap interval
- a p-value: an exact McNemar test for pass/fail scores, a sign-flip permutation test for other scores
- the items that went from fail to pass and from pass to fail
- the smallest gap the eval can detect, and how many items would settle the gap it saw

Claude then explains the result in plain words and reads the items that changed. The verdict is one of four: the candidate is ahead, the candidate is behind, no clear difference, or borderline.

The method follows [Adding Error Bars to Evals](https://arxiv.org/abs/2411.00640) (Miller, 2024): pair the items, report an interval, and resample related items together. Because intervals based on the normal approximation are too narrow on small evals ([Bowyer, Aitchison and Ivanova, 2025](https://arxiv.org/abs/2503.01747)), the script uses a bootstrap interval with exact or permutation tests.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/eval_compare.py` | The comparison. Python standard library only |
| `example/input-baseline.csv` | An invented 200-item pass/fail eval, before a prompt change |
| `example/input-candidate.csv` | The same items after the change |
| `example/output-report.md` | What the script printed for those two files |
| `example/output-reply.md` | The answer Claude wrote after following the skill on them |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/eval-compare` for all projects, or to `.claude/skills/eval-compare` inside one project.
- Claude apps: zip the folder so that `eval-compare/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are the results of prompt v1 and v2 on our eval. Is v2 really better?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/eval_compare.py --baseline example/input-baseline.csv --candidate example/input-candidate.csv
```

| Option | Use |
| --- | --- |
| `--table results.csv --baseline-col v1 --candidate-col v2` | One file with a column for each run |
| `--id` | The id column, when it is not called `id` and is not the first column |
| `--score` | The score column, when a file has more than one column of numbers |
| `--cluster passage` | A column that groups related items. The interval and the test then resample whole groups |
| `--resamples`, `--seed` | Bootstrap and permutation resamples (default 10,000) and the random seed (default 2026) |
| `--json` | Print the result as JSON |

Files can be CSV or JSON lines. Scores can be 0/1, true/false, pass/fail or any number. Items scored more than once in a run are averaged.

## Results

On the example, the candidate scores 4 points higher and the script still finds no clear difference:

| | Baseline | Candidate | Difference |
| --- | --- | --- | --- |
| Pass rate | 72.0% | 76.0% | +4.0 points |
| 95% interval for the difference | | | -1.0 to +9.0 points |

17 items went from fail to pass and 9 from pass to fail (p = 0.169, exact McNemar test). On 200 items, the smallest gap this eval would catch 8 times in 10 is about 7.1 points, and settling a 4-point gap would take about 630 items. The full report is in [example/output-report.md](example/output-report.md), and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked against scipy. Its McNemar p-values match scipy's exact binomial test in seven cases. On 150 invented judge scores, its p-value and interval come within 0.003 of a paired t-test's. Grouping related items gives a wider interval than treating them as independent, as it should.

## Notes

- It tells whether a gap is larger than this eval's noise. It doesn't tell whether the grader is right, whether the items look like real use, or whether the gap matters.
- It compares two runs per call. For more, compare each pair and correct for the number of comparisons.
- With fewer than about 30 items or groups, every number is rough, and the report says so.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
