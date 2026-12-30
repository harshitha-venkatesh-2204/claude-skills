<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Traffic fit

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that works out what an eval score would be on the real mix of requests, and which questions to write next.

## Overview

An eval set is hardly ever spread like the requests that come in. Easy topics get many questions, and the topic that fills the inbox may have five. In [Tom Ron's list of ways an agent eval lies](https://tomron.net/2026/11/01/llm-eval-failure-modes-sql-agent/), an invented agent gets 91% in its eval and about 73% on the mix that people ask for.

The cure is old. Count every kind of question as often as people ask for it, which survey statisticians call post-stratification. People have started to ask eval tools for that number, for example [Pydantic Evals](https://github.com/pydantic/pydantic-ai/issues/15823) in December 2026.

There is a catch, though. The kinds that people ask for most tend to have the fewest questions, so the new score is less certain than the old one. This skill gives Claude a script that takes care of that part. Its report says:

- what each model scores on the real mix, with a range that still holds when a kind has only a few questions
- whether one model is clearly ahead there, and which kind of request would turn that round if it grew
- which requests no question covers, and what that means for the score
- where most real failures would come from
- which questions to add first, how far they would shrink the range, and about how many it takes to know which model is better

If the requests haven't been sorted into kinds yet, the skill also tells Claude how to do that with a sample.

The way to say how far the mix has to move before a lead is gone follows an idea from the paper [What Does an LLM-Agent Leaderboard Rank Actually Compare?](https://arxiv.org/abs/2609.07785) The script is written from scratch and copies no code.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/traffic_fit.py` | The calculation. Python standard library only |
| `example/input-results.csv` | 400 invented results: two models on 200 questions for the help assistant of a library |
| `example/input-requests.csv` | 1,200 invented requests to it, sorted by topic |
| `example/output-report.md` | What the script printed for them |
| `example/weights.csv` | What each question has to count on the real mix |
| `example/output-reply.md` | The answer Claude wrote after following the skill |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/traffic-fit` for all projects, or to `.claude/skills/traffic-fit` inside one project.
- Claude apps: zip the folder so that `traffic-fit/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Here are our eval results and last month's requests. How good is the assistant really, and what should we test next?"

## How to run

The script runs on its own too. It needs Python 3.9 or later and no extra packages.

```bash
python scripts/traffic_fit.py results.csv traffic.csv --base current --weights weights.csv > report.md
```

To see the report for the example, run `python ../scripts/traffic_fit.py input-results.csv input-requests.csv --base current --weights weights.csv` inside `example`.

| Option | Use |
| --- | --- |
| `--base current` | The model in use now. Every other one is compared with it |
| `--add 30` | How many new questions to plan for, if not 50 |
| `--weights weights.csv` | Where to write what each question has to count |
| `--same "refund=refunds"` | Kinds that have two names |
| `--kind topic,language` | The column with the kinds, or several that belong together |
| `--traffic-kind intent` | The same for the requests, if the column has another name there |
| `--count tickets` | The column with the number of requests, if it isn't found by its name |
| `--models current,new` | Which models to look at, if not all |
| `--id`, `--model`, `--result` | Name the columns when they aren't found by name |

Both files can be CSV or JSON lines. The results have one row per question and model, with the kind and the result: right or wrong, or a score from 0 to 1. The requests are a table with a count or a share for each kind, or a log with one row per request. It takes 10 questions or more.

## Results

In the example the real scores are known, because the models and the requests are made up.

| Model | In the eval | On the real mix | Range | Really |
| --- | --- | --- | --- | --- |
| `current` | 86.5% | 82.0% | 72.0% to 89.0% | 81.9% |
| `new` | 89.0% | 76.1% | 66.1% to 83.8% | 76.1% |

The eval would have picked the wrong model. It is a typical case, from the middle of 200 files made the same way. `new` came first in the eval in 169 of them, and `current` came first on the real mix in 177.

The full report is in [example/output-report.md](example/output-report.md) and the answer Claude wrote from it is in [example/output-reply.md](example/output-reply.md).

The script was also tried on real results: 20 models on 5,106 questions of 22 kinds, from [the public records](https://github.com/HuanzhiMao/BFCL-Result) of the Berkeley Function Calling Leaderboard. 12,000 small evals were drawn from them, with 100 to 400 questions each, and each with a mix of 1,000 requests of its own.

| 12,000 evals with real results | Score of the eval | On the real mix |
| --- | --- | --- |
| How far off, on average | 6.2 points | 5.0 points |
| How often the range holds the real score | 62% | 95% |
| How often a lead that looks clear is wrong | 3.2% | 0.9% |

- The range of the eval's score is the usual 95% one. A lead looks clear when its range leaves out 0.
- By itself, counting by the real mix doesn't find the better of two models more often. It came first in 86% of these evals, and in 87% by the plain score. The kinds that matter have too few questions for that.

New questions change it, if they go to the right place:

| 50 more questions | Width of the range for all requests | The better model comes first |
| --- | --- | --- |
| None | 24.4 points | 86% |
| Spread like the old ones | 21.8 points | 87% |
| Where the script puts them | 12.5 points | 91% |

On 51,000 files with invented results, from 40 to 400 questions and 3 to 25 kinds, the range held the real score in 93.7% to 96.4% of the files, depending on the setting. 102,120 results and 100,000 requests take about a second.

## Notes

- **The score on the real mix assumes that the questions of a kind are as hard as the real requests of that kind.** If people ask harder ones, it is still too high. Nothing in the two files can show that.
- Kinds that hide a big difference inside, such as short and long documents, should be split before you trust the result.
- New questions have to be picked at random among the real requests of a kind. If they are all failures from the logs, that kind looks worse than it is.
- Every question counts as separate. Ten questions about the same document say less than ten about different ones, and the range doesn't know that.
- To find out which kinds fail more often in the first place, use [slice-check](../slice-check). If runs crashed or timed out, start with [lost-runs](../lost-runs).
- The example data is invented. Nothing from the public records is in this folder.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
