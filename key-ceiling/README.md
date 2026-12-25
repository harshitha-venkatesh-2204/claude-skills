<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Key ceiling

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out how wrong an answer key is from a small recheck, and the highest score it lets a model get.

## Overview

An answer key sets a limit. If 5% of its answers are wrong, a model that gets every question right is marked at 95%, and two models close to that limit can't be ranked by their marks.

The usual checks don't show where the limit is. A spot check of ten questions finds nothing wrong in a key with 5% errors six times out of ten. Going through a model's mistakes misses every wrong key the model agreed with. In [a November 2026 audit of Arabic review labels](https://www.mdpi.com/2076-3417/16/22/11382), 174 of one model's 401 mistakes turned out to be wrong labels. The authors call the limit that follows, 98.35%, an upper bound, because a wrong label that the model agreed with can't show up that way.

This skill gives Claude a script that works in three steps:

- **plan** picks the questions to recheck, more of them where the models disagree with the key, and writes a list without the key for someone to answer
- **settle** lists the answers that differ from the key for a second look, and doesn't say which answer is the key's
- **report** works out how many keys are wrong in the whole file, the highest score a model could be marked at, what each model would score on a right key, and which gaps between models hold

People do the checking, and the models only decide where to look. [keyaudit](https://github.com/h-a-forster/keyaudit) tried to get the number from model answers alone and found that it can't be done: for MMLU-Pro they pointed to 21 to 23% wrong keys, where a random sample labeled by people gave 1.42%. For labels that language models wrote for free text reports, [weaklabel-audit](https://github.com/Juggernaut0825/weaklabel-audit) runs a similar recheck. The arithmetic here is the stratified estimate that surveys and audits use. The script is written from scratch and copies no code.

[label-suspects](../label-suspects) in this repository goes well with it. It lists the keys that look wrong. This skill says how many there are, including the ones that nothing points to.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/key_ceiling.py` | The three steps. Python standard library only |
| `example/input-results.csv` | 800 calendar questions with a key and the answers of four invented models |
| `example/check/checklist.csv` | The list that plan wrote, filled in by an invented person |
| `example/check/settle.csv` | The second look, filled in too |
| `example/check/plan.json` | What the script remembers between steps. It holds the key |
| `example/check/wrong_keys.csv` | The wrong keys that turned up, with the right answers |
| `example/output-report.md` | What the script printed for it |
| `example/output-reply.md` | The answer Claude wrote after following the skill on it |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/key-ceiling` for all projects, or to `.claude/skills/key-ceiling` inside one project.
- Claude apps: zip the folder so that `key-ceiling/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Our best model is stuck at 93%. Could the answer key be the problem?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/key_ceiling.py plan results.csv --dir check
python scripts/key_ceiling.py settle --dir check
python scripts/key_ceiling.py report --dir check
```

Fill in `check/checklist.csv` after the first command and `check/settle.csv` after the second. To see the report for the example, run `python ../scripts/key_ceiling.py report --dir check` inside `example`.

| Option | Use |
| --- | --- |
| `--checks 150` | How many questions to recheck. A higher number on the same folder adds to the check already there |
| `--show question,options` | The columns that whoever checks gets to see |
| `--models a,b` | Which models to use, or the columns with their answers |
| `--items items.csv` | Read the question and the key from a file of their own |
| `--id`, `--key`, `--model`, `--answer`, `--mark` | Name the other columns when they aren't found by name |
| `--seed` | Pick another random sample |
| `--dir` | The folder for the check |
| `--no-second-look` | Let report take the checklist's answers as right, for answers that can't be slips |

The file can have one row per question, with a column for the key and one for each model, or one row per model and question. CSV and JSON lines both work. A file without models gets a plain random sample and the limit alone.

## Results

The example's key has 47 wrong answers in 800, planted when the file was made. The invented person who fills in the checklist slips now and then.

| Measure | Result |
| --- | --- |
| Highest score the key allows | About 94.2% (90.7% to 95.8%). It is really 94.1% |
| Answers that differed from the key | 23 of 150 |
| After the second look | 16 wrong keys, 6 slips, and 1 question with no clear answer |
| The same sum without the second look | 89.9% |
| birch's lead over cedar | 3.5 points as marked, 1.1 on a right key (3.8 behind to 4.7 ahead), so too close to call |
| Every score on a right key | Inside the range the report gives |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also checked on 28,000 simulated files from 14 settings where the truth is known: 1% to 25% wrong keys, one to eight models, 60 to 300 checks, and wrong keys that nearly every model repeats. Its range for the highest score held the real one in 92.3% to 96.5% of the files, its range for a score on a right key in 95.3% to 98.1%, and its range for the gap between two models in 94.4% to 97.2%. With two equally good models, it put one of them ahead in 5.1% of the files. On a small file where every possible sample can be tried, the estimates average out at exactly the truth.

The second look isn't optional. When the checker slipped on 4% of the questions and nobody took a second look, the range held the real highest score in only 26.4% of 2,000 files, and the key came out 3.8 points worse than it was. With the second look it held in 96.5%. Splitting the checks by how the models did pays off as well: it turned up 1.6 to 1.9 times as many wrong keys as the same number of checks picked at random. A file with 12,000 questions and eight models takes about 2 seconds.

## Notes

- A wrong key that fools whoever checks stays hidden, so the real limit can be lower than the report says.
- The numbers hold for the random list alone. Questions picked by hand, such as ones that already looked wrong, can't be added to it.
- It checks the key and not the grader. Answers are compared as text after a light cleanup, so long answers need to be cut down to the final one first, or come with pass or fail marks.
- With fewer than 100 checks the range gets wide. For the example the plan expects about 7 points either way at 50 checks and 3.3 at 150.
- Which gaps more checks could settle is a guess as well. In simulations, a gap that the report called too small for the number of questions was still open after a full check 82.6% of the time.
- The example data is invented. The questions are plain calendar arithmetic, so anyone can check the answers.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
