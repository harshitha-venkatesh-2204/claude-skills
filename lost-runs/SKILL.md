---
name: lost-runs
description: Works out what runs that crashed, timed out, hit a rate limit or never came back do to an eval score, from a file with one row per run. Gives every score with those runs left out, with them counted as wrong, and counted by reason, says whether the same model, agent, prompt or skill still wins, and lists the runs to repeat. Use it whenever eval or benchmark results hold errors, timeouts, empty results or missing rows, when someone asks whether to drop failed runs or count them as failures, when one side of a comparison lost more runs than the other, or before anyone reports a pass rate from runs that didn't all finish.
---

# Lost runs

Some runs of an eval never give a proper result. The agent runs out of time or turns, a rate limit hits, a sandbox crashes, or the whole thing stops early. Then somebody decides how those runs count, and more often it is a script that nobody has looked at. Each of the two simple ways is unfair to someone:

- Leaving the lost runs out forgives an agent its own timeouts. It also drops hard questions first, because long runs break more often.
- Counting them as wrong blames the agent for a rate limit.

This skill goes by the reason. A run that hit the agent's own limit counts as the file graded it, or as wrong. A run that the setup took counts with the chance of being right that other runs point to: the same model on the same question, or else the other models on that question. The script works that out and shows the two simple ways next to it. It doesn't call any model.

## What you need

- One row per run, with the question's id, the model (or agent, prompt, skill version) and the result: right or wrong, or a score from 0 to 1.
- Something that says how each run ended: an error, an exit reason or a status. Keep the words of the file as they are.
- The rows of the runs that went wrong. If somebody has already dropped them, get the file from before that. If it's gone, the script can still see which rows are missing, but not why.
- The same questions for every model, 10 or more of them. Several runs of each question or several models make the estimate much better.

If the results are spread over many files, such as one JSON file per run, put them into one table first. For the `aggregate-result.json` of `claude plugin eval`, make a row from every entry under `cases[].arms.with` and `cases[].arms.without`, with the case's name, the arm, the run's score and its `error`.

## Steps

In the commands, SCRIPT stands for the path to `scripts/lost_runs.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header, a few rows, and all the different values in the column that says how runs ended. Find out how many runs each question was meant to get. If the person already has scores, find out how the lost runs were counted there, from their code if you can see it.

2. Run the script:

   ```bash
   python SCRIPT runs.csv --base solo --rerun rerun.csv > report.md
   ```

   - `--base` is the model in use now, or the one that the person wants to compare with. Without it, everything is compared with the best one.
   - `--rerun` writes the list of runs to repeat.
   - If a question should have had another number of runs than most of them have in the file, say so with `--planned 5`.
   - Name the columns that the script doesn't find with `--id`, `--model` (two names if the model and the agent are in separate columns), `--result` and `--reason`. If several questions belong to one document or repository, name that column with `--group`.

3. Before you use any number, read the notes and the table "Why runs have no proper result". The script goes by words, and words can mislead:

   - A timeout counts as the agent's own limit. If the service was slow that day, or the limit was a mistake, run the script again with `--setup timeout`. Those scores come out too high, because a run that gets cut off is mostly one that was going badly. Say so.
   - Words such as "RuntimeError" or "exit code 1" don't say who is to blame. Look at two or three of those runs. If the agent did it, for example by filling up the memory, use `--own "exit code"`.

4. Tell the person, in this order:

   - Who wins, and whether that depends on how the lost runs are counted. If it does, say which way their own number was counted.
   - The scores by reason, next to the two simple ways, and the difference with its range. If the range includes 0, there is no winner yet.
   - What made the simple ways differ, in one or two sentences: who lost many runs, and to what.
   - Which runs to repeat first, and how many. If a model lost more than a fifth of its runs, that comes before any decision.
   - What only they can answer, such as whether the limit is part of the test.
   - The sentence to put under the scores. The last line of the report has one to start from.

5. When the runs have been repeated, add the new rows to the file, keep the old ones, and run the script again. It sees that a lost run was run again. Repeat each lost run once and keep what comes out, also when it is wrong. Repeating it until it passes would only pick the luckiest try. Runs that hit their own limit aren't repeated, because that would give one model a second chance.

## What it can't see

- Whether a lost run was on its way to a wrong answer. If wrong runs take longer and so get hit more often, the scores by reason come out a little too high. The fewer runs are lost, the less that matters, so repeating them is always the better fix.
- Harm that left no trace, such as a run that finished without a tool that was down. It counts as it was graded.
- With a single model and one run per question, how hard the lost questions are. Then the lost runs count like all the others.

Once every run has a result, there is nothing left to estimate. Then the eval-compare skill tells whether the gap between two models is real.

## Example

`example/input-runs.csv` holds 1,062 invented runs of three agents on 120 small office tasks. It should have been three runs each, but 18 never started. `example/output-report.md` is what the script printed, `example/rerun.csv` is the list of runs to repeat, and `example/output-reply.md` is the answer written by following step 4. To print the report again, run this inside `example`:

```bash
python ../scripts/lost_runs.py input-runs.csv --base solo --rerun rerun.csv
```
