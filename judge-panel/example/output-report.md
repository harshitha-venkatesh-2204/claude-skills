# Judge panel

`example/input-verdicts.csv`: 600 items with a human label and a verdict from each of 5 judges.

## Verdict

**Three judges are enough: aster-large, birch-large and cedar-large.** The best three are right on 93.7% of the items they weren't picked on, against 93.7% for the majority vote of all five (0.0 points, 95% interval -1.3 to +1.4). It saves two of every five judge calls.

The best single judge is clearly behind the full panel: 86.9% against 93.7% (-6.8 points, 95% interval -8.9 to -4.8).

**The five judges are worth about 2.8 independent votes** (95% interval 2.4 to 3.2), because they are marked wrong on the same items. With mistakes that had nothing in common, the majority vote would be right on 97.1%.

**aster-large and aster-mini are close to copies.** When aster-large is wrong, aster-mini is wrong too 83.1% of the time, against 12.5% overall. Wrong human labels can't explain that, because they would tie all the judges together and not just these two.

**Have these 13 items checked by a person.** On each, all five judges agree on a label the human didn't give. With unrelated mistakes that would happen on less than one item. Either the judges share a blind spot or the human label is wrong, and this file can't tell which. Wrong labels alone would explain the rest of the overlap if about 20 of the 600 human labels (3.4%) were wrong, and the panel would then be worth about 3.9 votes.

## Each judge

| Judge | Right | 95% interval | Mistakes |
| --- | ---: | --- | ---: |
| aster-large | 88.2% | 85.3% to 90.5% | 71 |
| aster-mini | 87.5% | 84.6% to 89.9% | 75 |
| birch-large | 87.0% | 84.1% to 89.5% | 78 |
| cedar-large | 84.2% | 81.0% to 86.9% | 95 |
| dune-mini | 75.2% | 71.5% to 78.5% | 149 |
| All five, majority vote | 93.7% | 91.4% to 95.4% | |

Always answering "pass" would be right on 56.7%.

## Smaller panels

| Judges | Best panel of that size | Right on held out items | Against the full panel (95% interval) | Reading | Picked in |
| ---: | --- | ---: | --- | --- | ---: |
| 1 | aster-large | 86.9% | -6.8 (-8.9 to -4.8) | worse | 56% |
| 2 | aster-large, aster-mini | 87.2% | -6.5 (-8.3 to -4.6) | worse | 55% |
| 3 | aster-large, birch-large, cedar-large | 93.7% | 0.0 (-1.3 to +1.4) | good enough | 76% |
| 4 | aster-large, birch-large, cedar-large, dune-mini | 92.1% | -1.6 (-2.7 to -0.4) | worse | 53% |
| 5 | everyone | 93.7% | | | |

The panel shown is the best one on all the items. The score comes from picking the best panel on a random half of the items and scoring it on the other half, over and over, so luck in the picking doesn't count. Picked in says how often this exact panel won the picking. A low number means that others do about as well.

## Shared mistakes

| Judges wrong on the same item | Items | With mistakes that had nothing in common |
| ---: | ---: | ---: |
| 0 | 301 | 255.4 |
| 1 | 200 | 239.8 |
| 2 | 61 | 87.6 |
| 3 | 19 | 15.7 |
| 4 | 6 | 1.4 |
| 5 | 13 | 0.0 |

| Judge | Judge | Error correlation | Second wrong when the first is | First wrong when the second is |
| --- | --- | ---: | ---: | ---: |
| aster-large | aster-mini | 0.78 * | 83.1% | 78.7% |
| aster-mini | birch-large | 0.21 | 32.0% | 30.8% |
| aster-large | cedar-large | 0.21 | 36.6% | 27.4% |
| aster-large | birch-large | 0.18 | 29.6% | 26.9% |
| aster-mini | cedar-large | 0.17 | 32.0% | 25.3% |
| birch-large | cedar-large | 0.16 | 30.8% | 25.3% |
| birch-large | dune-mini | 0.09 | 34.6% | 18.1% |
| aster-mini | dune-mini | 0.09 | 34.7% | 17.4% |
| aster-large | dune-mini | 0.08 | 33.8% | 16.1% |
| cedar-large | dune-mini | 0.06 | 30.5% | 19.5% |

\* clearly more alike than the other pairs, given how accurate the two judges are.

## Read with care

- The human labels are taken as right. Every wrong one makes the judges look worse and more alike than they are.

## How this was computed

- Right means that the verdict is the human label. A tied vote counts as a coin flip between the tied labels.
- A panel counts as good enough when the low end of its interval is less than 2 points behind the full panel. The smallest one that passes is chosen, unless a larger one is clearly ahead of it by more than that. Picking on half the items is a little harder than picking on all of them, so the scores lean low.
- Independent votes are k / (1 + (k - 1) * r), where k is the number of judges and r the mean correlation between two judges' mistakes.
- A wrong human label makes every judge that was right look wrong on the same item, which ties the most accurate judges together the most. Two judges count as close to copies only when their correlation is clearly more than 0.1 above what the other pairs lead one to expect, with p values corrected for the number of pairs (Holm).
- Intervals come from the spread between items.
