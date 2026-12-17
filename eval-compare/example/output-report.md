# Eval comparison

Runs: baseline `example/input-baseline.csv` (column `passed`), candidate `example/input-candidate.csv` (column `passed`).

200 items were scored in both runs. Scores are pass/fail.

| | Baseline | Candidate | Difference |
| --- | --- | --- | --- |
| Pass rate | 72.0% | 76.0% | +4.0 points |
| 95% interval for the difference | | | -1.0 to +9.0 points |

**Verdict: no clear difference.** The interval includes zero, so this eval cannot tell the two runs apart (p = 0.169, exact McNemar test).

## What changed

- 17 items went from fail to pass and 9 from pass to fail. The other 174 gave the same result in both runs.

## How big a gap this eval can see

- On these 200 items, the smallest gap it would catch 8 times in 10 is about 7.1 points.
- To settle a gap of 4.0 points, it would need about 630 items.

## Items that changed

- Fail to pass (17): q003, q005, q018, q029, q039, q047, q049, q051, q073, q081, q112, q118, q125, q146, q151, q156, q159
- Pass to fail (9): q046, q059, q071, q072, q082, q171, q172, q177, q192

## How this was computed

- Items were paired by id (`id`).
- The interval is a paired bootstrap: 10,000 resamples of the items, seed 2026, 2.5th and 97.5th percentiles.
- The p-value is an exact McNemar test on the 26 items that changed.
- "Catch 8 times in 10" is 2.8 bootstrap standard errors: a two-sided 5% test with 80% power.
