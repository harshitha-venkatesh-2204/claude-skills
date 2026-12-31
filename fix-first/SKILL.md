---
name: fix-first
description: Works out how far the pass rate of an agent, prompt or pipeline would rise if one kind of failure were fixed, and which kind to fix first, from a file that says what went wrong in each run. Counting failures promises too much, because many runs have a second problem that is still there after the fix. Gives every fix its gain in points with an honest range, says which fixes can't be told apart, which failure may be causing another, what to fix next, and which runs to test the fix on. Use it whenever someone has labelled failures, notes from an error analysis, failure categories, or several checks per run, and asks what to fix first, what a fix would bring, whether the most common failure is the right one to work on, or how to get to a target pass rate.
---

# Fix first

An error analysis ends with a list: wrong price 41 times, booked without asking 34 times. It looks like a list of what to fix. But it only says how often something goes wrong. If a run has two problems, fixing one of them doesn't make it pass. And if only the first problem of each run was noted, nobody sees what waits behind it.

This skill turns the list into points of the pass rate: what each fix would bring, how sure that is, and what comes next. The script doesn't call any model.

## What you need

- One row per run with what went wrong in it, and nothing for a run that passed. Several failures go into one cell with semicolons between them, in the order in which they happened. One column of 0 and 1 for each kind of failure works too, and so does one row for each check.
- At least 10 failed runs that say what went wrong. 50 or more is better.
- The task of each run, if tasks were run several times. The other runs of a task show how hard it is.

## Steps

In the commands, SCRIPT stands for the path to `scripts/fix_first.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header and a few rows. Find out whether everything that went wrong in a run was noted, or only the first thing. If the file doesn't show it, ask the person, because the numbers depend on it. If the runs already say what went wrong, go on with step 3.

2. If nobody has read the failed runs yet, do that first:

   - Take 50 or more of them at random, not the ones that look interesting.
   - Read each one to the end. Write down everything that would have made it fail on its own, in the order in which it happened. Leave out what is only slow or ugly.
   - Sort the notes into 5 to 10 kinds. Name each one after the thing to fix, so `wrong date` and not `bad answer`, and write one line that says what belongs there.
   - Save a CSV with the columns `task`, `run`, `passed` and `failures`. Put in the runs that you didn't read as well, with an empty `failures`. The script lets the ones you read stand for the other failed ones.
   - Show the person 10 of the runs with the kinds you gave them. If more than one is wrong, make the lines clearer and sort again.

3. Run the script:

   ```bash
   python SCRIPT runs.csv > report.md
   ```

   - It finds the columns by their names and by what is in them. If it takes a wrong one, name it with `--failure`, `--task`, `--run` or `--result`.
   - One column for each kind: name them all, with `--failure "wrong date,wrong price"` if a 1 says that it went wrong, or with `--checks` if a 1 says that it was fine.
   - Only the first failure of each run was noted: add `--noted first`. If the file says at which step or stage that was, use it with `--step`, and give stages their order with `--order "plan,search,answer"`.
   - The file holds only failed runs: add the share of all runs that pass, such as `--pass-rate 70`.
   - Several models or versions: pick one with `--models`.

4. Before you use any number, read the notes at the top of the report. Is it right about all failures or only the first? Are two names the same thing? Then run it again with `--same "wrong day=wrong date"`. Kinds such as `other` can't be fixed, so read those runs and name what went wrong.

5. If you can see the runs themselves, open some of them:

   - Five with the failure that comes first in the report. Would one change really fix all five? If they have different causes, split the kind and run the script again.
   - Five of each pair under "What comes together". If the second failure only happened because of the first, the higher number is the right one.

6. Tell the person, in this order:

   - What to fix first, and from where to where the pass rate would go, with the range. If other kinds could bring as much, say so. Then the easiest one is the best start.
   - Why it isn't simply the most common failure, if it isn't.
   - What could change the order: two failures that may be one, or names that need a second look.
   - Which runs to test the fix on.
   - That a fix which catches half of the cases brings half of the gain.

7. After the fix, run all tasks again, also the ones that passed. If you only repeat the failed ones, some of them pass by luck, and nobody sees what the fix broke. The eval-compare skill says whether the difference is real.

## What it can't see

- Whether one failure causes another. The report lists the pairs where that may be so, but only the runs can tell.
- How a run would go on after its first failure, if only that one was noted. The script takes it that it goes like the other runs, first of all those of the same task. The range allows for that being wrong.
- Whether the runs were read and sorted well. If two people would give a run different kinds, the numbers are only as good as the names.
- What a fix costs, and whether it breaks something else.

To find out in which kind of question a model fails more often, use the slice-check skill. If runs crashed or timed out, use lost-runs first.

## Example

`example/input-runs.csv` holds 240 runs of an invented agent that books train trips: 60 requests with 4 runs each, and everything that went wrong in them. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 6. To print the report again, run this inside `example`:

```bash
python ../scripts/fix_first.py input-runs.csv
```
