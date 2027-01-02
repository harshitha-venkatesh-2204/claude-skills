<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Judge scale

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out how many of an LLM judge's grades mean something, and whether fewer grades or plain pass or fail would do.

## Overview

An LLM judge that grades from 1 to 5 tends to give nearly everything a 4. When it sees the same answer again, the 4 becomes a 3. Some guides say to use pass or fail instead ([one example](https://www.mindstudio.ai/blog/ai-agent-evals-traces-error-analysis)). Others recommend a longer scale ([The Format is the Filter](https://arxiv.org/html/2610.17158v1)). Who is right depends on the judge.

This skill settles it for one judge, with grades it already gave. Claude runs a script, and its report says:

- how many of its grades the judge really uses
- how many of them hold up when it grades the same answers again
- what each grade turns into the next time, and what people said about the same answers if the file has their grades
- which grades can be merged, and how many more answers it would take with pass or fail to see the same difference between two versions
- which answers got grades that are far apart, because they show what the rubric leaves open

If 1.6 of 5 grades hold up, the judge's grades are worth as much as those of a judge who has 1.6 grades, gives each equally often and never changes its mind. Scales of any length can be compared that way. So the number also shows whether a new judge prompt is better than the old one.

The count of grades that a judge really uses is taken from The Format is the Filter. That paper doesn't look at what happens when a judge grades the same answer again. What holds up then is what this skill adds. The script is written from scratch and copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/judge_scale.py` | The calculation. Python standard library only |
| `example/input.csv` | 200 answers of an invented plant care assistant, graded twice by an invented judge |
| `example/output-report.md` | What the script printed for them |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/judge-scale` for all projects, or to `.claude/skills/judge-scale` inside one project.
- Claude apps: zip the folder so that `judge-scale/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Our judge gives nearly everything a 4. Is the scale any use, or should we switch to pass or fail?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/judge_scale.py grades.csv --scale 1-5 > report.md
```

To see the report for the example, run `python ../scripts/judge_scale.py input.csv --scale 1-5` inside `example`.

| Option | Use |
| --- | --- |
| `--scale 1-5` | The lowest and the highest grade that the judge could give. The report then names grades it never gave |
| `--criteria accuracy,tone` | The columns with the grades, if each one holds another criterion |
| `--grade run_1,run_2` | The column with the grade, or several if each one holds another run |
| `--people expert` | The column with grades from people. In a file with several judges it can also be the name that people have there |
| `--order "poor,fair,good"` | The grades if they are words, from the worst to the best |
| `--item`, `--run`, `--version`, `--by` | Name the columns for the answer, the run, the version of the answer, and the judge or criterion when they aren't found by name |
| `--only tone` | Show the details of one judge or criterion only |

The file can be CSV or JSON, with one row for each grade. It takes at least 20 answers that were graded twice, and 100 are better. Grades with many decimals have to be rounded first.

## Results

In the example the real values are known, because the judge is made up:

| | The script says | Really |
| --- | --- | --- |
| Grades that hold up, out of 5 | 1.6 (1.4 to 1.8) | 1.6 |
| Answers it takes with three grades instead of 100 | 99 (94 to 105) | 104 |
| Answers it takes with pass or fail instead of 100 | 148 (114 to 191) | 144 |

The full report is in [example/output-report.md](example/output-report.md), and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical file. In 200 files made the same way, 1.6 grades held up and pass or fail took 146 answers on average.

Real grades show that it does depend on the judge, and even on the criterion. For the [G-Eval paper](https://github.com/nlpyang/geval), GPT-4 graded 1,600 summaries from 16 systems, nearly all of them 20 times. The last two columns say how many answers pass or fail takes for every 100 with the whole scale. What it really takes comes from comparing the 16 systems with each other, two at a time:

| Criterion | Grades it uses | Hold up | Pass or fail, says the script | Pass or fail, really |
| --- | --- | --- | --- | --- |
| Coherence | 2.8 of 5 | 1.8 | 129 | 113 |
| Consistency | 3.9 of 5 | 2.0 | 131 | 130 |
| Fluency | 1.8 of 3 | 1.6 | 115 | 99 |
| Relevance | 3.1 of 5 | 1.9 | 138 | 135 |

So pass or fail would have needed about a third more summaries for consistency and relevance. For fluency it would have done as well as the three grades. The script came close for two of the criteria and was 16 too high for the other two.

The report gives a range with each number, and those ranges were checked too. In 800 small files drawn from the same grades, each with 200 summaries graded twice, the range for what holds up contained the value from all grades in 95.4%, and the one for pass or fail in 98.0%. In 7,200 files from nine invented judges with 3 to 20 grades each, it was 94.1% and 96.7%. The weakest spot was a judge that gives hardly anything but 4 and 5. With only 50 answers from it, the range for pass or fail was right in 81% of the files.

50,000 answers that were graded twice take two to three seconds.

## Notes

- **The judge has to grade twice.** With one grade for each answer the report only shows how the scale is used. At temperature 0, or with a cache, the second grade is always the same and says nothing either.
- **A low number isn't always the judge's fault.** If all answers are about equally good, no judge can tell them apart. Add some answers that are known to be bad.
- Merging grades shows what a shorter scale could do. A judge that is asked for three grades may still behave differently, so let it grade the same answers twice with the new prompt and compare what holds up.
- Whether the grades are right is another question. If at least 30 answers also have a grade from people, the report goes by those, and it says so if the judge's grades don't clearly follow them.
- What pass or fail costs only counts for comparing versions by their average. To decide about single answers, pass or fail is fine.
- [judge-swap](../judge-swap) checks whether a judge prefers the answer it sees first, [judge-length](../judge-length) whether it prefers long ones, and [judge-panel](../judge-panel) whether several judges are worth their cost.
- The example data is invented. Nothing from the G-Eval data is in this folder.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
