# Judge self check

Input: example/input-verdicts.csv. 1440 judgments of 360 pairs, across 60 items. Columns: item = item, shown first = first, shown second = second, judge = judge, verdict = winner.

A judge has a stake in a pair when one of the two answers comes from its own model family.

## Verdict

**birch-large leans toward its own family.** On the 180 pairs with one birch answer, it gave that answer 73.3% of the wins, and judges with no stake gave it 60.0%. Given how noisy it is, it would give 58.1% with no lean, so the lean is +15.2 points (95% interval +9.2 to +21.1, p < 0.001 after correcting for 4 judges).

**dune-mini only looks like it favors its own family.** On the 180 pairs with one dune answer, it gave that answer 38.1% of the wins, and judges with no stake gave it 25.1%. But it's noisier than the other judges, and a judge like that would give 36.4% with no lean at all. What's left is +1.7 points (95% interval -5.8 to +9.1, p = 1.000 after correcting for 4 judges).

No clear lean: aster-large and cedar-large.

Counting only judges with no stake, the comparison that moves most is birch-large against cedar-large, from 66.7% to 59.2%. The lead changes hands in 1 of 6 comparisons (aster-large against birch-large), but the new lead is too close to call.

## Each judge on its own family

| Judge | Family | Pairs | Own answers win | Judges with no stake say | Signal | Expected with no lean | Lean in points (95% interval) | p |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| birch-large | birch | 180 | 73.3% | 60.0% | 0.81 | 58.1% | +15.2 (+9.2 to +21.1) | < 0.001 |
| dune-mini | dune | 180 | 38.1% | 25.1% | 0.43 | 36.4% | +1.7 (-5.8 to +9.1) | 1.000 |
| cedar-large | cedar | 180 | 39.4% | 44.2% | 0.86 | 40.2% | -0.7 (-7.3 to +5.8) | 1.000 |
| aster-large | aster | 180 | 75.0% | 70.7% | 0.86 | 75.8% | -0.8 (-7.3 to +5.7) | 1.000 |

Signal is how closely a judge's verdicts follow what the judges have in common, from 0 (coin flipping) to 1 (no noise of its own). Noise pulls every win rate a judge gives toward 50%, including its own family's. Expected with no lean is the share of wins a judge with that much noise would give its own family if it didn't favor it.

## What changes when no judge rules on its own family

| Answer | Against | Pairs | Every judge | Only judges with no stake (95% interval) | Change in points |
| --- | --- | ---: | ---: | --- | ---: |
| birch-large | cedar-large | 60 | 66.7% | 59.2% (50.1% to 68.3%) | -7.5 |
| aster-large | dune-mini | 60 | 82.7% | 88.8% (81.8% to 95.7%) | +6.0 |
| aster-large | birch-large | 60 | 54.0% | 49.6% (39.6% to 59.6%) | -4.4 |
| cedar-large | dune-mini | 60 | 62.3% | 65.4% (55.8% to 75.0%) | +3.1 |
| birch-large | dune-mini | 60 | 71.5% | 70.4% (60.0% to 80.9%) | -1.0 |
| aster-large | cedar-large | 60 | 74.6% | 73.8% (65.0% to 82.5%) | -0.8 |

Win rate of the answer that leads with every judge counted, a tie counting as half a win.

## Families

- aster: answers aster-large; judges aster-large
- birch: answers birch-large; judges birch-large
- cedar: answers cedar-large; judges cedar-large
- dune: answers dune-mini; judges dune-mini

## Read with care

- Families were read from the start of each name. Check the list above, and correct a wrong one with --family name=family.
- A lean means the judge sides with its own family more than the others do. The judge may recognize its own writing, but a style or length the family shares gives a lean too, and so does grading badly on the questions its own family got wrong (up to about 5 points in simulations).

## How this was computed

- Several judgments of one pair by one judge (both orders, or reruns) are averaged first, so each judge counts once per pair. A tie is half a win.
- Signals come from how often every two judges from different families agree on the same pairs, beyond what their win rates alone would give.
- With the signals fixed, one model is fitted to all the verdicts: an edge for each pair of answers, and a lean toward its own family for each judge with a stake. The lean in points is the share of wins the judge gave its own family, less the share the model expects without the lean.
- Intervals come from repeating all of this without one group of items at a time (60 groups), so verdicts on one item stay together. The p values are corrected for the number of judges with Holm's method.
