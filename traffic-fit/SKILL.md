---
name: traffic-fit
description: Works out what an eval score would be on the real mix of requests, from the results of each question and a count or log of what people really ask. Counts every kind of question as often as people ask for it, gives each score an honest range, says whether the same model still wins, which requests no question covers, and which questions to write next. Use it whenever someone has eval results and also logs, tickets or counts of real requests, when a model that does well in its eval disappoints its users, when someone asks whether an eval set or benchmark is representative, wants to pick a model for their own traffic, needs a weighted score, or asks which test cases to add first.
---

# Traffic fit

An eval set is hardly ever spread like the requests that come in. The topics that are easy to write questions for get many. The topic that fills the inbox may have five. So the score belongs to a mix that nobody sends, and it can be far off without a single wrong label.

This skill counts every kind of question as often as people ask for it. That is easy. The hard part is that the kinds that matter most often have the fewest questions, so the new score is less certain than the old one. The script says how much less, whether that is enough to pick a model, and which questions would help most. It doesn't call any model.

## What you need

- The results, one row per question and model, with the question's id, its kind (topic, intent, category) and the result: right or wrong, or a score from 0 to 1. Several runs of a question are fine. It takes 10 questions or more.
- How often people ask for each kind: a table with counts or shares, or a log with one row per request and its kind.
- The same kinds in both files. If the requests have none yet, step 2 gives them some.

## Steps

In the commands, SCRIPT stands for the path to `scripts/traffic_fit.py` in this skill's folder. Run them in the folder that holds the person's files.

1. Look at the header and a few rows of both files. List the kinds of both with their counts. If the two use other names for the same thing, note which belong together. Find out where the requests come from: which days, which users, and whether anything was filtered out.

2. If the requests have no kinds yet, sort a sample of them:

   - Pick 300 or more at random, from several whole weeks. The last hour before the export isn't a sample.
   - Write one line for each kind of the eval that says what belongs there. Read every picked request and give it one kind, or `other` when none fits. Don't bend a request to make it fit.
   - Save it as a CSV with the columns `request` and `kind`, with an id and not the text of the request.
   - Show the person 20 of them, picked at random, with the kind you gave. If more than one or two are wrong, make the lines clearer and sort again.

3. Run the script:

   ```bash
   python SCRIPT results.csv traffic.csv --base current --weights weights.csv > report.md
   ```

   - `--base` is the model in use now, or the one that the person wants to compare with. Leave it out if there is none.
   - `--weights` writes what each question has to count, for an eval tool that can weigh its questions.
   - The script finds the columns by their names and by what is in them. If it takes a wrong one, name it with `--kind`, `--traffic-kind`, `--count`, `--id`, `--model` or `--result`. For kinds that need two columns, use `--kind topic,language`.
   - `--add 30` plans for 30 new questions instead of 50.

4. Before you use any number, read the notes at the top of the report:

   - If two names mean the same kind, run it again with `--same "refund=refunds"`.
   - If a large share of the requests has no question, the scores say nothing about those. Look at what they are.
   - If a kind with much traffic has fewer than 5 questions, say that its score is a guess.

5. Tell the person, in this order:

   - What the score is on the real mix, next to the one from the eval, with its range. If there are several models, who is ahead and whether that is clear. When the range includes 0, there is no winner yet, whatever the order in the table.
   - What makes the difference, in one or two sentences: which kinds people ask for more than the eval does, and how the models do there. The last column of the table by kind shows where most real failures would come from.
   - Which requests no question covers, and how many.
   - Which questions to write next, with the numbers from the report, and what that would do for the range.
   - What only they can answer, such as whether those weeks were typical.

6. When there are new questions, run them for every model, add the rows to the results and run the script again. New questions have to be picked at random among the real requests of their kind. If you only take the ones that went wrong, that kind looks worse than it is.

## What it can't see

- Whether the questions of a kind are as hard as the real requests of that kind. People write longer, vaguer and stranger things than most evals do. The only cure is to take questions from real requests.
- Differences inside a kind. If short and long documents are both `summaries` and the traffic has mostly long ones, split the kind, or use a second column.
- Whether the requests in the file are typical, or were sorted into the right kinds.
- Questions that belong together. Ten questions about one document count as ten here, so the ranges come out too narrow.

To find out which kinds fail more often in the first place, use the slice-check skill. If the file has runs that crashed or timed out, use lost-runs before this one.

## Example

`example/input-results.csv` holds the results of two invented models, `current` and `new`, on 200 questions for the help assistant of a public library. `example/input-requests.csv` has 1,200 invented requests to it, already sorted by topic. `example/output-report.md` is what the script printed, `example/weights.csv` is what each question has to count, and `example/output-reply.md` is the answer written by following step 5. To print the report again, run this inside `example`:

```bash
python ../scripts/traffic_fit.py input-results.csv input-requests.csv --base current --weights weights.csv
```
