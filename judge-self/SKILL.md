---
name: judge-self
description: Checks whether LLM judges favor answers from their own model family, using pairwise verdicts from several judges on the same pairs. Compares each judge with the judges that have no stake in the pair, separates a real lean from a judge that is only noisier than the others, and shows each comparison without the judges that had a stake in it. Use it whenever a model judges its own or a sibling model's answers, when someone asks about self preference or whether GPT, Claude or Gemini judges favor themselves, when judges from different makers disagree on who wins, or when picking judges for a model comparison.
---

# Judge self

A model that judges answers from its own family may side with them. The obvious check is to compare its win rates with those of other judges, but that check accuses the wrong ones. A noisy judge pulls every win rate toward 50%, so a weak model that judges carelessly seems to favor its own losing answers. This skill splits the work in two. A script measures each judge's noise from how often it agrees with the others, works out what that noise alone would give the judge's own family, and reports what's left. You explain what that means for the person's comparison.

## What you need

- **One row per judgment**: the item, the model behind the answer shown first, the model behind the answer shown second, the judge and its verdict. CSV or JSON lines. Arena style exports with model_a, model_b, judge_model and winner work as they are.
- **The same pairs judged by several judges.** A judge has a stake in a pair when its own family wrote one of the two answers. Each pair needs at least one judge without a stake, and telling noise from a lean takes judges from three families or more.
- **Human verdicts, if there are any**, as extra rows with judge = human. People never have a stake, so they help most when there are only two or three families.
- **At least 30 pairs with a stake for each judge.** That's the least the script accepts. With four models and 60 questions (180 pairs with a stake per judge) it finds a lean of about 13 points nine times in ten. A lean of 6 or 7 points takes about 200 questions.

Verdicts can be first, second or tie; A, B or tie; 1, 2 or 0; the A>B style; or the name of the winning answer. Name each answer after the model that wrote it. Answers named A and B (or 1 and 2) are refused, because those names read as positions. If the answers are named after prompts or versions, ask which model wrote each one.

If only one judge's verdicts exist, stop here: no script can tell a biased judge from better answers without another opinion. Offer two ways out. Have two judges from other families judge the same pairs, or have people judge about 100 of them.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/judge_self.py verdicts.csv --cases-out cases.csv
   ```

   - Columns are found by name. Otherwise name them with `--item`, `--first`, `--second`, `--judge` and `--verdict`.
   - `--family name=family` gives a model's family when its name doesn't show it. Repeat it for each name. A tuned model belongs to the family it was tuned from.
   - `--cases-out` lists the pairs where a judge took its own family's answer against every judge with no stake. Step 4 uses it.
   - `--json` prints the same result as JSON.

   The script stops with a message when it can't find a column, can't read a verdict, has fewer than 10 items, finds no judge that can be checked, sees a verdict column with only 0 and 1, or finds an answer named like a verdict. Fix the input and run it again rather than working around it.

2. Read the Families list in the report first. Families are guessed from the start of each name (claude-opus-5-5 is claude, o3-mini is gpt), and one wrong guess changes every number. If one is wrong, run it again with `--family`.

3. Tell the person, in this order:

   - Which judges lean toward or against their own family, and by how much: the share of wins they gave it, the share expected with no lean, and the lean with its interval.
   - Which judges only look like they do. Say plainly that their noise explains the gap, because the raw win rates suggest otherwise and someone may already believe them.
   - Which comparisons change when no judge rules on its own family, above all any where the lead changes hands, and whether the new lead is clear.
   - For a judge without a clear lean, that this doesn't prove there is none. The interval shows how large a lean could still be hiding.
   - If the report says "gap only", that the file can't separate a lean from noise, and that verdicts from a third family or from people on the same pairs would.
   - Anything under "Read with care".

4. For a judge that leans, look at its rows in `cases.csv`. If the answers' texts are available, read a few and say in a sentence or two what its family's answers have in common there: a format, a length, a tone. Check as well whether they are questions its own family got wrong, because a judge that can't solve a question often can't grade it either, and that alone gives a small lean. Keep to what the texts show. If they aren't available, say which file would let you do this.

5. Suggest the next step:

   - Report the win rates from judges with no stake, which the report already gives. This is worth doing even when no lean was found.
   - If only one judge can be used, pick it from a family that isn't being compared.
   - A judge with a low signal adds noise more than information. Drop it or replace it with a stronger one.
   - If a judge leans, find out whether it follows length or position before blaming its family. The judge-length and judge-swap skills check those, if installed.

## What the script does not do

Say these when they matter.

- It compares judges with each other, not with the truth. A taste that all the judges share stays hidden, and only human verdicts can show it.
- It says how much a judge leans, not why.
- It gives each judge one noise level for all questions. A judge that grades badly on the very questions its own family got wrong shows a lean it doesn't have, worth up to about 5 points in simulations. Be careful with a lean that small.
- It works on pairwise verdicts, not on scores.

## Example

`example/input-verdicts.csv` holds 1,440 invented verdicts. Four models with made up names answered 60 questions, and each also judged every pair of answers. The data were made so that birch-large favors its own answers, dune-mini is a careless judge that favors nobody, and the other two are fair. `example/output-report.md` is what the script printed, and `example/output-reply.md` is the answer written by following steps 2 to 5.
