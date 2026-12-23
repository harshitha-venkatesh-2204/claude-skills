<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Judge self

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks whether LLM judges favor answers from their own model family.

## Overview

Models are often asked to judge answers written by their own family. In one 2026 study of medical answers, all eight judges ranked their own model's answers higher than the other judges did, by 1.22 positions on average ([The Judge Is Not Impartial](https://arxiv.org/pdf/2611.18616)).

Not every gap like that is favoritism, though. A noisy judge pulls every win rate toward 50%, so a weak model that judges carelessly seems to favor its own losing answers. Another 2026 paper looked at questions the judge had answered wrong and put most of the self preference measured there down to uncertainty ([Are LLM Evaluators Really Narcissists?](https://arxiv.org/abs/2601.22548)).

This skill gives Claude a script that takes the verdicts of several judges on the same pairs and:

- compares each judge with the judges that have no stake, meaning that their family wrote neither answer
- measures how noisy each judge is, from how often it agrees with the others pair by pair
- works out what that noise alone would give the judge's own family, and reports what's left as the lean
- shows each comparison with every judge counted, and with only the judges that have no stake

Claude then explains the result, reads the pairs where a judge sided with its own family against everyone else when the texts are available, and says what to report instead.

Setting a judge against independent judges while allowing for the quality of the answers follows [Play Favorites](https://arxiv.org/pdf/2508.06709) (Spiliopoulou et al., 2025), which does it for scores. The noise estimate is a one factor model on tetrachoric correlations, an old tool from test theory. The script copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/judge_self.py` | The check. Python standard library only |
| `example/input-verdicts.csv` | 1,440 invented verdicts: four models judging each other's answers to 60 questions, and their own |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/judge-self` for all projects, or to `.claude/skills/judge-self` inside one project.
- Claude apps: zip the folder so that `judge-self/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "GPT, Claude and Gemini each judged the same pairs of answers, their own included. Is any of them favoring itself?"

## How to run

The script runs on its own too. It needs Python 3 and no extra packages.

```bash
python scripts/judge_self.py example/input-verdicts.csv
```

| Option | Use |
| --- | --- |
| `--item`, `--first`, `--second`, `--judge`, `--verdict` | Name the columns when they aren't found by name |
| `--family name=family` | Give a model's family when its name doesn't show it. Repeat it for each name |
| `--cases-out` | Write the pairs where a judge took its own family's answer against every judge with no stake to a CSV |
| `--json` | Print the result as JSON |

Each row is one judgment: the item, the model shown first, the model shown second, the judge and its verdict. Human verdicts go in as rows with judge = human. Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. Files can be CSV or JSON lines, and arena style exports with model_a, model_b, judge_model and winner work as they are.

## Results

The example data were made so that birch-large favors its own answers, dune-mini is a careless judge that favors nobody, and the other two judges are fair.

| Measure | Result |
| --- | --- |
| birch-large on its own answers | 73.3% of the wins. Judges with no stake gave them 60.0%, and 58.1% would be expected with no lean |
| birch-large's lean | +15.2 points (95% interval +9.2 to +21.1, p < 0.001) |
| dune-mini on its own answers | 38.1% of the wins. Judges with no stake gave them 25.1%, and 36.4% would be expected with no lean |
| dune-mini's lean | +1.7 points (95% interval -5.8 to +9.1), so its noise explains the gap |
| aster-large and cedar-large | No clear lean |
| birch-large against cedar-large | 66.7% with every judge, 59.2% with only the judges that have no stake |

The lean planted in birch-large is worth 12.7 points, and dune-mini has none. The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on simulated evals. With no lean planted in any of four judges, it accused one of them in 4.0% of 400 files, while a plain comparison of win rates accused the noisy judge in 95.8% of the same files. The planted lean of 12.7 points was found in 93.3% of 300 files with 60 questions, and its 95% interval held the true size in 95.0% of them. A lean half that size was found in 34.7% of files with 60 questions and 90.5% with 200. With only three families, the same planted lean turned up in 36.0% of files with 100 questions, and in 86.0% once people had judged the same pairs. False alarms stayed between 3.5% and 6.7% of files with many ties, uneven questions, two models in a family or two judges with a shared taste. Its counts match a hand count on a small file, and 48,000 judgments took about a second.

## Notes

- The check compares judges with each other. A taste that all of them share stays hidden, and only human verdicts can show it.
- A lean can come from a style or length the family shares, not only from a judge recognizing its own writing.
- Each judge gets one noise level for all questions. A judge that grades badly on the very questions its own family got wrong shows a lean it doesn't have. In simulations with two to four times the noise on 30% of the questions, that came to between 1.4 and 4.4 points.
- Telling noise from a lean takes judges from at least three families. With fewer, the report gives the plain gap and says so.
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
