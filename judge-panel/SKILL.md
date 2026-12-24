---
name: judge-panel
description: Checks a panel of LLM judges against human labels. Says which judges to keep and whether a smaller panel or a single judge does as well as the majority vote of all of them, scored on items they weren't picked on, how many independent votes the panel is really worth, which judges are close to copies of each other, and whether wrong human labels could be what makes them look alike. Use it whenever someone runs several LLM judges and takes a majority vote, asks how many judges they need or which ones to drop, wonders if a judge panel or jury beats one judge, wants to cut the cost of judge calls, or trusts a verdict because all the judges agree.
---

# Judge panel

Several LLM judges with a majority vote feel safer than one judge. Often they aren't, because the judges are wrong on the same items, and a vote can't fix a mistake that most of the voters make. This skill splits the work in two. A script compares every possible panel with the full one and measures how much the judges' mistakes have in common. You explain which judges to keep, and what a person has to check before anyone relies on it.

There's a trap in it. Wrong human labels look just like shared mistakes: when a label is wrong, every judge that was right gets marked wrong, all on the same item. Five judges with unrelated mistakes, right 78% to 90% of the time, look like three once 4% of the human labels are wrong. So the script also says how many wrong labels would explain what it sees.

## What you need

- **Verdicts from three to ten judges on the same items, and a human label for each of those items.** Either one row per item, with a column for each judge and one for the human label, or one row per judgment, with the item, the judge and the verdict, and the human labels as rows with judge = human. CSV or JSON lines.
- **Labels, not scores.** Pass or fail, A or B or tie, or a few categories, in the same words for judges and people. If the judges gave scores, ask which score counts as a pass and convert them first.
- **At least 50 labeled items, and better 200 to 600.** With 50 the script runs but can hardly tell panels apart. Showing that a smaller panel stays within 2 points of the full one usually takes several hundred.

If there are no human labels, stop here. Without them, judges that are right together look the same as judges that are wrong together. Offer to draw 200 items at random for people to label. Don't pick the ones the judges disagree on, because that would skew every number.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/judge_panel.py verdicts.csv --cases-out cases.csv --relabel-out relabel.csv
   ```

   - Items, judges and human labels are found by name. Otherwise `--truth` names the column or the judge with the human labels, `--judges a,b,c` names the judges, and `--item`, `--judge` and `--verdict` name the other columns.
   - `--group` names a column that ties rows together, such as the chat or the question that several answers came from. Use it whenever there is one, or the intervals come out too narrow.
   - `--margin` is how many points a smaller panel may be behind and still count as good enough (2 by default).
   - `--balanced` gives every label the same weight. Use it when the label that matters is rare, such as failures.
   - `--cases-out` lists the items where most judges disagree with the human label. `--relabel-out` writes the blind list for step 4. `--json` prints the result as JSON.

   The script stops with a message when it can't find the human labels, has fewer than three judges or 50 items, sees scores instead of labels, or finds that judges and people use different words. Fix the input and run it again rather than working around it.

2. Look at the list under "Each judge" first. If something there isn't a judge, such as a second person, or a judge is missing, run it again with `--judges`.

3. Tell the person, in this order:

   - Which judges to keep: that panel's score on items it wasn't picked on, the full panel's score, the difference with its interval, and the calls it saves. If the report says to keep them all for now, say that no smaller panel was shown to be as good yet, which isn't the same as worse, and how many labeled items would settle it.
   - Whether one judge alone would do.
   - How many independent votes the panel is worth, in plain words, and which judges are close to copies. One of two copies is enough.
   - What could be behind the rest of the overlap: wrong human labels, hard items or a blind spot the judges share, as far as the report can tell.
   - Anything under "Read with care".

4. If the report wants items checked, get them a second look. Don't settle them yourself: you are a language model like the judges, so you may share their blind spot, and siding with them would prove nothing.

   - `relabel.csv` holds those items mixed with at least as many others, in random order, so that nobody can tell which are which. Add each item's text if you have it. Don't add the human label or any verdict.
   - Ask a person to fill in the label column, best someone who didn't label them the first time.
   - Run the script again with `--relabeled relabel.csv` next to the same verdicts, and report what changed.

5. Suggest the next step:

   - Use the smaller panel if the report supports one, and keep the labeled items to test any new judge the same way.
   - To make a panel stronger, add a judge that makes different mistakes, from another family or with another prompt, and check that the number of independent votes goes up. One more judge of the same kind adds little.
   - Don't report agreement among the judges as confidence when the panel is worth few votes.
   - If a judge does badly, the judge-swap, judge-length and judge-self skills check whether it follows position, length or its own family, if installed.

## What the script does not do

Say these when they matter.

- It takes the human labels as right. It can say how many wrong ones would explain the overlap, not which ones they are.
- It can't tell a blind spot that all the judges share from wrong human labels. Only a second look can.
- It counts a plain majority vote, and a tie as a coin flip. It doesn't give some judges more weight than others.
- It speaks for items like the ones in the file. Other kinds of items need labels of their own.

## Example

`example/input-verdicts.csv` holds 600 invented answers, each marked pass or fail by a person and by five judges with made up names. The data were made so that aster-mini mostly repeats aster-large, the other judges' mistakes have nothing in common, and 4% of the human labels are wrong. `example/output-report.md` is what the script printed, `example/output-relabel.csv` is the blind list, and `example/output-reply.md` is the answer written by following steps 2 to 5.
