---
name: key-copy
description: Checks whether a model has seen a test's answer key, from its answers alone. Every key has some wrong answers, and a model that has seen the key gives those too, more often than the other models do and than its own mistakes elsewhere would explain. Names the models that stand out, estimates how much of the test each has seen and what it would score without that part, and lists the clearest questions. Use it whenever someone suspects contamination, leakage or memorization, asks whether a model trained on the test set or whether its score is too good to be true, or compares models on a public benchmark whose answers are online.
---

# Key copy

Nearly every answer key has some wrong answers in it. A model that works a question out has no reason to land on the key's own mistake, but a model that has seen the key repeats it. This skill counts how often each model does that on questions whose key is known to be wrong. It needs the models' answers and nothing else, so no training data and no access to the models.

A few shared mistakes prove nothing, because models slip in the same places as the people who write keys. The script compares twice, and a model has to stand out both times:

- against the other models on the same questions, because a wrong key that is an easy slip trips them too
- against its own habit on all the other questions, because a weak model shares wrong answers with somebody everywhere

## What you need

- **The answers of two or more models to the same questions, with the key.** The script has to see which answer each model gave, so pass or fail marks aren't enough. More models are better, and one that can't have seen the test helps most.
- **A list of questions whose key is known to be wrong**, with the right answers if there are any. Five is the least the script takes. With fewer than 20 it can still catch a model, but it can't clear one. Ways to get the list:
  - `check/wrong_keys.csv` from the key-ceiling skill, which rechecks a random part of the test. That is the fairest list. In the example below, 300 checks turned up 32 wrong keys.
  - A corrected version of the test, if somebody published one. [MMLU-Redux](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0) has one for part of MMLU, and [GSM8K-Platinum](https://huggingface.co/datasets/madrylab/gsm8k-platinum) for GSM8K. Take the questions where the answer changed.
  - The keys that the label-suspects skill flags, after somebody has confirmed that they are wrong.

  Without a list the check can't run. Offer to make one first.

Two things can spoil the result, so ask about both before you say anything about it:

- **Who or what wrote the key?** If a model helped, that model and its relatives make the key's mistakes without having seen anything, and this check will accuse them. Leave them out by naming the others with `--models`.
- **How were the wrong keys found?** The list has to treat all models alike. A list made by reading one model's mistakes leaves out every wrong key that this model repeated, so this model can't be caught.

## Steps

In the commands, SCRIPT stands for the path to `scripts/key_copy.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header and one or two rows of both files to learn the columns. If the person hasn't said how the list was made or how the key was written, ask. Without an answer, go on and put both questions in your reply.

2. Run the check:

   ```bash
   python SCRIPT results.csv --wrong wrong_keys.csv --evidence evidence.csv > report.md
   ```

   - The results can have one row per question, with a column for the key and one for each model, or one row per model and question. The script finds the usual names. Name others with `--id`, `--key`, `--models`, `--model` and `--answer`. `--items items.csv` reads the key from a file of its own.
   - The list needs the question's id, and `key` and `right_answer` if you have them. A few ids can go straight on the command line, as in `--wrong "q14=B,q22=A"`.
   - If the results already have the corrected key, the list needs the old one under `key` and the right one under `right_answer`. A model that saw the test saw the old one.

   Read the notes under the first paragraph of the report. They name columns that weren't used as models and questions that were left out.

3. If a model stands out, read the questions listed as the clearest before you say so. Work out or look up the right answer yourself. If the key turns out to be right after all, take that question off the list and run the check again. `evidence.csv` has every model's answer to every question on the list.

4. Tell the person, in this order:

   - What came out, in one or two sentences with the counts: how many of the key's wrong answers the model gives, and how many the others do.
   - What else could explain it. Say what is known about how the key was written and how the list was made, or that nobody has said yet.
   - How much of the test the model has probably seen and what it would score without that part. Give the ranges as well, because they are wide.
   - Two or three of the clearest questions.
   - What this says about the other models. "Nothing unusual" isn't a clean bill of health, so give the share the report says it would have noticed.
   - What to do next: leave the score out of comparisons for now, and settle it with step 5. Offer to write the new questions.

   Say that the model has very likely seen the key. Don't say that it cheated or that somebody trained it on the test on purpose. Answers end up in training data when pages are collected from the web, and nobody has to know about it.

   If the report only asks for a closer look, don't name the model as a suspect. Say that the signal is too weak to use and that more known wrong keys are needed.

5. To settle it, use questions the model can't have seen: the same kind with other names or numbers, and with answers that somebody checked or code worked out. Rewording the old ones isn't enough, because a model that knows the test can recognize them. Write 200 or more if you can. With 50, only a drop of about 20 points shows, and with 200 one of about 9. Give them to all the models. If this model drops much further than the others do, the new score is the one to use. If it holds up, its old score was mostly earned.

## What it can't see

- A leak that all the models share. They are compared with each other, so if every one has seen the key, none stands out. The report says so when the models repeat most of the wrong keys.
- A model that saw only right answers, for example in the corrected version of the test.
- A model that saw the key but works the answer out anyway and trusts its own result.
- Small leaks. The report says how much a model would have to have seen to be noticed.
- When or how the key got in.

Answers are compared as text after a light cleanup, so "4" and "4.0" match and "four" doesn't. Cut long responses down to the final answer first.

## Example

`example/input-results.csv` holds 1,000 calendar questions with a key and the answers of five invented models. One of them, cedar, was given the key's answer on a random part of the test when the file was made. `example/input-wrong-keys.csv` is the list of wrong keys that the key-ceiling skill found in it by rechecking 300 questions. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 4. To print the report again, run this inside `example`:

```bash
python ../scripts/key_copy.py input-results.csv --wrong input-wrong-keys.csv --evidence output-evidence.csv
```
