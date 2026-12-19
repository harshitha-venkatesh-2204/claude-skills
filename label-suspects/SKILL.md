---
name: label-suspects
description: Finds eval items whose answer key is probably wrong, from the graded results of several models on the same items. Flags items where most models agree on another answer, where stronger models fail more than weaker ones, where nobody passes, or where one answer was graded both ways, then reviews each flagged item and shows how fixes change model scores. Use it whenever someone suspects wrong answer keys, bad labels or grading bugs in a benchmark or eval set, wants to clean an eval before trusting it, or asks why strong models fail certain items.
---

# Label suspects

A wrong answer key marks the right answer as a failure, so it punishes the models that get the item right. When several different models have answered the same items, a wrong key leaves marks in the results: most models agree on another answer, or the models that do well everywhere else fail this one. This skill splits the work in two. A script reads the graded results and lists the items with those marks, most suspicious first. You read each flagged item and say whether the key, the question or the grader is at fault, or whether the models share a mistake.

## What you need

- **Graded results from at least three different models on the same items**, one row per item per model, with pass or fail. Five or more models from more than one model family is better, because every mark comes from comparing models.
- **The answer each model gave**, if the person has it: the letter, number or short answer that the grader compared with the key. Without answers the script can still read the pass/fail pattern, but it misses most wrong keys.
- **The items file** with the key and the question, if there is one. Option texts in columns named A, B, C and D are shown next to the letters.

Several runs of one model are not several models. They share the same mistakes, so their agreement says little. If the person has results from only one or two models, say the skill needs at least three and stop.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/label_suspects.py --table results.csv --items items.csv
   ```

   - One file per model instead of one table: `python scripts/label_suspects.py model_a.csv model_b.csv model_c.csv --items items.csv`. Each model is named after its file.
   - The script finds columns called id, model, answer and correct, and the usual variants (prediction, is_correct, system and so on). Name others with `--id`, `--model-col`, `--answer` and `--score`, and with `--key` or `--question` for the items file.
   - `--threshold 0.5` counts a numeric score of 0.5 or more as a pass.
   - `--json` prints the same result as JSON.

   The script stops with a message when a column is missing, a score isn't pass or fail, an item appears twice for one model, no item was scored for every model, or there are fewer than three models. Fix the input and run it again rather than working around it.

2. Read the report. Flagged items come in three bands: review first, review, and worth a look. Go through the first two in full. Read the "worth a look" items too if there are only a few; otherwise say how many there are and that their signals are weak.

3. Review each flagged item. Read the question, the key, the most common other answer, and a model's full response if the results have one. Give one verdict:

   - **Key looks wrong.** Say what the right answer is and why. If the fact could be disputed or could have changed over time, check a reliable source before saying the key is wrong, and name it.
   - **Question is ambiguous.** Two answers can both be defended. Say which two and why.
   - **Grading problem.** A model's answer means the same as the key but was graded fail, such as a format difference, a parsing slip or one answer graded both ways.
   - **Key looks right.** The models share a mistake or fall for a tempting wrong option. Say what it is.
   - **Can't tell.** It needs someone who knows the subject. Say what they should check.

   Keep each verdict to what the item shows, and never edit the person's eval files.

4. If any key looks wrong or an item was misgraded, run the script again with `--rescore ITEM=ANSWER` for each fix, such as `--rescore q04=C`. It regrades those items from the models' answers and shows each model's score before and after. A wrong key often hurts the strongest models most, so check whether the order of the models changes.

5. Tell the person, in this order:

   - How many items were flagged, and how many you think are real problems.
   - A table of the flagged items: item, verdict, proposed fix, and the reason in one line.
   - What the fixes do to the model scores, from step 4.
   - What the check can't see, in one or two lines from the section below.

## What the script does not do

Say these when they matter.

- It never decides that a key is wrong. Models can share a misconception, so every flag needs reading.
- An error that fools every model the same way leaves no mark, so items without a flag are not checked.
- Answers are compared as text after a light cleanup, so "4" and "4.00" count as different answers. When the answers are written out in full, reduce each one to its final answer before running.
- With fewer than five models, a majority is two or three models and the correlation is rough.
- Without the models' answers, it sees only the pass/fail pattern and misses most wrong keys.

## Example

`example/input-results.csv` holds the graded answers of eight invented models on an invented 30-question quiz, and `example/input-items.csv` holds the questions, options and keys. Six items were set up by hand: three wrong keys, one grading slip, one question with two defensible answers, and one right key that most models get wrong. `example/output-report.md` is what the script printed, `example/output-rescore.md` is the regrade with the proposed fixes, and `example/output-reply.md` is the answer written by following steps 2 to 5.
