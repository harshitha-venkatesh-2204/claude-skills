<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Label suspects

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that finds eval items whose answer key is probably wrong, using the graded results of several models on the same items.

## Overview

A wrong answer key marks the right answer as a failure, so it punishes the models that know the answer. When several different models have answered the same items, a wrong key leaves marks in the results. This skill gives Claude a script that looks for four of them:

- most models agree on an answer that is not the key
- the models that do better on the rest of the eval fail this item more often
- no model passes the item
- the same answer was graded pass for one model and fail for another

The script lists the flagged items in three bands, most suspicious first. Claude then reads each flagged item and says whether the key, the question or the grader is at fault, or whether the models share a mistake. For every proposed fix, the script can regrade the items from the models' answers and show how each model's score would change.

The split follows [Fantastic Bugs and Where to Find Them in AI Benchmarks](https://arxiv.org/abs/2511.16842) (NeurIPS 2025), which flags items from response patterns and has an LLM review them so experts only check its reasoning. This skill is written from scratch and copies no code. A December 2026 preprint by Yue and Vance ([arXiv:2612.02380](https://arxiv.org/abs/2612.02380)) checked the 69 MMLU questions where 12 models all chose the same answer against the key, and confirmed wrong keys in 63 of them. Unanimity alone would have missed most of the errors an earlier expert review had found, so this script uses a majority and the response pattern instead of waiting for every model to agree. [Auditing LLM Benchmarks with Item Response Theory](https://arxiv.org/abs/2605.30504) (Land and Bikel, 2026) reports 95% precision for its top 200 flags across 114 models.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/label_suspects.py` | The checks and the regrade. Python standard library only |
| `example/input-results.csv` | Answers and grades of eight invented models on an invented 30-question quiz |
| `example/input-items.csv` | The quiz: question, options A to D, and the key |
| `example/output-report.md` | What the script printed for it |
| `example/output-rescore.md` | The same run with the proposed fixes regraded |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/label-suspects` for all projects, or to `.claude/skills/label-suspects` inside one project.
- Claude apps: zip the folder so that `label-suspects/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Eight models ran our quiz eval and the strong ones keep failing a few questions. Can you check whether the answer key is wrong?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/label_suspects.py --table example/input-results.csv --items example/input-items.csv
```

| Option | Use |
| --- | --- |
| `--table results.csv` | One table with a row per item per model |
| `a.csv b.csv c.csv` | One file per model instead, each named after its file |
| `--items items.csv` | The key and the question for each item. Columns named A to D are shown as option text |
| `--id`, `--model-col`, `--answer`, `--score` | Column names in the results, when the usual names are not used |
| `--key`, `--question` | Column names in the items file |
| `--threshold 0.5` | Count a numeric score of 0.5 or more as a pass |
| `--rescore q04=C` | Regrade an item against a proposed key and show the new model scores. Repeat for several |
| `--json` | Print the result as JSON |

Files can be CSV or JSON lines. Grades can be 0/1, true/false or pass/fail.

## Results

The example quiz has six items set up by hand: three wrong keys, one grading slip, one question with two defensible answers, and one right key that most models get wrong. The script flagged 8 of the 30 items:

| Band | Items |
| --- | --- |
| Review first | q13, q04, q09, q22, q27 |
| Review | q18 |
| Worth a look | q25, q21 |

After reading them, Claude found the three wrong keys (q04, q09, q13), the grading slip (q27) and the ambiguous question (q22), and kept the right keys on q18, q21 and q25. With the fixes regraded, the two best models rise from 25 to 28 of 30, and the one model that had picked two of the wrong keys drops from 20 to 19. The report is in [example/output-report.md](example/output-report.md), the regrade in [example/output-rescore.md](example/output-rescore.md) and the answer in [example/output-reply.md](example/output-reply.md).

The script was also run on 200 simulated evals, each with 60 items, 10 models and 4 wrong keys. 714 of the 800 wrong keys (89.2%) landed in the top two bands, against 185 of the 11,200 right keys (1.7%). With grades only and no answers, 64% of wrong keys showed up in some band, against 6.2% of right keys. Its correlation matches Python's `statistics.correlation`, its regrade matches a count done by hand from the example, and 60,000 result rows took 0.3 seconds.

## Notes

- It never decides that a key is wrong. Models can share a misconception, so every flag needs reading, and items without a flag are not checked.
- An item where half the models agree on another answer but the stronger models pass it is left out unless three quarters agree. That pattern usually means a hard item with a tempting wrong option.
- Answers are compared as text after a light cleanup, so "4" and "4.00" count as different answers.
- It needs at least three different models. Several runs of one model share its mistakes.
- The example data is invented. The reply links a source for the two facts it checked.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
