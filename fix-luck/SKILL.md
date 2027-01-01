---
name: fix-luck
description: Works out how much of an improvement is luck when only the failed cases were run again after a fix to an agent, prompt or pipeline. Some failed cases pass the next time with nothing changed, so the new pass rate looks better than it is. Says what the fix really brought, with an honest range, which pass rate is fair to report, whether the fix may have broken something, and which runs are worth making next. Use it whenever someone fixed something and reran only the failures, says how many of the failed cases pass now, replaced failed results with new ones, used a rerun failed button or a filter for failing tests, or asks whether a fix really worked, whether a case that passes now is repaired, or how often a flaky case has to pass before it counts as fixed.
---

# Fix luck

After a fix it's tempting to run only the failed cases again. It's cheap, and the number goes up: 38 of the 69 failures pass now. But an agent doesn't do the same thing every time. Some of these cases were only unlucky, and they'd have passed without the fix too. The other side of it stays hidden. Cases that passed by luck would fail this time, but nobody runs them again.

This skill tells the two apart: what the fix brought, and what is luck. The script doesn't call any model.

## What you need

- `before.csv`: the first full run of the old version, one row for each case with whether it passed. The cases that passed have to be in it too. If the cases ran several times, put in every run.
- `after.csv`: what the new version did, on the failed cases or on all of them.
- Something that shows the luck. One of these is enough:
  - `again.csv`, the old version once more on the failed cases, with nothing changed
  - several runs of each case in `before.csv`
  - the kind of each failure, if the fix was meant for one kind and the other failed cases ran again as well. Nothing was changed for those, so what passes among them is luck.
  - the new version on all cases, or on a random part of those that passed. Then luck goes both ways and cancels out.

With none of these, the script says how big the luck can be and which runs would show it.

## Steps

In the commands, SCRIPT stands for the path to `scripts/fix_luck.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the files. `before.csv` must hold the results of the first full run. Some tools replace the old results when failed cases run again. Then ask for the original, because luck can't be seen in a table that was patched. Ask what changed between the two runs as well. If the model, the data or the grading changed along with the fix, the gain isn't the fix's alone.

2. Run the script with what there is:

   ```bash
   python SCRIPT before.csv after.csv --again again.csv > report.md
   ```

   - No `again.csv`: leave it out.
   - One file with both versions: `python SCRIPT runs.csv --old v1 --new v2`.
   - The fix was meant for one kind of failure: add `--for "wrong date"`. The kinds have to be in `before.csv`.
   - Results that are scores: add the score from which a run passes, such as `--pass-mark 0.5`.
   - It finds the columns by their names and by what is in them. If it takes a wrong one, name it with `--case`, `--result`, `--run` or `--failure`.

3. Read the lines under the verdict before you use a number. Do the cases and runs fit what the person told you? If the report says that results look copied, or that cases were run again until they passed, find out whether that's so. If the new version really ran on all cases, add `--full-run`.

4. If the report can't say whether the fix helped, suggest the first run in its table: the old version on all failed cases once more, with nothing changed. That takes as many runs as the person has just made.

   - Turn off every cache, or the old answers come back and it looks as if there were no luck at all.
   - Take all failed cases, not only those that pass now. Those are the easier ones.
   - Runs cost money. Ask before you start them.

5. If you can see the answers, read five of the cases that pass now, the old answer next to the new one. Was the old mistake the one that the fix is for? If it was a different one, that case probably passed by luck.

6. Tell the person, in this order:

   - Which pass rate is fair to report and what the fix brought, with the range. If they named a higher number, say plainly that it's too high.
   - Why: how many failed cases pass now, and how many would have passed anyway.
   - What nobody knows yet. If the cases that passed before didn't run again, the fix may have broken some of them.
   - What to run next. It's best to run the new version on all cases that passed before. If that's too many, the report names 30 of them.
   - Which single cases can be called repaired. Name only those that the report names.

7. When all fixes are done, run the last version on all cases once. That's the pass rate to report. The eval-compare skill says whether it's really better than the first one.

## What it can't see

- Whether the fix helps with cases that aren't in the files. It was made with these failures in view, so it may fit them better than others.
- Whether the results are what they seem. A patched table, a cache or a second change looks like a better fix.
- How much luck several rounds added. Each time the failed cases run again, some pass by luck and are never looked at again.
- Whether a case is repaired after one pass. That takes several in a row, and the report says how many.

To find out what to fix first, use the fix-first skill. To see how much a score moves between reruns of the same version, use noise-floor.

## Example

`example/input-before.csv` holds 200 cases of an invented assistant that rewrites recipes for more or fewer guests. 69 of them failed. `example/input-after.csv` is the new prompt on these 69, and `example/input-again.csv` the old prompt on the same 69 once more. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 6. To print the report again, run this inside `example`:

```bash
python ../scripts/fix_luck.py input-before.csv input-after.csv --again input-again.csv
```
