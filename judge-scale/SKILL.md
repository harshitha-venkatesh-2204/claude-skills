---
name: judge-scale
description: Works out how many of an LLM judge's grades really mean something, and whether fewer grades or plain pass or fail would do as well, from grades the judge already gave. Judges on a scale from 1 to 5 or 1 to 10 tend to give nearly everything a 4 or an 8, and give the same answer another grade the next time. Says how much of its scale a judge uses, how much of that holds up when it grades the same answers again, which grades can be merged, how many more answers pass or fail would take, and how the grades compare with those from people. Use it whenever someone has scores from an LLM judge or a rubric, says the judge gives everything the same score, asks whether to use pass or fail or a scale from 1 to 5, wonders if a 3 and a 4 are really different, or wants to know whether a new judge prompt or scale is better than the old one.
---

# Judge scale

An LLM judge that grades from 1 to 5 seems to say more than one that only says pass or fail. Often it doesn't. Nearly everything gets a 4, nobody ever gets a 1, and when the judge sees the same answer again, the 4 turns into a 3. Some people say to use pass or fail for that reason. But that throws away what the grades do tell.

This skill settles it for one judge, with its own grades. The script doesn't call any model.

## What you need

- A CSV or JSON file with one row for each grade: which answer, which run, which grade. Each answer should be graded at least twice with the same prompt. 100 answers are enough for a good look.
- If there are several versions of an answer, judges or criteria, a column for each. Several columns with grades are fine too.
- Grades from people, if there are any for at least 30 of these answers. Then the script goes by them.
- The judge's prompt, to see which grades it allows and what they're supposed to mean.

## Steps

In the commands, SCRIPT stands for the path to `scripts/judge_scale.py` in this skill's folder. Run them in the folder that holds the person's file.

1. Look at the file and at the judge's prompt. Note which grades the prompt allows, for example 1 to 5.

2. If every answer was graded only once, the script can't say which grades hold up. About 100 of the answers have to be graded again, picked at random, with the same prompt and model and without a cache. That costs money, so ask before you start it. Put the new grades into the same file, with a column that says which run they're from.

3. Run the script:

   ```bash
   python SCRIPT grades.csv --scale 1-5 > report.md
   ```

   - `--scale` is the range that the prompt allows. Leave it out if the judge can give half points.
   - Grades with many decimals: round them first, in a copy of the file.
   - Several criteria in columns of their own: `--criteria accuracy,tone`.
   - Grades that are words: `--order "poor,fair,good"`, from the worst to the best.
   - Grades from people: it finds a column called `human`. Name any other one with `--people`.
   - Each run in a column of its own: `--grade run_1,run_2`.
   - If it takes a wrong column, name it with `--item`, `--run`, `--version` or `--by`.

4. Check the lines under the verdict before you use a number. Do the answers and the number of grades for each of them fit the file? If two versions of an answer were counted as one, the report looks much too bad. Then name the column that tells them apart with `--version`.

5. If the report lists answers whose grades are far apart, read them next to the judge's prompt. Say which sentence of the prompt leaves it open what they should get.

6. If the report says that the judge's grades don't clearly follow those from people, start with that. Read ten answers where they're far apart and say what the judge gets wrong. The scale can wait until that's fixed.

   Otherwise tell the person, in this order:

   - Whether the scale is worth keeping, and how many of its grades hold up. Say what that means in plain words.
   - Whether fewer grades would do, and what pass or fail would cost. That cost only counts for comparing versions by their average. To decide about single answers, pass or fail is fine.
   - What to change in the prompt. If some grades can go, write the new scale, with one sentence for each grade. Take the sentences from the old prompt where you can.
   - What the report doesn't show. Without grades from people nobody knows whether the grades are right.

7. After a change, let the judge grade the same answers twice with the new prompt. Put the old and the new grades into one file, with a column `judge` that says which prompt they're from, and run the script on it. Leave out `--scale` if the two scales differ. The number of grades that hold up can be compared between scales of any length, as long as the answers are the same ones. More is better. If the two ranges overlap, it may be luck.

## What it can't see

- Whether the grades are right. A judge can make the same mistake every time. Only grades from people show that.
- Whether the judge or the answers are the reason. If all answers are about equally good, no judge can tell them apart. Ten answers that are known to be bad help to find out.
- What the judge would do with another scale. Merging the grades it gave is a good guess, but step 7 is the test.
- Anything at temperature 0. The judge repeats itself then, and the grades seem to hold up perfectly. The report says so if no grade ever changed. Use grades from people in that case.

To see how often a judge picks the answer it was shown first, use judge-swap. For several judges that vote, use judge-panel.

## Example

`example/input.csv` holds 200 answers of an invented plant care assistant that an invented judge graded twice, from 1 to 5. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following step 6. To print the report again, run this inside `example`:

```bash
python ../scripts/judge_scale.py input.csv --scale 1-5
```
