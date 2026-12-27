<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Winner luck

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out what the best of many prompts would score on new questions, after it was picked by its score on the same ones.

## Overview

Try 30 prompts on the same 100 questions, keep the best one, and its score is too high. The best of 30 is partly the luckiest of 30. When all 30 are equally good, the winner still comes out 6.4 points above its real score on average, and on new questions those points are gone.

Prompt optimizers and agents that improve their own skills make this choice over and over. [A study of such loops](https://arxiv.org/pdf/2610.09239) let one optimizer pick with 16 questions, and it reported a gain of 18.8 points on a task where the real gain was 1.2. Leaderboards have the problem too: in [a simulation based on one of them](https://icml.cc/virtual/2026/80012), the model on top was really the best in 58% of cases at most.

This skill gives Claude a script that plays the contest again. It splits the questions into two random halves, picks the winner on one half, and scores it on the other, which had no say in the pick. It does that 2,000 times, and the average is the score to expect on new questions. The same halves show how far luck alone moves the scores, and that answers three more questions:

- What score is safe to claim?
- Is the winner really better than the version you started from, given how many were tried?
- Which variants are still in the race? The cheapest or shortest of those is as good a choice as the winner.

Picking on one half and scoring on the other is also the idea of [a December 2026 paper on code agents that improve themselves](https://arxivsignals.io/papers/2612.35155), and the list of variants that could still be the best is a known method that the leaderboard paper uses as well. The script is written from scratch and copies no code.

Three neighbours do related things. [held](https://github.com/Balanov/held) checks a winner on questions that were kept apart from the start. [evalstats](https://github.com/ianarawjo/evalstats) runs statistical tests between prompts or models. [llm-pipeline-selection](https://github.com/juniorcharlie/llm-pipeline-selection) is the code of a paper on the same problem, which corrects the score with a formula. Its published results are used as a test below.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/winner_luck.py` | The check. Python standard library only |
| `example/input-results.csv` | An invented contest: 24 prompts on the same 150 questions, pass or fail |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/winner-luck` for all projects, or to `.claude/skills/winner-luck` inside one project.
- Claude apps: zip the folder so that `winner-luck/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "I tried 24 prompts on our test and p14 came out on top with 80%. Can I report that?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/winner_luck.py results.csv --baseline p01 > report.md
```

To see the report for the example, run `python ../scripts/winner_luck.py input-results.csv --baseline p01` inside `example`.

| Option | Use |
| --- | --- |
| `--baseline p01` | The version you started from, to check whether the winner beats it |
| `--bred` | The variants were written from the results of earlier ones on these questions |
| `--variants a,b,c` | Which columns or names to use as variants. The default is all of them |
| `--group document` | A column that says which questions belong together, so that they stay in the same half |
| `--id`, `--variant`, `--score` | Name the columns when they aren't found by name |

The file can have one row per question and one column per variant, or one row per result. CSV and JSON lines both work, and so does any score where higher is better.

## Results

In the example the real scores are known, because they were set when the file was made.

| Measure | Result |
| --- | --- |
| The winner's score on the 150 questions | 80.0% |
| What the script expects on new questions | About 75%, and at least 71% |
| Its real score | 76.5% |
| Its lead over the first prompt | 7.3 points here, about 2 expected, 1.1 in reality |
| Is it better than the first prompt? | Not shown. Luck alone gives a lead like this in about 1 of 5 contests |
| Still in the race | All 24, and the one that is really best came 15th here |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical case, picked because it sits in the middle of 200 contests made the same way.

The script was also checked on 45,000 contests from 45 settings where the winner's real score is known. 37 of the settings are plain contests, and 20 of those use real results: the authors of llm-pipeline-selection published pass or fail for more than 100 prompts on 600 questions from public tests. The script got 20 or 100 of the prompts and 50 to 200 of the questions, and the questions it didn't get showed how good the winner really was.

| Contest | Luck in the winner's score | Left after the check |
| --- | --- | --- |
| 30 equally good prompts, 100 questions, simulated | 6.4 points | -0.1 |
| 100 equally good prompts, 50 questions, simulated | 10.9 points | -0.1 |
| 30 prompts with real differences, 100 questions, simulated | 3.3 points | -1.2 |
| 30 prompts, one of them 12 points better, 100 questions, simulated | 1.2 points | -2.9 |
| 100 real prompts on AG News, 100 questions | 3.6 points | -0.1 |
| 100 real prompts on SST-2, 100 questions, first model | 2.7 points | -0.3 |
| 100 real prompts on SST-2, 100 questions, second model | 3.1 points | -0.6 |
| 100 real prompts on Subj, 100 questions | 5.9 points | -0.6 |

Over the 37 plain settings the winner's score was 4.0 points too high on average, and 0.5 points were left. A minus means that the estimate is on the careful side. The other answers held up as well:

- The safe claim was true in 92.9% to 99.9% of the contests.
- The variant that is really best stayed in the race in 95.8% or more.
- A winner that isn't better than the starting version was called better in 4.2% at most.

100 variants on 2,000 questions take less than a second.

## Notes

- **Prompts bred from each other are another case.** When each version is written after looking at how the last one did on the same questions, playing the contest again takes out only part of the luck. In simulated loops 2.3 to 4.1 points stayed in, and a version that isn't better was called better in up to 33.7% of the runs. `--bred` gives a limit in place of the estimate and no verdict. The report raises the question by itself when scores climb from version to version, but that caught only 28% to 97% of the loops, so it is better to ask.
- Tries that aren't in the file add luck that the script can't see.
- Questions that belong together, such as several about one document, need `--group`. In a simulated test without it, 28.0% of winners that aren't better were called better. With it, 3.3% were.
- The estimate leans low when one variant is far ahead of the rest and there are few questions, because half of the questions don't always find it.
- It is an estimate. With 100 questions it was typically off by about 4 points, up or down. New questions beat it.
- New questions means more of the same kind. A prompt can still fail on another kind.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
