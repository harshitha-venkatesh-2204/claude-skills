---
name: winner-luck
description: Works out what the best of many prompts, models, settings or skill versions would really score, when it was picked by its score on the same questions. The best of many is partly the luckiest, so its score drops on new questions. Gives the score to expect, a score that is safe to claim, whether the winner really beats the version it started from, and which others can't be told apart from it. Use it whenever someone tried several variants on one eval and kept the best, asks whether a prompt search or a sweep found a real improvement, wants to report the winner's score, sees a prompt do worse in use than in testing, or picks from a grid of results.
---

# Winner luck

Try 30 prompts on the same 100 questions and keep the best one. Its score is too high, because the best of 30 is partly the luckiest of 30. If all 30 are equally good, the best one still comes out about 6 points ahead, and on new questions those points are gone.

This skill works out how much of a winner's score is luck. The script plays the contest again on random halves of the questions: one half picks the winner, and the other half, which had no say in that, scores it. It needs the score of every variant on every question, and it doesn't call any model.

## What you need

- **The score of every variant on every question.** A variant is a prompt, a model, a setting or a version of a skill. Averages aren't enough. The script takes 20 questions or more, and all variants need the same ones.
- **All the variants that were tried**, also the ones that were dropped early. Every try adds luck, and the script can only count the tries it sees.
- **The version they started from**, if there is one, to check whether the winner really beats it.

One question decides how to run it, so ask it first: **how were the variants written?**

- All in one go, or without looking at the results on these questions. That is a plain contest.
- One from the other, each after looking at how the ones before it did on these questions. A prompt optimizer works like that, and so does an agent that improves its own skill. Add `--bred`. Versions like these fit the questions they were written from better than new ones, and playing the contest again takes out only a little more than half of that luck. With `--bred` the report gives an upper limit in place of an estimate, and it doesn't say whether the winner is better.

If nobody knows, run it without `--bred` and put the question in your reply.

## Steps

In the commands, SCRIPT stands for the path to `scripts/winner_luck.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header and one or two rows of the file to learn the columns. Ask how the variants were written, and whether every try is in the file.

2. Run the check:

   ```bash
   python SCRIPT results.csv --baseline p01 > report.md
   ```

   - The file can have one row per question and one column per variant, or one row per result with columns for the question's id, the variant and the score. Pass or fail works, and so does any score where higher is better.
   - Name other columns with `--id`, `--variant` and `--score`. When two columns make a variant together, give both, as in `--variant prompt,model`.
   - If several questions share a document or a conversation, name that column with `--group`. They stand or fall together, so they have to stay in the same half.

   The first line of the report says how many variants it counted. If that is more than were tried, a column with something else was counted too, so name the real ones with `--variants`. Then read the notes under the first paragraph. One of them can say that the scores climb from variant to variant, which is what `--bred` is for.

3. Tell the person, in this order:

   - What the winner got here, what to expect on new questions, and the safe claim.
   - Whether it beats the version they started from. If the report says that isn't shown, say that the lead can be luck. Don't say that the winner is no better, because nobody knows that yet.
   - How many others are still in the race, with the closest two or three. Among those, the cheapest or shortest is as good a choice as the winner.
   - What you don't know yet: tries that may be missing, or how the variants were written.
   - What to do next. Report the expected score and not the one from the contest, or score the winner on new questions.

   Call the expected score an estimate. In simulated contests with 100 questions it was typically off by 4 points, up or down.

4. When the winner and the starting version have been scored on new questions, compare the two on those questions alone. The eval-compare skill does that. Don't add the old questions, because the winner was picked on them. If several variants go to the new questions and the best one is kept again, that is a new contest, so start over with step 2.

## What it can't see

- Tries that aren't in the file.
- Variants written from the results on these questions, unless you say so with `--bred`.
- How the winner does on another kind of question. New questions means more of the same kind.
- Noise in the scores themselves. If a rerun gives other scores, the noise-floor skill measures by how much.

The estimate leans low when one variant is far better than all the others and there are few questions, because half of the questions don't always find it.

## Example

`example/input-results.csv` holds an invented contest: 24 prompts on the same 150 questions, pass or fail. The real score of each prompt was set when the file was made. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 3. To print the report again, run this inside `example`:

```bash
python ../scripts/winner_luck.py input-results.csv --baseline p01
```
