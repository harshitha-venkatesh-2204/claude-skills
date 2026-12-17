---
name: eval-compare
description: Compares two evaluation runs scored on the same items (two prompts, two models, a skill on and off, before and after a change) and tells whether the gap is real or within the eval's noise, with a paired interval, an exact or permutation test, the items that flipped, and the smallest gap the eval can detect. Use it whenever someone has results for each item from two runs and asks which is better, whether an improvement or a regression is real, or whether to ship on an eval win.
---

# Eval compare

A 4-point gain on 200 items can be noise. Two runs on the same items differ on some items by chance: a judge scores an answer differently, a model samples a different reply. The averages hide how many items changed and in which direction. This skill splits the work in two. A script pairs the items and does the statistics. You explain what it found and look at the items that changed.

## What you need

- **Results for each item, from both runs.** One row per item with an id and a score. A score can be 0/1, true/false, pass/fail, or any number, such as a judge score from 1 to 5. Either two files (CSV or JSON lines), one per run, or one table with a column for each run.
- **The same items, scored the same way.** Same item set, same grader, same scoring rule. If the grader changed between the runs, the comparison mixes two changes. Say so before going on.

If the person has only the two averages, stop and ask for the result of each item. Averages cannot show whether a gap is real, because the test depends on how many items changed and in which direction.

If the eval scores each item several times, keep every row: the script averages repeats per item. If items come in groups that share material, such as several questions about one passage or several turns of one conversation, note the column that names the group.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/eval_compare.py --baseline run_a.csv --candidate run_b.csv
   ```

   - One table with both runs: `--table results.csv --baseline-col prompt_v1 --candidate-col prompt_v2`.
   - `--id` names the id column if it is not called `id` and is not the first column.
   - `--score` names the score column when a file has more than one column of numbers.
   - `--cluster passage` when items come in groups that share material. The interval and the test then resample whole groups, which is wider and more honest.
   - `--json` prints the same result as JSON.

   The baseline is the run you have now and the candidate is the change. The script stops with a message when a column is missing, a score cell holds something that is not a score, or the runs share no ids. Fix the input and run it again rather than working around it.

2. Read the report. The verdict is one of four:

   | Verdict | Meaning |
   | --- | --- |
   | The candidate is ahead | The whole 95% interval for the difference is above zero, and the test agrees. |
   | The candidate is behind | The whole interval is below zero, and the test agrees. |
   | No clear difference | The interval includes zero. This eval cannot tell the two runs apart. |
   | Borderline | The interval and the test disagree. Treat it as no clear difference. |

3. Tell the person, in this order:

   - The verdict in one sentence, with the gap and its interval: "Prompt v2 scores 4.0 points higher, but the interval runs from -1.0 to +9.0 points, so the eval can't tell them apart."
   - What changed. For pass/fail scores, how many items went each way. A net gain of 8 items can be 17 fixed and 9 broken, and the 9 matter.
   - How big a gap this eval can see, from the report, and how many items it would take to settle the gap it saw.
   - Anything under "Read with care": items scored in only one run, repeats averaged, groups, a small eval.

4. If the item text is available, read a few items that changed in each direction and say what they have in common. Keep this to what the items show. A pattern in three items is a lead to check, not a finding.

5. If the person compared more than two runs, or several scores of the same run, say that each extra comparison raises the chance of a false win. With five comparisons, use a cutoff of 0.01 instead of 0.05 (Bonferroni), and treat anything close as no clear difference.

Words to avoid: don't call a result "significant" without giving its interval, and don't say there is "no difference" when the interval includes zero. Say that this eval can't tell the two runs apart, and give the smallest gap it can see.

## What the script does not do

Say these when they matter.

- It tells whether a gap is larger than the noise of this eval on these items. It doesn't tell whether the grader is right, whether the items look like real use, or whether a real gap is big enough to matter.
- It compares two runs per call. For more, compare each pair and correct for the number of comparisons as in step 5.
- With fewer than about 30 items or groups, every interval is rough, and the report says so.
- Repeats are averaged per item, so the test treats items, not individual runs, as the unit.
- "The smallest gap it would catch 8 times in 10" is a planning figure from the spread in this data, not a promise.

## Example

`example/input-baseline.csv` and `example/input-candidate.csv` are an invented 200-item pass/fail eval, before and after a prompt change. `example/output-report.md` is what the script printed for them, and `example/output-reply.md` is the answer written by following steps 2 to 5.
