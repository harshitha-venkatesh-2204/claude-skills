<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Slice check

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks which groups of eval items really fail more often and which only look that way.

## Overview

Break eval results down by topic, language, length and source, and some group will always look worse than the rest. Compare twenty groups and the worst one is partly bad luck, so the usual next step, reporting the weakest category, often reports noise.

This skill gives Claude a script that:

- splits the items by every value of every descriptive column, with numeric columns cut into quarters
- compares each group's error rate with the rest of the items
- shuffles the pass/fail column thousands of times to see how big the biggest gap gets by chance when this many groups are compared
- reports the groups that hold up, the groups that would pass a test on their own but not after that check, and the gap a typical group needs

Claude then explains the result and reads the failures in the groups that hold up.

The check is a max-statistic permutation test (Westfall and Young, 1993). The problem it answers is set out in [Measurement Under Selection: Decoy-Calibrated Failure Audits for Language Models](https://arxiv.org/abs/2606.09046) (2026): when an audit tests many candidate explanations, the largest gap can come from chance alone. That paper calibrates each descriptor with shuffled copies it calls decoys. This script uses the same shuffling idea with one simpler test across all the groups, and copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/slice_check.py` | The check. Python standard library only |
| `example/input-results.csv` | 240 invented answers from a question answering assistant for support documentation |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/slice-check` for all projects, or to `.claude/skills/slice-check` inside one project.
- Claude apps: zip the folder so that `slice-check/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are our eval results with topic, language and source for each question. Where does the assistant really fail more often?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/slice_check.py example/input-results.csv
```

| Option | Use |
| --- | --- |
| `--outcome passed` | The pass/fail column, when it isn't named passed, correct, score, error or similar |
| `--ones-are-errors` | 1 in the outcome column marks an error. A column named like error or failed is read this way anyway |
| `--threshold 0.5` | Count a numeric score of 0.5 or more as a pass |
| `--columns topic,language` | Only group by these columns. By default every column except the outcome and ids is used |
| `--resamples`, `--seed` | Shuffles (default 5,000) and the random seed (default 2026) |
| `--json` | Print the result as JSON |

Files can be CSV or JSON lines.

## Results

The example data were made so that questions needing a table and long questions really fail more often, and nothing else matters. Of the 19 groups tested:

| Group | Gap | p alone | p after the check | Reading |
| --- | --- | --- | --- | --- |
| needs_table = yes | +23.7 points | below 0.001 | 0.001 | Holds up |
| source = faq | +15.4 points | 0.021 | 0.240 | Passes alone only |
| source = manual | -13.8 points | 0.046 | 0.535 | Passes alone only |
| question_words, top quarter | +10.1 points | 0.163 | 0.881 | Real here, but too small to see in 240 items |

So the check kept the real table effect and stopped the two source groups, which a test of each group on its own would have reported. It also shows a limit: the effect of long questions is real but doesn't clear the line in 240 items. The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on simulated evals of 200 items and five columns. With no real effect anywhere, some group held up in 17 of 300 evals (5.7%), while some group passed a test on its own in 165 of 300 (55%). A real 20-point gap on a quarter of the items held up in 34% of evals with 200 items and 77% with 400. Its gaps match a direct calculation from the CSV, and 5,000 items with 8 columns took 0.7 seconds.

## Notes

- Holding up means the gap is unlikely to be luck in these results. It doesn't say why, and a fresh set of items is the real test.
- It tests one column at a time. A combination, such as long questions in German, needs its own column.
- It treats items as independent, so many items from the same document can make a group look more certain than it is.
- Two groups that hold up and share most of their items are flagged, because one may be standing in for the other.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
