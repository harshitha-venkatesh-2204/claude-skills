---
name: key-ceiling
description: Works out how wrong an answer key is from a small recheck, and the highest score it lets a model get. Picks which questions to recheck, hides the key from whoever checks, gives every difference a second look, and reports the share of wrong keys, what a perfect model would be marked at, what each model would score on a right key, and which gaps between models hold. Use it whenever someone asks how far an answer key, gold labels or ground truth can be trusted, how many labels to recheck, why scores have stopped rising, whether a score is too good to be true, or whether two models a few points apart really differ when some of the labels may be wrong.
---

# Key ceiling

A model can't earn a mark above what its answer key allows. If 5% of the keys are wrong, a model that gets every question right is marked at 95%, and a model marked higher got there by giving some of the key's wrong answers. This skill measures that limit. A script picks a random sample of questions, someone answers them without seeing the key, and a second look settles the answers that differ. From that the script works out how many keys are wrong in the whole file and what a right key would do to the models' scores.

Quick spot checks don't give the limit. Ten questions with nothing wrong look reassuring, but a key with 5% errors passes that check six times out of ten. Reading only the questions a model got wrong misses every wrong key the model agreed with.

## What you need

- **The questions with their key**, as CSV or JSON lines.
- **The answers of several models**, if there are any: one column per model, or one row per model and question. The script checks more questions where the models disagree with the key, which finds more of the wrong ones. Without models it still finds the limit, but it can't say what happens to the scores. Labels from several people work in place of models.
- **Someone to answer about 150 of the questions** without seeing the key. A person who knows the subject is best.

Ask who will do the checking before you start. If the person asks you to do it, read "When you do the checking" first.

## Steps

In the commands, SCRIPT stands for the path to `scripts/key_ceiling.py` in this skill's folder. Run them in the folder that holds the person's file, so that the `check` folder ends up next to it.

1. Look at the header and one or two rows to learn the columns, then plan the check:

   ```bash
   python SCRIPT plan results.csv --dir check
   ```

   - The script finds the usual names for the id, the key, the question and the models. Name others with `--id`, `--key`, `--show`, `--models`, `--model` and `--answer`.
   - `--show question,options` sets what whoever checks gets to see. Never show the key, an explanation of it or a model's answer.
   - `--items items.csv` reads the question and the key from a file of their own.
   - `--checks 150` is the default. The table it prints says how sharp the result gets with more or fewer.

   Read what it prints. "Marked against the key" should give the scores the person already knows. If a score is far too low, the file has full responses where it needs final answers. Cut them down to the letter, label or number, or use a file with pass or fail marks.

2. Get `check/checklist.csv` filled in. Send that file and nothing else, because `check/plan.json` holds the key. Ask for these things:

   - The right answer under `right_answer`, written the way the key writes its answers. The plan lists them when there are only a few.
   - `unclear` when a question has no single right answer.
   - No skipping of hard questions. If there isn't time for all of them, stop partway. The rows are in random order, so the first 80 are a fair sample too.

   Someone who would rather do it in the chat can answer ten questions at a time while you fill in the file. If the list comes back as a spreadsheet, save it as CSV under the same name. Excel turns answers such as 3/4 into dates, so have that column formatted as text.

3. Settle the differences:

   ```bash
   python SCRIPT settle --dir check
   ```

   This writes `check/settle.csv` with the questions where the new answer and the key differ. It shows the two answers in random order and doesn't say which is which. Have someone look each question up and write `x` or `y` under `right`, or `same`, `both`, `neither` or `unclear`. A second person is best, or the same one with a source at hand. Don't tell them which answer is the key's.

   Don't skip this step. People slip too, and where most keys are right, most of the differences can be slips. The report won't run without it. `--no-second-look` turns that off, and is only for answers that can't be slips, such as ones worked out by code.

4. Print the report:

   ```bash
   python SCRIPT report --dir check
   ```

   It also writes `check/wrong_keys.csv`, with the right answer for every wrong key that turned up.

5. Tell the person, in this order:

   - The highest score the key allows, with its range, and how many keys are wrong. One sentence.
   - What that does to their models: the scores on a right key, and any model that is marked above the limit.
   - Which gaps between models hold. When a range includes zero, say that the check can't tell the two apart, not that they are equal.
   - How the check went: who did it, how many questions, how many answers differed, and how many of those keys were really wrong.
   - What to do next. Fixing the keys in `wrong_keys.csv` and marking the models again comes first. More checks are only worth it when a decision hangs on a gap that the report says they could settle. Offer to do either one, and don't change their key without a yes.
   - One or two lines on what the check can't see, from the section below.

To add checks later, run the plan again on the same folder with a higher `--checks`. It keeps the answers and second looks already given. If the folder gets lost, the same file, `--checks` and `--seed` pick the same questions again.

## When you do the checking

Only do it for questions whose answer can be worked out or looked up. Work from `check/checklist.csv` alone. Don't open `plan.json`, and don't go back to the key or the models' answers. Run code for anything that can be calculated, and put the working or the source under `note`. Leave the second look to a person when you can.

Say in your reply that a model did the check. Models share mistakes, so a wrong key that fools the models being tested can fool you too, and the key then looks better than it is.

## What it can't see

- A wrong key that fools whoever checks stays hidden, so the real limit can be lower than the report says.
- The numbers only hold for the random list. Don't add questions picked by hand, such as ones that already looked wrong. Fix those in the key first, then plan.
- It checks the key and not the grader. Answers are compared as text after a light cleanup, so "4" and "4.0" match and "four" doesn't.
- Questions with no clear right answer are counted apart from the wrong keys. Even a perfect model would lose some of those marks.

## Example

`example/input-results.csv` holds 800 calendar questions, such as what day of the week a date falls on, with a key and the answers of four invented models. The key has 47 wrong answers, planted when the file was made. An invented person filled in `example/check/checklist.csv` with a few slips, and `example/check/settle.csv` with a calendar at hand. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 5. To print the report again, run `python ../scripts/key_ceiling.py report --dir check` inside `example`.
