# Noise floor report

Runs: `example/input-runs.csv`, one column per run: `run_1`, `run_2`, `run_3`, `run_4`, `run_5`.

200 items were scored in all 5 runs. Scores are pass/fail.

## Verdict

**Reruns alone move the pass rate by up to 4.2 points between two single runs** (95% of the time, on these items). 36 of 200 items changed result at least once across the 5 runs, and two runs disagree on 9.1% of items on average. No run stands out from the others (p = 0.182).

## Run scores

| Run | Pass rate | Gap to the other runs |
| --- | --- | --- |
| run_1 | 71.5% | -0.6 points |
| run_2 | 74.0% | +2.5 points |
| run_3 | 69.0% | -3.8 points |
| run_4 | 73.0% | +1.2 points |
| run_5 | 72.5% | +0.6 points |

The runs range from 69.0% to 74.0% (5.0 points), with a standard deviation of 1.9 points. Item flips alone would give about 1.5 points. That range is wider than the 95% gap of 4.2 points in the next table. With 10 pairs of runs this can happen by chance, and the run test finds nothing unusual.

## How far reruns alone move the score

| Runs averaged per side | Gap reruns alone can open (95%) |
| --- | --- |
| 1 | 4.2 points |
| 2 | 3.0 points |
| 3 | 2.4 points |
| 5 | 1.9 points |
| 10 | 1.3 points |

A difference between two setups smaller than this, with this many runs on each side, can come from reruns alone, even on the same items. This assumes the other setup is about as noisy as this one.

## Items that changed

- Passed 4 of 5 runs (8): q046, q052, q065, q069, q111, q140, q156, q163
- Passed 3 of 5 runs (11): q011, q043, q057, q095, q110, q128, q134, q146, q151, q162, q180
- Passed 2 of 5 runs (8): q015, q036, q127, q131, q147, q175, q181, q196
- Passed 1 of 5 runs (9): q005, q045, q092, q096, q133, q139, q160, q185, q186

The other 164 gave the same result in every run: 126 always passed and 38 always failed.

## Consistency across runs

| k | pass@k: at least one of k runs passes | pass^k: all k runs pass |
| --- | --- | --- |
| 1 | 72.0% | 72.0% |
| 2 | 76.5% | 67.5% |
| 3 | 78.8% | 65.2% |
| 4 | 80.1% | 63.8% |
| 5 | 81.0% | 63.0% |

pass^k counts an item only when every one of k runs passes it. The gap between the two columns is the share of items the setup gets right only some of the time.

## Where the spread comes from

- Reliability of a single run (ICC): 0.78. Of the spread between item scores in one run, 78% is a stable difference between items and 22% is rerun noise.
- Averaging more runs per item can make the interval around the overall score at most 12% narrower than one run does. To narrow it further, add items.

## How this was computed

- Items were lined up by id (`id`). Only items scored in every run are used.
- Rerun noise is the variance of each item's scores across the runs, averaged over items. From reruns alone, one run's score has a standard deviation of the square root of (that variance / items).
- The gap table is 1.96 x the square root of (2 x rerun noise / (items x runs per side)): 95% of the differences between two equally noisy setups fall inside it when nothing but the reruns differ.
- The run test shuffled each item's scores across the runs 10,000 times (seed 2026) and counted how often the run scores spread as far apart as they did.
- pass@k and pass^k use all 5 runs: for an item that passed c times, pass^k is C(c, k) / C(5, k) and pass@k is 1 - C(5 - c, k) / C(5, k).
- ICC is the one-way intraclass correlation, ICC(1). The narrowing limit is 1 - the square root of ICC, from the variance ceiling in Zhou et al. (2026), arXiv:2606.00920.
