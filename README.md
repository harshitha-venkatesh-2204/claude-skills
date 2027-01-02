<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Claude skills

<p><img src="https://img.shields.io/badge/Claude_skills-cfc8e3?style=flat-square" alt="Claude skills"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

Small skills for Claude. Each one comes with the example it was tested on and the output of that test.

## Overview

A skill is a folder of instructions, sometimes with a script, that Claude loads when a task calls for it. The skills here are small and do one thing each. Every folder holds the skill, a short README, and an example with its input and the output that came out when the skill was run on it.

## Skills

| Skill | What it does | Added |
| --- | --- | --- |
| [judge-scale](judge-scale) | Works out how many of an LLM judge's grades mean something, and whether fewer grades or pass or fail would do | 2027-01-02 |
| [fix-luck](fix-luck) | Works out how much of an improvement is luck when only the failed cases were run again after a fix | 2027-01-01 |
| [fix-first](fix-first) | Works out how far the pass rate would rise if one kind of failure were fixed, and which kind to fix first | 2026-12-31 |
| [traffic-fit](traffic-fit) | Works out what an eval score would be on the real mix of requests, and which questions to write next | 2026-12-30 |
| [lost-runs](lost-runs) | Works out what runs that crashed, timed out or never came back do to an eval score, and whether the same model still wins | 2026-12-29 |
| [vote-gain](vote-gain) | Works out what asking a model several times and taking a vote would add, and what it costs, from answers you already have | 2026-12-28 |
| [winner-luck](winner-luck) | Works out what the best of many prompts would score on new questions, and whether it really beats the one you started from | 2026-12-27 |
| [key-copy](key-copy) | Checks whether a model has seen a test's answer key, from how often it repeats the key's mistakes | 2026-12-26 |
| [key-ceiling](key-ceiling) | Works out how wrong an answer key is from a small recheck, and the highest score it lets a model get | 2026-12-25 |
| [judge-panel](judge-panel) | Says which LLM judges in a panel to keep, and how many independent votes the panel is really worth | 2026-12-24 |
| [judge-self](judge-self) | Checks whether LLM judges favor answers from their own model family, or are only noisier than the other judges | 2026-12-23 |
| [judge-length](judge-length) | Checks whether an LLM judge's pairwise verdicts follow answer length | 2026-12-22 |
| [judge-swap](judge-swap) | Checks an LLM judge for position bias, from pairwise verdicts given in both orders | 2026-12-21 |
| [slice-check](slice-check) | Tests which groups of eval items really fail more often, allowing for how many groups were compared | 2026-12-20 |
| [label-suspects](label-suspects) | Lists eval items whose answer key is probably wrong, from the graded results of several models on the same items | 2026-12-19 |
| [noise-floor](noise-floor) | Measures how much an eval score moves between reruns of one setup, and which items flip | 2026-12-18 |
| [eval-compare](eval-compare) | Compares two eval runs on the same items and says whether the gap between them is real or within the noise | 2026-12-17 |
| [number-gate](number-gate) | Checks every number in a written note against the table it was written from and lists the ones the table does not support | 2026-12-16 |

## Contents

| Path | Description |
| --- | --- |
| `<skill>/SKILL.md` | The instructions Claude follows |
| `<skill>/README.md` | What the skill does, how to install it and how to run it |
| `<skill>/example/` | The input the skill was tested on and what came out |
| `ideas-log.md` | Ideas considered for this repository and their status |

## How to install

- Claude Code: copy a skill's folder to `~/.claude/skills/` for all projects, or to `.claude/skills/` inside one project.
- Claude apps: zip the skill's folder so that the folder is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

## Notes

- Each skill is run on its example before it is added. The output in its example folder is the output of that run.
- The skills are drafted and tested with Claude.
- Example data is invented, or comes from a public source that the skill's README names.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
