<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Judge swap

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks an LLM judge for position bias, from pairwise verdicts given in both orders.

## Overview

When an LLM judge compares two answers, the order it reads them in can change its verdict. How much varies a lot. One 2026 study found position bias negligible for every judge it tested ([Judging the Judges: A Systematic Evaluation of Bias Mitigation Strategies](https://arxiv.org/abs/2604.23178)), while another found that swapping the two answers flipped most verdicts on hard tasks ([All Verdicts are Not Equal](https://aclanthology.org/2026.aacl-long.207.pdf), AACL 2026). So it has to be measured on your own judge and data.

This skill gives Claude a script that:

- matches every comparison with the same comparison in the swapped order
- counts how often the winner held, followed the order, or turned into a tie
- tests whether the flips lean toward the answer shown first or second
- compares swaps with plain reruns of the same order, when the file has them, to separate the order from ordinary noise
- shows each win rate over both orders and in each order, so it's clear whether the order decided the winner

Claude then explains the result and reads the pairs that flipped, when their text is available.

The swap test comes from [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685) (Zheng et al., 2023). Position consistency and repetition stability follow [Judging the Judges: A Systematic Study of Position Bias in LLM-as-a-Judge](https://arxiv.org/abs/2406.07791) (Shi et al.). Splitting the changes into rerun noise and the order follows All Verdicts are Not Equal (Kumar et al., 2026). The script copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/judge_swap.py` | The check. Python standard library only |
| `example/input-verdicts.csv` | 380 invented verdicts comparing two versions of a prompt on 160 meetings |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/judge-swap` for all projects, or to `.claude/skills/judge-swap` inside one project.
- Claude apps: zip the folder so that `judge-swap/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are our judge's verdicts, each pair judged in both orders. Does the judge favor whichever answer it reads first?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/judge_swap.py example/input-verdicts.csv --by meeting_type
```

| Option | Use |
| --- | --- |
| `--item`, `--first`, `--second`, `--verdict` | Name the columns when they aren't found by name |
| `--run` | The column that numbers repeated judgments of the same order. A column named run is found by itself |
| `--by meeting_type` | Flip rates for each value of a column |
| `--pairs-out pairs.csv` | One row per pair, with both verdicts and what happened |
| `--resamples`, `--seed` | Bootstrap resamples (default 2,000) and the random seed (default 2026) |
| `--json` | Print the result as JSON |

Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. Files can be CSV or JSON lines.

## Results

The example data were made so that prompt-v2 is a little better and the judge leans toward whichever answer it reads first.

| Measure | Result |
| --- | --- |
| Same winner in both orders | 100 of 160 pairs (62.5%) |
| Winner followed the order | 36 pairs, all toward the answer shown first (p < 0.001) |
| Winning verdicts for the answer shown first | 66.2% (95% interval 62.7% to 69.7%) |
| Verdicts changed by a plain rerun | 10 of 60 (16.7%) |
| Verdicts changed by a swap, same 60 pairs | 25 of 60 (41.7%) |
| prompt-v2 win rate when shown first, and when shown second | 74.1% and 44.1% |
| prompt-v2 win rate over both orders | 59.1% (95% interval 53.3% to 64.8%) |

So the order decided the winner. With prompt-v2 shown first it wins 74.1% of verdicts, and with prompt-v1 shown first, prompt-v1 wins 55.9%. Over both orders, prompt-v2 comes out ahead, as planted. The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on simulated evals of 200 pairs. With no lean, the sign test raised a false alarm in 14 of 300 evals (4.7%), the interval for the share of verdicts going to the answer shown first covered 50% in 281 of 300 (93.7%), and the rerun comparison raised one in 5 of 300 (1.7%). A judge that gives 54.6% of its winning verdicts to the answer shown first was caught in 78.7% of evals with 200 pairs and 98.7% with 500. With a strong lean, the two orders disagreed on the winner in 98 of 100 evals, while counting both orders named the better answer in all 100. Its counts match a hand count on a small file, and 20,000 pairs with 5,000 reruns took about 3 seconds.

## Notes

- Counting both orders removes the head start of being shown first, but close calls the judge settled by position count as a split, so the gap between two answers can look smaller than it is.
- A judge with no lean can still pick the wrong answer. Agreement with human labels is a separate check.
- Pairwise verdicts only, and position only. A preference for longer answers needs its own check.
- When every rerun repeats one order, the rerun numbers are rough, because a judge that leans is noisier in one order than the other.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
