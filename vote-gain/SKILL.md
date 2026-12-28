---
name: vote-gain
description: Works out what asking a model several times and taking a vote would add, and what it costs, from answers that were already recorded. Gives the score of 3, 5 or more votes, how sure the gain is, the calls and the price, and the questions that votes can't fix. Also checks a council of several models, and a cheap model that hands over to a better one when two of its answers differ. Use it whenever someone wants to ask three times and take the majority, uses self consistency or samples several answers, asks how many votes they need, wonders whether an LLM council or ensemble beats its best model, or wants more right answers for the least money.
---

# Vote gain

Ask a model three times, take the answer that comes up most often, and the mistakes should go away. That works for bad luck. It doesn't work for the questions that a model gets wrong again and again, and those are often a large part of the mistakes. So three votes tend to add less than people expect, and they cost twice as much or more.

This skill works out the gain before anyone pays for it. The script takes answers that were already recorded, such as five runs on the same questions. It goes through all the votes that they could have made and says how many more come out right, and at what price. It doesn't call any model.

## What you need

- **Several answers from the same model to the same questions.** A vote takes three. Five are better: for the same number of calls, five answers to 120 questions tell more than three answers to 200. The script takes 20 questions or more. Aim for 100 to 200.
- **The right answers**, or a mark for each answer that says right or wrong.
- **Short answers that can be compared**, such as a label, a choice, a number or a name. If they are longer, boil each one down to its final answer first. For essays or code a vote has nothing to count.
- **What a call costs** for each model, if there are several models or money matters.

All answers of one model have to come from the same prompt and the same settings. If some runs had another temperature or another prompt, give them a name of their own, as if they were another model. Then the table compares the two.

If there are no repeated answers yet, don't guess the gain from the score. Suggest a test: 100 to 200 questions with known answers, five answers each from the model in use now, and one or more from any other model worth a look. Say how many calls that is before anything runs.

## Steps

In the commands, SCRIPT stands for the path to `scripts/vote_gain.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header and a few rows. Find the question's id, the model, the answer, the right answer and the price. Ask, if you can't see it, whether all runs of a model had the same settings, and which model is in use now.

2. Run the check:

   ```bash
   python SCRIPT runs.csv --base small > report.md
   ```

   - `--base` is the model in use now. Everything is compared with one call of it.
   - The file has one row per answer. If it has one row per question and a column for every answer, name the columns: `--runs run1,run2,run3` for the answers of the model in use, which then gets its name from `--base`, and `--models medium,large` for models with one answer each.
   - With three models or more, the script tries a council. It asks them in the order of `--models small,medium,large`, and the last one breaks ties, so put the cheap ones first and the one they trust most last. Without `--models`, it goes by price.
   - Prices come from a column (`--price usd`) or from you (`--price small=0.0005,medium=0.002,large=0.009`).
   - Name other columns with `--id`, `--model`, `--answer`, `--key` or `--mark`. If several questions belong to one document, name that column with `--group`.

   Read the notes under the first paragraph before you use any number. They say so when the answers don't match the key, hardly match each other, or are empty.

3. Tell the person, in this order:

   - Whether the vote helps, by how many points, with the range, and what one more right answer costs. If the report says that it isn't a clear difference, don't call it a gain.
   - Whether another row does better for about the same money. If so, that is what you recommend. Rows without a star get clearly more right than everything cheaper. A star doesn't prove that a way is no better, only that these questions don't show it.
   - How the council does next to its best member, if there is a council. Beating the weakest member means nothing.
   - Why the vote doesn't do more: how many questions were wrong every time, and that a vote spoils some right answers too.
   - What you don't know, such as whether the runs had the same settings.
   - How to set up what you recommend.

   Give a range with every gain. Don't add up the gains of two rows, because nobody tried them together.

4. If they go for a vote, tell them to stop as soon as it is decided. For three votes that means: ask twice, and ask a third time only if the two answers differ.

## What it can't see

- More votes than there are answers in the file.
- Another way to ask with one call. A single call at temperature 0, a better prompt or more thinking can beat a vote for less money. Record it and give it a name of its own, and it gets its own row.
- Whether two answers mean the same. "NYC" and "New York" count as different answers. A real vote has the same problem.
- Another kind of question. The ranges are for more questions of the same kind.

The table is one look at a set of questions. If they pick the best of many rows by a small lead, its score is a little too high, and the winner-luck skill says by how much.

## Example

`example/input-runs.csv` holds 240 invented book blurbs that three models put on one of eight shelves: five answers from `small`, one each from `medium` and `large`. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 3. To print the report again, run this inside `example`:

```bash
python ../scripts/vote_gain.py input-runs.csv --base small
```
