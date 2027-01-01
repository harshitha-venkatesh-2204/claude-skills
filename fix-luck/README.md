<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Fix luck

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out how much of an improvement is luck when only the failed cases were run again after a fix.

## Overview

After a fix it is tempting to run only the failed cases again. It is cheap, and eval tools make it easy. promptfoo has [`--filter-failing`](https://www.promptfoo.dev/docs/usage/command-line/) for it, and LangWatch got a [button](https://langwatch.ai/changelog/review-experiment-results) in December 2026. Then 38 of the 69 failures pass, and the pass rate goes from 65.5% to 84.5%.

But an agent doesn't do the same thing every time. Some of the failed cases were only unlucky, and they pass the next time with nothing changed. Statisticians call this [regression to the mean](https://pubmed.ncbi.nlm.nih.gov/15333621/). The cases that passed by luck would balance it, because some of them would fail now. But nobody runs those again.

The authors of [EviMap](https://arxiv.org/pdf/2612.48915) took 63 repairs that had looked like a success and tested them again. The repaired version did better in only 30 of them. In questions that had gone wrong every time before, the old version still got 31.9% of the new tries right.

This skill gives Claude a script that takes the luck out. Its report says:

- how many points the fix brought, with a range, and which pass rate is fair to report
- how many of the cases that pass now would have passed anyway
- which cases can be called repaired, and how often in a row the others would have to pass
- which runs to make next, with 30 of the other cases picked at random to see whether the fix broke something

Luck shows wherever something ran again with nothing changed. Running the old version once more on the failed cases is the simplest way. Several runs of each case before the fix do it too. And if the fix was meant for one kind of failure, the cases with other problems do it for free, because nothing was changed for them. If all cases ran again, the script compares the two full runs, since luck goes both ways there and cancels out.

Running the old version again as well is known advice, for example in [TraceRoot's guide](https://traceroot.ai/blog/agent-evaluation-framework). The script is written from scratch and copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/fix_luck.py` | The calculation. Python standard library only |
| `example/input-before.csv` | 200 cases of an invented assistant that rewrites recipes for more or fewer guests |
| `example/input-after.csv` | The new prompt on the 69 cases that failed |
| `example/input-again.csv` | The old prompt on the same 69 once more, with nothing changed |
| `example/output-report.md` | What the script printed for them |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/fix-luck` for all projects, or to `.claude/skills/fix-luck` inside one project.
- Claude apps: zip the folder so that `fix-luck/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "I changed the prompt and ran the 69 failures again. 38 pass now. Can I report 84.5%?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/fix_luck.py before.csv after.csv --again again.csv > report.md
```

To see the report for the example, run `python ../scripts/fix_luck.py input-before.csv input-after.csv --again input-again.csv` inside `example`.

| Option | Use |
| --- | --- |
| `--again again.csv` | The old version once more on the failed cases, with nothing changed |
| `--for "wrong date"` | The kind of failure that the fix was meant for. Failed cases of other kinds show the luck then. The kinds have to be in the first file |
| `--old v1`, `--new v2` | The names of the two versions, if one file holds both |
| `--full-run` | The new version really ran on all cases. Needed if none of the others fails, because that is how copied results look |
| `--pass-mark 0.5` | The score from which a case passes, if the results are scores |
| `--case`, `--result`, `--run`, `--version`, `--failure` | Name the columns when they aren't found by name |

The files can be CSV or JSON lines, with one row for each run of a case. The first one needs the cases that passed too. It takes 5 failed cases, and with fewer than 50 the range is wide.

## Results

In the example the real gain is known, because the assistant is made up:

| | Pass rate | Gain |
| --- | --- | --- |
| What it looks like | 65.5% to 84.5% | +19.0 |
| What the script says | 65.5% to 73.3% | **+7.8** (2.5 to 12.7) |
| What is true | 66.1% to 73.7% | +7.6 |

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md). It is a typical case, the one closest to the average of 200 files made the same way. On average these looked like 18.6 points, the script said 7.9, and the fix really brought 7.9 on the failed cases and 8.3 on all.

The script was also tried on public runs of real agents from [tau2-bench](https://github.com/sierra-research/tau2-bench), in which every task was done four times. Nothing was changed between these runs, so any gain is luck:

| One run stands for the new version | Files | It looks like | The script |
| --- | --- | --- | --- |
| On the failed tasks, and the old version ran again on them too | 582 | +9.6 points | -0.4 points on average. It was sure of a gain in 11 files and of a loss in 10 |
| On the failed tasks only, and nothing shows the luck | 291 | +9.6 points | Never sure of a gain |
| On all tasks | 291 | | Sure that it's better in 6 files and worse in 9 |

Then one agent stood for the old version and another one for the new, in 296 pairs. The runs that weren't used say what the change really brought. Running only the failed tasks again promised 9.2 points too much on average. The script was off by 2.8 points, and not to one side.

On 12,288 invented files with 25 to 150 cases, the range held the real gain in 96.8% to 98.9% of them, depending on what showed the luck. In 2,459 of these files the fix did nothing, and the script was sure of a gain in 28.

100,000 cases take about a second.

## Notes

- **Every round adds luck.** If the failures in the example ran until they pass, up to 3 times and with nothing changed, the pass rate would already look like 84.7%. When all fixes are done, run the last version on all cases once and report that.
- Turn off every cache before the old version runs again. Otherwise the old answers come back and it looks as if there were no luck. The report warns if no failed case ever passes.
- Ask for the first full run. A table in which reruns have replaced old results can't be corrected any more.
- Every case has its own chance to pass. The script works out how much these chances differ from the cases that ran more than once, and it assumes a beta distribution for them. In the invented files above, two of the six kinds of cases don't follow one.
- To find out what to fix first, use [fix-first](../fix-first). [eval-compare](../eval-compare) compares two full runs, and [winner-luck](../winner-luck) is for the best of many versions. To see how much a score moves with nothing changed, use [noise-floor](../noise-floor).
- The example data is invented. Nothing from the public runs is in this folder.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
