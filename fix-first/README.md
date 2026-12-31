<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Fix first

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out how far an agent's pass rate would rise if one kind of failure were fixed, and which kind to fix first.

## Overview

To improve an agent, people read its failed runs, note what went wrong and count, as [Hamel Husain's evals FAQ](https://hamel.dev/blog/posts/evals-faq/) recommends. Then it is tempting to fix whatever is at the top of the list. But a count says how often something goes wrong, not what a fix would bring. Some runs have a second problem, and that one would still be there. In others only the first problem was noted, and nobody knows what waits behind it.

Demographers know this from causes of death. If nobody died of heart disease, people would live longer, but by less than the number of deaths suggests, because they would die of something else later. And the people who are saved are [often ill in other ways too](https://pmc.ncbi.nlm.nih.gov/articles/PMC1756767), which makes the gain smaller still.

This skill gives Claude a script that does the same sum for the failures of an agent, a prompt or a pipeline. Its report says:

- how many points of the pass rate each fix would bring, with a range
- whether one fix is clearly the best, or others could bring as much
- what to fix after that, and how the pass rate would go up on the way
- which failures come together so often that one may cause the other, and what that would change
- which runs to test the fix on

It works with everything that went wrong in a run, or with only the first failure. If nobody has read the failed runs yet, the skill tells Claude how to do that first. The script is written from scratch and copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/fix_first.py` | The calculation. Python standard library only |
| `example/input-runs.csv` | 240 runs of an invented agent that books train trips, with everything that went wrong in them |
| `example/output-report.md` | What the script printed for them |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/fix-first` for all projects, or to `.claude/skills/fix-first` inside one project.
- Claude apps: zip the folder so that `fix-first/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are the failures we labelled last week. What should we fix first, and what will it bring?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/fix_first.py runs.csv > report.md
```

To see the report for the example, run `python ../scripts/fix_first.py input-runs.csv` inside `example`.

| Option | Use |
| --- | --- |
| `--noted first` | Only the first failure of each run was noted. `--noted all` says the opposite |
| `--order "plan,search,answer"` | The stages of a run, or the kinds of failure, in the order in which they come. Only needed for first failures |
| `--step failed_at` | The column with the step or stage of the first failure, if it isn't found by its name. `--step none` leaves it out |
| `--pass-rate 70` | The share of all runs that pass, if the file has only failed ones |
| `--same "wrong day=wrong date"` | Kinds that have two names |
| `--failure "wrong date,wrong price"` | The column that says what went wrong, or one column of 0 and 1 for each kind |
| `--checks "date_ok,price_ok"` | The same for columns where a 1 says that it was fine |
| `--pass-mark 0.5` | The score from which a run passes, if the results are scores |
| `--models new` | The model or version to look at, if the file has several |
| `--task`, `--run`, `--model`, `--result` | Name the columns when they aren't found by name |

The file can be CSV or JSON lines. It has one row for each run, for each failure or for each check. A cell can hold several failures with semicolons between them. It takes 10 failed runs that say what went wrong, and 50 are better.

## Results

In the example the real gains are known, because the agent is made up. All numbers are points of the pass rate.

| Fix | The count promises | The script says | Range | Really |
| --- | --- | --- | --- | --- |
| `books without asking` | +14.2 | **+10.4** | 7.1 to 15.0 | +10.8 |
| `wrong price` | +17.1 | **+3.3** | 1.7 to 6.5 | +3.7 |
| `ignores a wish` | +5.4 | **+3.3** | 1.6 to 6.9 | +3.0 |
| `tight change` | +5.4 | **+3.3** | 1.7 to 6.5 | +3.0 |
| `wrong date` | +12.1 | **+2.1**, or +8.3 if it causes the wrong price | 0.8 to 5.5 | +6.9 |
| `wrong station` | +7.9 | **+2.1**, or +5.4 if it causes the wrong price | 0.9 to 4.9 | +4.1 |

The most common failure is `wrong price`, and fixing it would hardly help. The last two rows show what a list of failures can't tell. In this agent a wrong date makes the price wrong in 7 of 10 cases, and a wrong station in 6 of 10. The script doesn't know that, but it names both pairs and the runs to read.

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical case, the one closest to the average of 200 files made the same way. `books without asking` came first in all 200, and the script was sure of it in 152.

The script was also tried on public runs of real agents, where every check was recorded. Only sets in which 10% to 90% of the runs did everything right were used. First it saw everything, in 22 sets of runs from [tau2-bench](https://github.com/sierra-research/tau2-bench). The counts promised 2.8 times as much as the fixes would bring, and in 5 of the 22 sets the most common failure wasn't the best one to fix. In 879 small files drawn from these runs, the range held the gain of the whole set in 95.2% of the cases.

Then it saw only the first failure of each run, and its guess was compared with what the later checks say:

| Only first failures | Kinds of failure | The count is off by | The script is off by | Its range holds the real gain |
| --- | --- | --- | --- | --- |
| [tau2-bench](https://github.com/sierra-research/tau2-bench), 22 sets of runs | 119 | 2.8 points | 1.5 points | 112 of 119 |
| [TheAgentCompany](https://github.com/TheAgentCompany/experiments), 9 sets of runs | 22 | 13.6 points | 3.8 points | 22 of 22 |

On 15,986 invented files with 40 to 300 runs and 4 to 8 kinds of failure, the range held the real gain in 95.3% to 96.7% of the cases when everything was noted, and in 93.8% to 99.8% with only first failures, depending on the setting. The kinds in these files are often close together, so the script was sure of the best one in only 355 of them. In 24 of those, another kind would have brought more.

100,000 runs take between 1 and 7 seconds.

## Notes

- **A fix rarely catches every case.** If it catches half of them, expect half of the gain.
- Whether one failure causes another is something only the runs can show. Read a few of each pair that the report names.
- If only the first failure of each run was noted, the script takes it that a run which gets past it goes on like the other runs, first of all those of the same task. In the public runs above, the share of them that passed was within 40 points of that guess for 121 of the 141 kinds, so the range allows for as much.
- Kinds of failure need names that say what to fix. `other` can't be fixed.
- After the fix, run all tasks again and not only the failed ones. [eval-compare](../eval-compare) says whether the difference is real.
- To find out in which kind of question a model fails more often, use [slice-check](../slice-check). If runs crashed or timed out, start with [lost-runs](../lost-runs).
- The example data is invented. Nothing from the public runs is in this folder.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
