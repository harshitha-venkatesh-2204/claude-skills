---
name: judge-length
description: Checks whether an LLM judge's pairwise verdicts follow answer length. Reports how often the judge picked the longer answer and whether that grows with the length gap, compares it with human verdicts on the same pairs when there are any, and estimates each comparison's win rate at equal length. Use it whenever someone runs pairwise LLM judge comparisons and suspects verbosity bias, sees a model win mainly with longer answers, wants a length controlled win rate, or asks whether their judge rewards longer answers more than people do.
---

# Judge length

LLM judges often prefer the longer of two answers. Sometimes that's fair, because the longer answer covers more. Sometimes the judge is rewarding length itself. This skill splits the work in two. A script measures how often the judge picked the longer answer, compares that with human verdicts on the same pairs when the file has them, and estimates each win rate at equal length. You explain what that means for the person's comparison.

## What you need

- **One row per judgment**: the item, the name of the answer shown first, the name of the answer shown second, the verdict, and the length of each answer (first_length and second_length, in words or tokens) or its text (first_text and second_text, and the script counts the words). CSV or JSON lines. Arena style exports with model_a, model_b, response_a, response_b and winner work as they are.
- **At least 20 judgments**. With 100 or more, the numbers start to say something.
- **Optional, and the most useful: human verdicts** on some of the same pairs, in a column such as human_winner. A judge that picks longer answers is only biased if it does so more than people do. 50 to 100 pairs judged by people is a good start.

Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. When the file has each pair in both orders, the answer's name is the safest way to give the human verdict. Answers named A and B (or 1 and 2) are refused, because those names read as positions. Ask the person to rename them, for example to model-a and model-b.

Without human verdicts the check still runs, but it can't tell a taste for length apart from longer answers simply being better. Say so, and offer two ways to settle it: have people judge about 100 of the pairs, or run a padding test. For the padding test, take 50 pairs, lengthen the shorter answer with text that adds nothing (a restatement of the question, say), judge them again, and count how often the verdict moves to the padded answer.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/judge_length.py verdicts.csv
   ```

   - Columns are found by name. Otherwise name them with `--item`, `--first`, `--second`, `--verdict`, `--first-length` and `--second-length` (or `--first-text` and `--second-text`), and `--human`.
   - `--chars` counts characters instead of words in the texts.
   - `--json` prints the same result as JSON.

   The script stops with a message when it can't find or read the lengths, can't read a verdict, has fewer than 20 judgments, sees a verdict column with only 0 and 1, finds an answer named like a verdict, or finds every pair the same length. Fix the input and run it again rather than working around it.

2. Read the report.

3. Tell the person, in this order:

   - How often the judge picked the longer answer, with the interval, and whether that rises with the length gap.
   - If there are human verdicts: how often the humans picked the longer answer on the same pairs, and which way the judge's disagreements with them went. This is the main evidence of a bias, so give it plainly.
   - For each comparison, the win rate as judged and at equal length, with the interval. If the lead shrinks toward 50% at equal length, the lead may come from length. Say that equal length also removes any real value of the extra length, so the truth sits somewhere between the two numbers.
   - Anything under "Read with care", above all a warning that the longer answer was mostly shown first, or that one answer was longer in nearly every pair.

4. If the texts are available, read a few pairs where the judge picked the longer answer and the humans the shorter one, and say in a sentence or two what the extra length held: more detail, repetition, hedging or a restated question. Keep to what the text shows. If the texts aren't available, say which file would let you do this.

5. Suggest the next step:

   - Report win rates with length in view: as judged and at equal length, or with the median lengths beside them.
   - If the judge leans toward length more than people do, try a judge prompt that tells it not to reward length, and run this check again on the same pairs.
   - If one answer wins mostly by writing more, ask whether the people it's for want that extra length before calling it better.
   - If the longer answer was mostly shown first, judge the pairs in both orders and check the position as well. The judge-swap skill does that, if installed.

## What the script does not do

Say these when they matter.

- It doesn't judge quality. Without human verdicts it can't say whether length is rewarded fairly.
- Equal length is an estimate from the length ratios in the file. When one answer is longer in nearly every pair, the estimate rests on few pairs near equal length and its interval is wide.
- It counts length only. It can't tell whether the extra words add anything.
- It treats items as independent.

## Example

`example/input-verdicts.csv` holds 200 invented judgments comparing two versions of a support answer writer, brief and thorough, on 200 customer questions. Each pair was judged once, in a random order, and people also judged 120 of the pairs. The data were made so that thorough writes about twice as much and is only a little better, and the judge rewards length far more than the people do. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following steps 2 to 5.
