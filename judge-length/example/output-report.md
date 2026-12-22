# Judge length check

Input: example/input-verdicts.csv. 200 judgments used, across 200 items. Columns: item = item, shown first = first, shown second = second, verdict = winner, lengths = first_words and second_words, human verdict = human_winner.

## Verdict

The judge picked the longer answer in 74.2% of the 186 verdicts that picked a winner between answers of different lengths (95% interval 68.3% to 80.1%). A judge that ignores length, on answers whose quality has nothing to do with their length, sits near 50%.

On the 102 of those pairs that humans also judged, the humans picked the longer answer in 56.9% and the judge in 76.5%. Where the two picked different winners, the judge chose the longer answer in 24 of 28 (p < 0.001). The judge leans toward length more than the humans do.

At equal length, thorough would win about 53.9% against brief (95% interval 41.5% to 66.0%), against the 72.2% it won as judged. Its lead may come from length.

## Longer answer's win rate by length gap

| Longer answer is | Verdicts | Longer won | Human verdicts | Humans picked longer |
| --- | ---: | ---: | ---: | ---: |
| Under 1.25 times as long | 14 | 64.3% | 9 | 66.7% |
| 1.25 to 1.5 times | 22 | 72.7% | 12 | 50.0% |
| 1.5 to 2 times | 37 | 56.8% | 22 | 40.9% |
| 2 times or more | 113 | 81.4% | 66 | 59.1% |

A judge that rewards length picks the longer answer more often as the gap grows. Bands with few verdicts vary by chance.

## Against human verdicts

- 120 judgments have a human verdict too. The judge and the humans picked the same outcome in 75 of them (62.5%).
- On the 102 where both picked a winner and the lengths differ, the judge picked the longer answer 19.6 points more often than the humans did (95% interval 9.8 to 28.4 points).
- Of the 28 where they picked different winners, the judge took the longer answer in 24 and the humans in 4 (exact McNemar, p < 0.001). Without a difference in taste for length, these disagreements go both ways equally.

## Each comparison at equal length

Win rate of the answer that leads as judged, with a tie counting as half a win.

| Answer | Against | Judgments | As judged | At equal length (95% interval) | Its answer longer in | If twice as long | If half as long |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| thorough | brief | 200 | 72.2% | 53.9% (41.5% to 66.0%) | 93.5% | 71.3% | 35.6% |

If twice as long and if half as long are the fitted win rates when its answer is twice or half as long as the other one.

## Lengths

| Answer | Judgments | Median length (words) | Longer of the two in |
| --- | ---: | ---: | ---: |
| thorough | 200 | 121 | 93.5% |
| brief | 200 | 53 | 6.0% |

## Read with care

- 1 judgment compares answers of exactly the same length and doesn't count toward the longer answer's win rate.
- 13 tied verdicts between answers of different lengths don't count toward the longer answer's win rate.
- At equal length removes any real value the extra length added, along with the judge's taste for it. Read it as a bound, not as the true gap between the answers.
- thorough's answer was the longer one in 93.5% of its judgments against brief, so the fit reaches equal length from few pairs near it and the interval is wide.

## How this was computed

- Lengths are the numbers in the length columns (words).
- The longer answer's win rate counts verdicts that picked a winner between answers of different lengths. Its interval is a 95% percentile bootstrap over items (seed 2026), so several judgments of one item stay together.
- The comparison with humans uses the judgments where both the judge and the humans picked a winner and the lengths differ, with an exact McNemar test on the ones where they disagree.
- At equal length: for each pair of answers, a logistic fit of the judged outcome (a tie counts as half) on the log of the length ratio, read at a ratio of 1. Its interval comes from a sandwich variance clustered by item. This follows the idea of length-controlled AlpacaEval without its per question term.
