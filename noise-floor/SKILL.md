---
name: noise-floor
description: Measures how much an eval score moves when nothing changes. Reads two or more reruns of the same eval on the same items and reports the gap that reruns alone can open, the items that flipped, pass@k and pass^k, and whether one run is unlike the others. Use it whenever someone has repeated runs of an LLM, agent or judge eval (trials, epochs, seeds, nightly runs) and asks how noisy it is, which items are flaky, how big a change must be to mean anything, how many runs to average, or why a score moved when nothing changed.
---

# Noise floor

Run an eval twice without changing anything and the score still moves. A model samples a different answer, or a judge grades the same answer differently. Before a change gets called an improvement, it helps to know how far the score moves on its own. This skill splits the work in two. A script lines the runs up item by item and does the arithmetic. You explain what it found and look at the items that flip.

## What you need

- **Results for each item from two or more runs of the same setup.** Same items, model, prompt, grader and settings. Three to five runs is a good start. A score can be 0/1, true/false, pass/fail, or any number, such as a judge score from 1 to 5.
- **One of three layouts**, in CSV or JSON lines:
  - one file per run, each with an id and a score
  - one table with a row per item per run and a column that names the run
  - one table with a row per item and a column per run

If the person has only the overall score of each run, ask for the results per item. Overall scores can't show which items flip, and a handful of them gives only a rough idea of the spread.

If the runs differ in setup (a new prompt in one of them, another model), this is a comparison, not a noise measurement. Say so and compare them item by item with a paired test instead; the eval-compare skill does one. If each of two setups was run several times, run this skill on each setup's runs separately.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/noise_floor.py run1.csv run2.csv run3.csv
   ```

   - One table with a row per item per run: `--table results.csv --run-col run`. A run column called run, trial, epoch, seed, attempt or repeat is found without `--run-col`.
   - One table with a column per run: `--table results.csv --run-cols run_1,run_2,run_3`. Without `--run-cols`, every column of numbers except the id is read as a run, and the report lists the ones it used. Check that list, because a column of latencies or costs would be read as a run too.
   - `--id` names the id column when it isn't called id and isn't the first column. `--score` names the score column when a file has more than one column of numbers.
   - `--threshold 4` counts a score of 4 or more as a pass, for judge scores that people read as pass or fail.
   - `--drop-run NAME` leaves one run out.
   - `--json` prints the same result as JSON.

   The script stops with a message when a column is missing, a cell holds something that isn't a score, an item appears twice in one run, or no item was scored in every run. Fix the input and run it again rather than working around it.

2. Read the verdict. Two cases change what you say first:

   - **A run stands out.** The report names a run that is unlike the others. Don't quote the noise numbers yet: something probably differed in that run, such as errors, timeouts, empty answers, a rate limit, a different model behind the same name, or a changed setting. Look at that run's logs or outputs if you have them and say what you find. If the run had a fault, run the script again with `--drop-run` and report both.
   - **No item changed.** The eval looked stable over these runs, but a few runs can miss rare flips. Give the number of runs, and the line from the report on what rare flips could hide.

3. Tell the person, in this order:

   - The noise floor in one sentence, with the item count: "With one run on each side, reruns alone can move the pass rate by up to 4.2 points on these 200 items." Then the row of the gap table for the number of runs they plan to average, or the rows for 3 and 5 runs if they haven't said.
   - What it means for decisions. A change smaller than the gap, measured with that many runs per side, can come from reruns alone. If they mentioned a gain or a drop, say which side of the gap it falls on.
   - The items that flip: how many changed, and how often two runs disagree. For pass/fail scores, give pass^k for all the runs next to the pass rate of a single run, because an item the setup passes only some of the time is less dependable than the average suggests. Name the items that flip most: for pass/fail scores, the ones that passed about half the runs; for other scores, the top of the list, where the ranges are widest.
   - Where the spread comes from (the ICC), and the most that more runs per item can narrow the interval around the overall score. When that limit is small, more items help that interval more than more runs.
   - Anything under "Read with care".

4. If the items' text, outputs or grader notes are available, read a few of the items that flip most and say what they share. Common causes: an ambiguous question, a reference answer that is wrong or too strict, a rubric that leaves the judge room, an answer that depends on timing or a live source. Keep it to what the items show. A pattern in three items is a lead to check, not a finding.

5. If the person is deciding how many runs to do from now on, use the gap table: the smallest number of runs per side whose gap is below the smallest change worth acting on. Doubling the items shrinks that gap as much as doubling the runs does, and only more items keep narrowing the interval around the overall score.

Words to avoid: don't call an item flaky after one change in two runs; say it changed. Don't say the eval "is" noisy or stable in general. The numbers hold for these items, this setup and this many runs.

## What the script does not do

Say these when they matter.

- It measures how much one setup moves when rerun on these items. It doesn't tell whether the grader is right, or whether two different setups differ.
- The gap table assumes the other setup is about as noisy as this one. If it is noisier, the real gap is wider.
- The count of items that changed grows with the number of runs. Compare evals by how often two runs disagree, not by that count.
- With several runs, one run is always the furthest from the rest. It is flagged only when the run test says the runs are more spread out than item flips would make them.
- Runs served from a response cache replay the same answers, so they show no noise. Check that caching was off for the reruns.
- With fewer than about 30 items, every number is rough, and the report says so.

## Example

`example/input-runs.csv` is an invented 200-item pass/fail eval, run five times with nothing changed. `example/output-report.md` is what the script printed for it, and `example/output-reply.md` is the answer written by following steps 2 to 5.
