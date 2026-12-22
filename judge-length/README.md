<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Judge length

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks whether an LLM judge's pairwise verdicts follow answer length.

## Overview

LLM judges tend to prefer the longer of two answers. In one 2026 study, the longer summary won about 74% of the decided pairs for every judge tested ([Disentangling and Mitigating Biases in LLM-as-a-Judge Evaluation of Summaries](https://arxiv.org/pdf/2611.37292)). Longer answers are sometimes better, so the useful questions are whether the judge rewards length more than people do, and how much of a win rate is length.

This skill gives Claude a script that:

- counts how often the judge picked the longer answer, overall and by how much longer it was
- compares that with human verdicts on the same pairs, when the file has them, and tests which way the disagreements go
- estimates each comparison's win rate at equal length, from a logistic fit on the length ratio
- lists the typical length of each answer and how often it was the longer one

Claude then explains the result and reads the pairs where the judge and the people disagreed, when the texts are available.

The win rate at equal length follows [Length-Controlled AlpacaEval](https://arxiv.org/abs/2404.04475) (Dubois et al., 2024), simplified to one fit per pair of answers on the log length ratio. Comparing the judge's taste for length with human verdicts follows [Verbosity Bias in Preference Labeling by Large Language Models](https://arxiv.org/abs/2310.10076) (Saito et al., 2023). The script copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/judge_length.py` | The check. Python standard library only |
| `example/input-verdicts.csv` | 200 invented judgments comparing two versions of a support answer writer, 120 of them also judged by people |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/judge-length` for all projects, or to `.claude/skills/judge-length` inside one project.
- Claude apps: zip the folder so that `judge-length/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are our judge's verdicts with the length of each answer, and what our raters picked for some of them. Is the judge just rewarding longer answers?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/judge_length.py example/input-verdicts.csv
```

| Option | Use |
| --- | --- |
| `--item`, `--first`, `--second`, `--verdict` | Name the columns when they aren't found by name |
| `--first-length`, `--second-length` | Columns with each answer's length, in words or tokens |
| `--first-text`, `--second-text` | Columns with each answer's text, when there are no lengths |
| `--chars` | Count characters instead of words in the texts |
| `--human` | Column with a human verdict on the same pair. A column named human_winner is found by itself |
| `--resamples`, `--seed` | Bootstrap resamples (default 2,000) and the random seed (default 2026) |
| `--json` | Print the result as JSON |

Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. Files can be CSV or JSON lines, and arena style exports with model_a, model_b, response_a, response_b and winner work as they are.

## Results

The example data were made so that thorough writes about twice as much as brief and is only a little better, and the judge rewards length far more than the people do.

| Measure | Result |
| --- | --- |
| Judge picked the longer answer | 138 of 186 verdicts (74.2%, 95% interval 68.3% to 80.1%) |
| Longer answer picked, on the 102 pairs both judged | 56.9% by the people, 76.5% by the judge |
| Disagreements with the people | The judge took the longer answer in 24 of 28 (p < 0.001) |
| thorough's win rate as judged | 72.2% |
| thorough's win rate at equal length | 53.9% (95% interval 41.5% to 66.0%) |
| Median length | thorough 121 words, brief 53 |

At equal length the data were made to give thorough 53.6% of the verdicts, and the script estimates 53.9%. The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on simulated evals. The fit recovered a known intercept and slope from 40,000 points, and its interval for the win rate at equal length covered the true value in 283 of 300 runs (94.3%). With no taste for length, the interval for the longer answer's win rate covered 50% in 285 of 300 (95.0%). When the judge and the people shared the same taste, the comparison with the people raised a false alarm in 16 of 300 (5.3%). A judge that picks the longer answer 8.5 points more often than people was caught in 41.3% of evals with 100 pairs judged by people and 91.3% with 300. Across 60 files made with the example's settings, the estimate at equal length averaged 53.5%, and its interval covered the planted value in 58. Its counts match a hand count on a small file, and 20,000 judgments took about 2 seconds.

## Notes

- Equal length removes any real value the extra length added, along with the judge's taste for it, so read it as a bound rather than the true gap.
- Without human verdicts, the check can't tell a taste for length apart from longer answers simply being better.
- When the longer answer was mostly shown first, a lean toward one position looks like a lean toward length. Judging each pair in both orders separates the two.
- Length is a count of words or tokens. The script can't tell whether the extra words add anything.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
