---
name: slice-check
description: Checks which groups of eval items really fail more often and which only look that way. Splits results by every value of every descriptive column (topic, language, length, source), compares each group's error rate with the rest, and shuffles the outcomes to see how big a gap luck produces when that many groups are compared. Use it whenever someone does error analysis on eval results, asks where a model fails or which categories are weak, or wants to report a failure pattern and needs to know whether it is real.
---

# Slice check

Break eval results down by topic, language, length and source, and some group will always look worse than the rest. Compare twenty groups and the worst one is partly bad luck. This skill splits the work in two. A script compares every group with the rest and works out, by shuffling the outcomes, how big the biggest gap gets by chance when this many groups are compared. You explain which gaps hold up and look at what the failures in those groups have in common.

## What you need

- **One row per eval item**, with a pass/fail column (0/1, true/false, pass/fail, or a numeric score with a threshold) and one or more columns that describe the item: topic, language, length, source, difficulty, whether it needs a table, and so on. CSV or JSON lines.
- **At least 20 items.** With fewer than 100, only large gaps can hold up.
- **The item text or the model's answers**, if the person has them, in the same file or another one. Step 4 uses them.

If the results cover several models, run the script once per model, because a group can be weak for one model and fine for another.

If the items have no descriptive columns yet, those come first. Agree with the person how to tag the items, by hand or with simple rules they can check, before running. Don't invent tags from the item text in a way the person couldn't reproduce.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/slice_check.py results.csv
   ```

   - The script finds the outcome column by name (passed, correct, score, error, failed and similar). Otherwise name it with `--outcome`. A column named like error or failed is read as 1 = error. For any other name, add `--ones-are-errors` if 1 marks an error.
   - `--threshold 0.5` counts a numeric score of 0.5 or more as a pass.
   - `--columns topic,language,length` limits the groups to those columns. By default every other column is used except id columns. A column with more than 30 values (free text, ids) is skipped, and the report says so.
   - `--json` prints the same result as JSON.

   The script stops with a message when the outcome column is missing or holds values that aren't pass or fail, when every item passed or every item failed, or when there are fewer than 20 items. Fix the input and run it again rather than working around it.

2. Read the report. The groups come in three lists: those that hold up, those that would pass a test on their own but not once all the groups are compared, and the biggest gaps that chance explains.

3. Tell the person, in this order:

   - The groups that hold up, each with its error rate inside and outside and the gap in points. Say the gap holds up in these results, not that the group causes the errors.
   - The groups that pass only on their own. Name them and say plainly that they don't hold up once the number of groups compared is taken into account. These are the findings most likely to be reported by mistake.
   - The chance line: the gap a typical group needs here. If the person cares about a smaller gap, say roughly how many items it would take. The gap needed shrinks with the square root of the number of items, so four times the items halves it.
   - Anything under "Read with care", above all two groups that hold up but share most of their items.

4. If the item text or answers are available, read a few failures from each group that holds up and say in a sentence or two what they share. Keep to what the items show. If they aren't available, say which file or column would let you do this.

5. Suggest the next step: check the groups that hold up on a fresh set of items, because a new sample is the real test. Don't recommend fixes for groups that didn't hold up.

## What the script does not do

Say these when they matter.

- It finds groups with a different error rate. It doesn't say why, and a group can stand in for another group it overlaps with.
- It tests one column at a time. A combination, such as long questions in German, needs its own column in the file first.
- It treats items as independent. If many items come from the same document or conversation, groups built from those documents can look more certain than they are.
- With few items, a real gap can be missed. In simulation, a 20-point gap on a quarter of 200 items held up about a third of the time.

## Example

`example/input-results.csv` holds 240 invented answers from a question answering assistant for support documentation, with each question's topic, language, length in words, whether the answer needs a table from the docs, and the type of source document. The data were made so that questions needing a table and long questions really fail more often, and nothing else matters. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following steps 2 to 5.
