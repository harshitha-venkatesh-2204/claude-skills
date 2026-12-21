---
name: judge-swap
description: Checks an LLM judge for position bias, from pairwise verdicts given in both orders. Matches each comparison with its swapped twin and reports how often the winner changed with the order, whether the judge leans toward the answer shown first or second, how much of the flipping plain reruns give anyway, and how far the order moves each win rate. Use it whenever someone runs pairwise LLM judge comparisons, asks whether their judge has position bias, sees verdicts change when the two answers swap places, or needs a win rate that the presentation order didn't decide.
---

# Judge swap

An LLM judge that compares two answers can be swayed by which one it reads first. Show it the same two answers in the other order and some verdicts flip. If most flips favor one position, a win rate measured in one order partly measures the order. This skill splits the work in two. A script matches every comparison with its swapped twin, counts what changed, tests whether the changes lean one way and compares swaps with plain reruns when the file has them. You explain what that means for the person's results.

## What you need

- **One row per judgment**: the item, the name of the answer shown first, the name of the answer shown second, and the verdict. CSV or JSON lines.
- **Each comparison judged in both orders**, for at least 10 pairs. With 100 or more, the numbers start to be useful.
- **Optional reruns**: some pairs judged a second time in the same order, with a run column (1, 2) to tell them apart. These show how much the judge changes its mind without any swap.
- **Optional**: a column that describes the item, such as topic or difficulty.

Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. Answers named A and B (or 1 and 2) are refused, because those names read as positions. Ask the person to rename them, for example to model-a and model-b.

If each pair was judged in one order only, the lean can't be measured from what the person has. Say so, and suggest judging at least 100 of the pairs again in the swapped order, plus about 50 a second time in the same order, with the same prompt and settings. Don't estimate the lean from one order, because there the quality of the answers and their position are mixed together.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/judge_swap.py verdicts.csv
   ```

   - Columns are found by name: item, first, second, winner and run, and common variants such as question_id, model_a, model_b, verdict and preference. Otherwise name them with `--item`, `--first`, `--second`, `--verdict` and `--run`.
   - `--by topic` adds flip rates for each value of that column.
   - `--pairs-out pairs.csv` writes one row per pair with both verdicts and what happened, for reading the pairs that flipped.
   - `--json` prints the same result as JSON.

   The script stops with a message when it can't read a verdict, when fewer than 10 pairs were judged in both orders, when the verdict column holds only 0 and 1, or when an answer has a name that reads as a verdict. Fix the input and run it again rather than working around it.

2. Read the report.

3. Tell the person, in this order:

   - How often the winner held when the order was swapped, and how often it followed the order instead.
   - Whether the judge leans toward the first or the second position: the sign test, and the share of winning verdicts that went to the answer shown first.
   - If the file has reruns, how much the judge changes on a plain rerun and whether swapping changes clearly more. If it has none, say that rerun noise and the order can't be told apart.
   - For each comparison, the win rate over both orders with its interval, and the win rate in each order. If the order decides who wins, say so plainly, since any result from one order is then unreliable.
   - Anything under "Read with care".

4. If the answers' text is available, write the pairs file and read a few of the pairs that flipped. Say in a sentence or two what they have in common, often a close call between two similar answers. Keep to what the text shows. If the text isn't available, say which file would let you do this.

5. Suggest the next step:

   - Report win rates over both orders, with the interval, rather than from one order.
   - If the lean is large, try another judge prompt or model on the same items and run this check again.
   - If reruns change many verdicts, more judgments per order or a lower temperature will steady the results more than swapping alone.
   - If one group in the by table flips far more than the others, test that before acting on it. If the slice-check skill is installed, run it on the pairs file with `--outcome winner_followed_order --ones-are-errors --columns <the by column>`.

## What the script does not do

Say these when they matter.

- It doesn't say which answer is better. A judge with no lean can still pick the wrong one. Comparing it with human labels is a separate check.
- It handles pairwise verdicts only. A judge that scores each answer alone, or picks from a list, needs a different check.
- It checks position only. A preference for longer answers needs its own check.
- Counting both orders removes the head start of being shown first, but close calls the judge settled by position count as a split, so the gap between two answers can look smaller than it is.
- It treats items as independent.

## Example

`example/input-verdicts.csv` holds 380 invented verdicts from an LLM judge comparing two versions of a prompt that writes meeting notes, on 160 meetings. Every pair was judged in both orders, and 60 pairs were judged a second time with prompt-v1 shown first. The data were made so that prompt-v2 is a little better and the judge leans toward the answer it reads first. `example/output-report.md` is what the script printed with `--by meeting_type`, and `example/output-reply.md` is the answer written by following steps 2 to 5.
