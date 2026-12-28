<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Vote gain

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out what asking a model several times and taking a vote would add, and what it costs, from answers that were already recorded.

## Overview

Ask a model three times, take the answer that comes up most often, and the mistakes should go away. If every mistake were bad luck, a model that is right 80% of the time would get to 90% with three votes. In a real record it got to 82%, because the same questions go wrong again and again.

So a vote is easy to overrate, and it costs at least twice as much. [A post from December 2026](https://dev.to/altrouter/asking-an-llm-three-times-and-taking-the-majority-triples-the-bill-it-may-fix-only-a-third-of-the-531a) suggests checking before paying, by counting the questions that a model gets wrong three times out of three. This skill takes that check further. It gives Claude a script that goes through all the votes the recorded answers could have made, and prints every way to ask next to its score and its price:

- 3, 5 or more votes of one model
- asking until two answers match, which is the rule from [First-to-Repeat Sampling](https://arxiv.org/pdf/2612.08857)
- a cheap model twice, and a second model only when those two answers differ
- a council with one vote for each model

Every gain comes with the range that very likely holds the real one, and a star marks the ways that aren't clearly better than something cheaper. The report also says how many questions no vote can fix.

Councils need the check too. In [a cost audit from the same month](https://arxiv.org/pdf/2612.40969), three agents and a vote got 0.6 points more than a single call, with a range from -0.2 to 1.4, at 3.9 times the price.

Counting every set of the recorded answers is a known method, for example from [this paper on repeated calls](https://arxiv.org/pdf/2605.03379). The script is written from scratch and copies no code. For LLM judges that vote on which answer is better there is [judge-panel](../judge-panel) in this repository.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/vote_gain.py` | The check. Python standard library only |
| `example/input-runs.csv` | 240 invented book blurbs that three models put on one of eight shelves |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/vote-gain` for all projects, or to `.claude/skills/vote-gain` inside one project.
- Claude apps: zip the folder so that `vote-gain/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "We sort book blurbs with a small model. Should we ask it three times and take a vote, or set up a council?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/vote_gain.py runs.csv --base small > report.md
```

To see the report for the example, run `python ../scripts/vote_gain.py input-runs.csv --base small` inside `example`.

| Option | Use |
| --- | --- |
| `--base small` | The model in use now. Everything is compared with one call of it |
| `--models small,medium,large` | Which models to use, in the order a council asks them. The last one breaks ties |
| `--price usd` | The column with the price of each call. `--price small=0.0005,large=0.009` works too |
| `--runs run1,run2,run3` | For a file with one row per question: the columns with the answers of one model |
| `--group document` | A column that says which questions belong together |
| `--id`, `--model`, `--answer`, `--key`, `--mark` | Name the columns when they aren't found by name |

The file has one row per answer, as CSV or JSON lines. A model needs three answers to each question for a vote, and five are better. If there is no right answer to compare with, a column that says right or wrong will do.

## Results

In the example the real scores are known, because the blurbs and the three models are made up. "Really" is the average over 200,000 blurbs made the same way.

| Way to ask | On the 240 blurbs | Really | Price of 1,000 |
| --- | --- | --- | --- |
| `small` once | 73.7% | 73.5% | 0.51 |
| `small`, 3 votes | 75.9% | 75.8% | 1.13 |
| `small` twice, then `medium` if they differ | 80.3% | 79.9% | 1.47 |
| Council of all three | 86.1% | 85.6% | 4.91 |
| `large` once | 88.3% | 87.2% | 9.10 |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical case, picked because it sits in the middle of 200 files made the same way.

Real records tell the same story. The first four rows below come from two small models that answered 300 or 1,000 questions 27 times each, in [the first version of a study on voting](https://github.com/Akramtaha98/llm_majority_vote_ollama). The last row is the strongest of the three models in the cost audit, with six answers to each of 960 questions from [its published records](https://github.com/ashen-321/stem-agent-cost-audit).

| Record | Once | 3 votes | If every mistake were bad luck |
| --- | --- | --- | --- |
| AG News, 3B model | 61.6% | 63.5% | 67.1% |
| AG News, 7B model | 80.2% | 82.1% | 89.8% |
| DBpedia, 3B model | 71.4% | 74.4% | 80.1% |
| DBpedia, 7B model | 91.1% | 93.3% | 97.8% |
| MMLU-Pro, large model | 87.1% | 87.4% | 95.5% |

The script was also checked on 120,000 files from 60 settings where the real gain is known. Half of the settings draw their answers from the records of the first study, and six more from the audit.

- The gain of three votes was right on average in every setting, to within 0.1 points. Its range held the real gain in 93.8% to 96.5% of the files. For the other ways to ask it was 91.6% or more.
- When votes really add nothing, 3.0% of the files at most were told that they help.
- A council that isn't better than its best member was called better in 0.1% of the files at most.
- A way without a star that isn't really better than everything cheaper turned up in 2.4% of the files at most.
- Going through all the votes pays off. The plain check compares one vote with the first run. From the same answers, the script's result is about as steady as the plain check would be with three times as many questions.

300,000 answers take about two seconds.

## Notes

- **All answers of one model have to come from the same prompt and settings.** A run at another temperature gets a name of its own, and then the table compares the two.
- A single call at temperature 0, or a better prompt, can beat a vote for less money. The script only knows the ways to ask that are in the file.
- Five answers to fewer questions tell more than three answers to more questions. For 600 calls, 5 answers to 120 questions gave a steadier result than 3 answers to 200, on all six records that this was tried on.
- Answers are compared as text, apart from case, extra spaces and the way numbers are written. "NYC" and "New York" are two answers. Essays and code have to be boiled down to something short first.
- With marks for right and wrong alone, all wrong answers count as the same one. That is exact for yes or no questions and the worst case for others.
- Questions that belong together, such as several about one document, need `--group`. In a test with five questions about each document, all much alike, the range held in 81.3% of the files without it and in 94.8% with it.
- The prices have no currency. They are in whatever the file uses.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
