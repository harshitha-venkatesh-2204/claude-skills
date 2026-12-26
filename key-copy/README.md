<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Key copy

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks whether a model has seen a test's answer key, by counting how often it repeats the key's mistakes.

## Overview

Public tests sit on the web with their answers, and much of the web ends up in training data. A model that has seen the answers gets a high score without being any better, and the score alone doesn't show it.

The key's own mistakes can. Nearly every answer key has some wrong answers, and a model that works a question out has no reason to land on exactly those. One that has seen the key repeats them. In [an audit of benchmarks for language models](https://arxiv.org/pdf/2605.30504), one reward model agreed with 78% of the wrong labels that turned up, and models of its kind with 38%. The authors call that a sign worth following up and not a proof, since answers alone don't show how they came about.

This skill gives Claude a script that makes the comparison. It takes the answers of two or more models and a list of questions whose key is known to be wrong. A model has to stand out twice before the report names it:

- **against the other models** on the same questions, because a wrong key that is an easy slip trips them too
- **against its own habit** on all the other questions, because a weak model shares wrong answers with somebody everywhere

MMLU shows why one comparison isn't enough. Experts corrected 85 keys in a set of 5,406 of its questions. [Two weak models both disagree with the old key on 60 of those, and two frontier models on 66](https://arxiv.org/pdf/2612.02380). That is nearly the same, although the other questions that both get wrong fall from 1,281 to 117. A strong model repeats a wrong key almost as often as a weak one, so judged by its own habit alone, every strong model would look guilty.

The idea of using a key's mistakes this way is also written up in [a research proposal on Lacuna](https://lacuna.tiptreesystems.com/hypothesis/benchmark-errors-as-natural-contamination-canaries-7b388505874b349d), which reports no results yet. [leakbench](https://github.com/Gowtham12345292/leakbench) takes the other road: it rewords the questions and looks for a drop, which needs access to the model. The script here is written from scratch and copies no code.

Two skills in this repository find the wrong keys that this one needs. [key-ceiling](../key-ceiling) rechecks a random part of a test, and [label-suspects](../label-suspects) lists the keys that look wrong.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/key_copy.py` | The check. Python standard library only |
| `example/input-results.csv` | 1,000 calendar questions with a key and the answers of five invented models |
| `example/input-wrong-keys.csv` | The 32 wrong keys that key-ceiling found in it by rechecking 300 questions |
| `example/output-report.md` | What the script printed for them |
| `example/output-evidence.csv` | Every model's answer to the 32 questions |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/key-copy` for all projects, or to `.claude/skills/key-copy` inside one project.
- Claude apps: zip the folder so that `key-copy/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "This model is suddenly 5 points ahead on our test. Could it have seen the answers?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/key_copy.py results.csv --wrong wrong_keys.csv > report.md
```

To see the report for the example, run `python ../scripts/key_copy.py input-results.csv --wrong input-wrong-keys.csv` inside `example`.

| Option | Use |
| --- | --- |
| `--wrong wrong_keys.csv` | The questions whose key is wrong: a file with `id`, `key` and `right_answer`, a bare list of ids, or a few ids on the command line such as `"q14=B,q22=A"` |
| `--models a,b,c` | Which models to use, or the columns with their answers |
| `--items items.csv` | Read the key from a file of its own |
| `--evidence evidence.csv` | Write every model's answer to the listed questions to a file |
| `--id`, `--key`, `--model`, `--answer`, `--mark`, `--wrong-id` | Name the other columns when they aren't found by name |

The results can have one row per question, with a column for the key and one for each model, or one row per model and question. CSV and JSON lines both work.

## Results

In the example, cedar was given the key's answer on a random 55.4% of the test when the file was made. Before that it scored 83.1%.

| Measure | Result |
| --- | --- |
| The key's wrong answers that cedar repeats | 21 of 32. The other four repeat 8.5 on average |
| How much of the test it has seen | About 52% (20% to 74%) |
| Its score as marked | 92.5% |
| Its score without the part it has seen | About 84% (71% to 91%) |
| The other four models | Nothing unusual |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical case, picked because it sits in the middle of 200 files made the same way. In those, cedar was found 87.5% of the time and another model was accused once.

The script was also checked on 32,000 simulated files from 32 settings where the truth is known. Honest models were accused in 0.4% of the files at most, with one exception that the notes below explain. How often it finds a model that has seen part of the test depends on that share and on the number of known wrong keys:

| Known wrong keys | Share of the test seen | Found |
| --- | --- | --- |
| 16 | 60% | 87.5% |
| 20 | 60% | 95.1% |
| 40 | 30% | 68.5% |
| 40 | 40% | 94.1% |
| 40 | 50% | 99.6% |

The range for the share seen held the real one in 97.0% to 99.0% of the files, and the range for the score without it in 97.9% to 99.7%. A file with 12,000 questions and ten models takes between 3 and 4 seconds.

Questions with a wrong key tend to be trickier than the rest, and that hits a weak model hardest. An early version ignored it and accused an honest model, nearly always the weakest one, in up to 3.8% of the calendar files. The script now lets a model's odds of repeating the key rise by half before it counts anything against it. That brought the false alarms on those files down to 0.3% at most, and it cost none of the finds.

## Notes

- **A key written with the help of a model fools this check.** That model and its relatives make the key's mistakes without having seen anything. In the simulation the check then accused an honest model in 98.3% of the files, so leave such models out.
- The models are compared with each other. If all of them have seen the key, none stands out.
- "Nothing unusual" doesn't mean clean. The report says how much of the test a model would have to have seen to be noticed.
- A list made by reading one model's mistakes leaves out every wrong key which that model repeated, so that model can't be caught with it.
- Repeating the key's mistakes doesn't show how or when the key got in. New questions of the same kind settle whether the score holds up. With 50 of them only a drop of about 20 points shows, and with 200 one of about 9.
- The example data is invented. The questions are plain calendar arithmetic, so anyone can check the answers.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
