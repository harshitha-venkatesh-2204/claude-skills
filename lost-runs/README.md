<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Lost runs

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out what runs that crashed, timed out or never came back do to an eval score, and whether the same model still wins.

## Overview

Agents run out of time, rate limits hit, sandboxes crash. So an eval often has runs without a proper result, and somebody has to decide how they count. That matters more than it sounds. On the public records of one agent leaderboard, 69 of 75 entries change places depending on whether those runs are dropped or counted as failures, as [a question to its authors](https://github.com/harbor-framework/terminal-bench-2/issues/110) from December 2026 points out.

Neither of the two simple ways is right for all of them. Leaving the lost runs out forgives an agent its own timeouts. Counting them as wrong blames it for a rate limit. Some tools do just that: [the plugin evals of Claude Code](https://code.claude.com/docs/en/plugin-evals) give a run that ended on an API error a score of 0, along with a warning.

This skill gives Claude a script that goes by the reason:

- A run that hit the agent's own limit, on time, turns or tokens, counts as it was graded, or as wrong without a grade.
- A run that the setup took, through a rate limit, a crash or a grader that failed, counts with the chance of being right that other runs point to. Those are the other runs of the same agent on the same question. Where there are none, the script looks at how the other agents do there.
- A row that should be in the file and isn't counts as lost too.

The report puts the three ways next to each other. It says whether the same one wins each time, how sure the difference is, and what the score would be if all runs lost to the setup had been wrong, or all right. It also writes the list of runs to repeat, which is always the better fix.

Bounds of that kind are a known method, and [agent-eval-mutation-lab](https://github.com/YusefSyed/agent-eval-mutation-lab) has them for its own study. The script here is written from scratch and copies no code. Once every run has a result, [eval-compare](../eval-compare) tells whether a gap between two models is real.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/lost_runs.py` | The check. Python standard library only |
| `example/input-runs.csv` | 1,062 invented runs of three agents on 120 small office tasks, with timeouts, rate limits, crashes and missing rows |
| `example/output-report.md` | What the script printed for them |
| `example/rerun.csv` | The runs to repeat |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/lost-runs` for all projects, or to `.claude/skills/lost-runs` inside one project.
- Claude apps: zip the folder so that `lost-runs/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Some of these runs timed out or hit the rate limit. Which agent is really better?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/lost_runs.py runs.csv --base solo --rerun rerun.csv > report.md
```

To see the report for the example, run `python ../scripts/lost_runs.py input-runs.csv --base solo --rerun rerun.csv` inside `example`.

| Option | Use |
| --- | --- |
| `--base solo` | The model in use now. Every other one is compared with it |
| `--rerun rerun.csv` | Where to write the list of runs to repeat |
| `--setup timeout` | Words that mark a run as lost to the setup, when the script counts it another way |
| `--own "exit code"` | Words that mark a run as ended by the model's own doing |
| `--planned 5` | How many runs each question should have, if it isn't what most of them have |
| `--models solo,pair` | Which models to look at, if not all |
| `--group repository` | A column that says which questions belong together |
| `--id`, `--model`, `--result`, `--reason` | Name the columns when they aren't found by name |

The file has one row per run, as CSV or JSON lines, with the question, the model, the result and whatever says how the run ended. Results are right or wrong, or scores from 0 to 1. It takes 10 questions or more.

## Results

In the example the real scores are known, because the agents and the tasks are made up. "Really" is the average over 200,000 tasks made the same way.

| Agent | Left out | As wrong | By reason | Really |
| --- | --- | --- | --- | --- |
| `pair` | 78.4% | 62.8% | 74.4% | 75.5% |
| `planner` | 79.0% | 66.4% | 67.9% | 68.8% |
| `solo` | 69.9% | 65.6% | 66.5% | 67.0% |

Both simple ways put `planner` first. It is a typical case, picked because it sits in the middle of 200 files made the same way. In those files `pair`, the best one, came first 77 times when the lost runs were left out, 9 times when they counted as wrong, and 195 times by reason.

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The 32,803 public trials of the leaderboard above show why the reason matters. They come from [this copy](https://github.com/prime-radiant-inc/terminal-bench-analysis) of 19 December 2026.

- Leaving the lost runs out instead of counting them as wrong adds 6.7 points to a typical entry and 37.2 to the one that gains most.
- A run that hit the time limit and was graded all the same is right 21% of the time. Finished runs of the same entry on the same task are right 51% of the time. So a timeout says something about the agent, and leaving it out hides that.
- Runs lost to crashes are another matter. Counting them as wrong costs one entry 30.9 points.

The script was also checked on files where the real score is known. For 32,000 of them, results of 46 entries of that leaderboard were mixed with the pattern of losses of 14 others.

| 32,000 files with real results | Left out | As wrong | By reason |
| --- | --- | --- | --- |
| How far a score is off, on average | 7.9 points | 9.8 points | 3.0 points |
| How often the best one comes first | 73% | 74% | 87% |

- The range held the real difference in 93.0% to 95.2% of these files, depending on the setting, and in 93.7% to 96.2% of 80,000 files with invented results.
- Take two agents that are equally good. One of them loses 19% of its runs to the setup, more often on hard questions, and hits its limits twice as often as the other. With 100 questions and three runs of each, the simple ways name a clear winner in 60% and 56% of the files. By reason it is 5%, which is what the range allows.

A file with 32,803 runs takes less than a second.

## Notes

- **The estimate assumes that getting lost says nothing about a run, apart from how hard its question is.** In a test with 18% of the runs lost, and wrong ones 1.5 times as often as right ones, scores by reason came out about 2 points too high.
- With a single model and one run per question, nothing says how hard the lost questions are. The report says so. In a test with 19% of the runs lost, more often on hard questions, the score came out about 4.5 points too high.
- The script tells reasons apart by their words, and the report lists how it counted each one. Check that list first. "RuntimeError" doesn't say whose fault it was.
- If a lost run has a result in the file, that isn't used. An automatic 0 says nothing about the agent, and keeping only the runs that passed in spite of a crash would be too kind.
- The example data is invented. Nothing from the public records is in this folder.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
