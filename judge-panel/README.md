<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Judge panel

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that says which LLM judges in a panel to keep, and how many independent votes the panel is really worth.

## Overview

Several LLM judges with a majority vote feel safer than one. In a May 2026 study, nine judges from seven model families were worth only about two independent votes, and the best single judge matched or beat the whole panel ([Nine Judges, Two Effective Votes](https://arxiv.org/abs/2605.29800)). The judges made their mistakes on the same items, and a vote can't fix those.

There is a trap in measuring that. When a human label is wrong, every judge that was right gets marked wrong, all on the same item, so wrong labels look just like shared mistakes. In this skill's tests, five judges with unrelated mistakes, right 78% to 90% of the time, looked like three once 4% of the human labels were wrong.

This skill gives Claude a script that takes the judges' verdicts and human labels for the same items and:

- picks the best panel of every size on one half of the items and scores it on the other half, over and over, so that a lucky pick doesn't count
- says whether a smaller panel, or one judge, stays within 2 points of the full one
- counts the independent votes and names judges that are close to copies of each other
- works out how many human labels would have to be wrong to explain the overlap, and writes a blind list of the items a person should label again

Claude then explains the result, leaves those items to a person instead of settling them itself, and runs the check again with the new labels.

The count of independent votes follows the study above, which uses Kish's design effect. For the count alone there are Python packages, such as [voteworth](https://github.com/zensation-ai/voteworth). The script copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/judge_panel.py` | The check. Python standard library only |
| `example/input-verdicts.csv` | 600 invented answers, marked pass or fail by a person and by five judges |
| `example/output-report.md` | What the script printed for it |
| `example/output-relabel.csv` | The blind list it wrote for a second look |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/judge-panel` for all projects, or to `.claude/skills/judge-panel` inside one project.
- Claude apps: zip the folder so that `judge-panel/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "We take a majority vote of five LLM judges. Do we need all five?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/judge_panel.py example/input-verdicts.csv
```

| Option | Use |
| --- | --- |
| `--truth` | Name the column or the judge that holds the human labels |
| `--judges a,b,c` | Compare only these judges |
| `--item`, `--judge`, `--verdict` | Name the other columns when they aren't found by name |
| `--group` | Name a column that ties rows together, such as the chat they came from |
| `--margin` | Points a smaller panel may be behind and still count as good enough. 2 by default |
| `--balanced` | Give every label the same weight, however rare it is |
| `--cases-out` | Write the items where most judges disagree with the human label to a CSV |
| `--relabel-out` | Write a blind list for a second look: the items every judge objects to, mixed with others |
| `--relabeled` | Use the labels in that list once a person has filled it in |
| `--json` | Print the result as JSON |

The file can have one row per item, with a column for each judge and one for the human label, or one row per judgment, with the item, the judge and the verdict, and the human labels as rows with judge = human. CSV and JSON lines both work. Verdicts are labels such as pass and fail, or A, B and tie. Scores have to be turned into labels first.

## Results

The example data were made so that aster-mini mostly repeats aster-large, the other judges' mistakes have nothing in common, and 22 of the 600 human labels are wrong.

| Measure | Result |
| --- | --- |
| All five judges, majority vote | Right on 93.7% of the items |
| aster-large, birch-large and cedar-large | Right on 93.7% of the items they weren't picked on, so two judges can go |
| Best single judge | Right on 86.9%, 6.8 points behind (95% interval 4.8 to 8.9) |
| What five judges are worth | 2.8 independent votes (95% interval 2.4 to 3.2) |
| Close to copies | aster-large and aster-mini, and no other pair |
| Items to check | 13, and all 13 have a wrong human label |
| After those 13 labels were corrected | 3.7 independent votes, and the majority vote is right on 95.8% |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on 2,400 simulated files with 400 items each, from eight settings where the truth is known. The scores of the panels it picked were 0.1 to 0.3 points below their real accuracy. Its 95% intervals for the gap to the full panel held the real gap in 92.4% to 95.8% of the cases. It chose a panel more than 2 points worse than the full one in 0.3% of files at most. Near copies were found in 99.3% of the files that had them, and judges that weren't copies were called copies in 0.3% of files at most. With 4% wrong labels and nothing else in common, five judges looked like 3.1 votes on average, and the script's estimate without the wrong labels was 5.0. Its counts match a hand count on a small file. Five judges on 20,000 items took 9 seconds.

## Notes

- The check needs human labels, at least 50 and better a few hundred. Without them, judges that are right together look the same as judges that are wrong together.
- It can't tell a blind spot that all the judges share from wrong human labels. That's what the second look is for.
- Items that several judges find hard also make mistakes overlap. In simulations the report told them from wrong labels in 62.7% of files with 400 items, and in all 100 files with 1,000.
- It compares plain majority votes of three to ten judges, and a tie counts as a coin flip.
- Picking on half the items is a little harder than picking on all of them, so the scores lean slightly low.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
