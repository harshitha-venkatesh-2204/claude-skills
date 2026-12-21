# Judge swap check

Input: example/input-verdicts.csv. 380 judgments read. Columns: item = item, shown first = first, shown second = second, verdict = winner, run = run.
Pairs judged in both orders: 160, across 160 items.

## Verdict

The judge picked the same winner in both orders for 62.5% of pairs (100 of 160). In 22.5% the winner followed the order instead (36 pairs), and all of them went to the answer shown first (p < 0.001). The judge leans toward the answer shown first. A plain rerun in the same order also changed 16.7% of verdicts, so the judge is noisy even without a swap.

Which answer wins depends on the order: prompt-v2 wins 74.1% of the time when shown first, but 44.1% when prompt-v1 is shown first. Counting both orders, prompt-v2 wins 59.1% (95% interval 53.3% to 64.8%).

## What happened when the order was swapped

| Outcome | Pairs | Share |
| --- | ---: | ---: |
| Same winner both times | 100 | 62.5% |
| Tie both times | 0 | 0.0% |
| Answer shown first won both times | 36 | 22.5% |
| Answer shown second won both times | 0 | 0.0% |
| Tie in one order only | 24 | 15.0% |

## Lean toward one position

- Of the 296 verdicts that picked a winner, 66.2% went to the answer shown first (95% interval 62.7% to 69.7%). Every answer was shown first as often as second, so a judge with no lean sits near 50%.
- Of the 36 pairs where the winner followed the order, 36 went to the answer shown first and 0 to the answer shown second (exact sign test, p < 0.001).
- All 36 flips went the same way. Plain noise sends flips both ways, so these come from the lean.

## Reruns against swaps

- 60 pairs were judged twice in the same order. The two verdicts differed on 10 of them (16.7%). That is how much the judge changes its mind without any swap.
- On the same 60 pairs, swapping changed the verdict on 25 (41.7%), against 10 (16.7%) for the rerun: a difference of 25.0 points (95% interval 13.3 to 38.3, exact McNemar p < 0.001).
- Swapping changes clearly more verdicts than a plain rerun does. That extra is the order at work.
- With 16.7% of verdicts changing on a plain rerun, one verdict per order doesn't settle close calls. More judgments per order, or a lower temperature, would steady them.

## Effect on each comparison

Win rate of the answer that leads over both orders, with a tie counting as half a win. Shown first and shown second are its win rates in each order.

| Answer | Against | Pairs | Both orders (95% interval) | Shown first | Shown second | Same winner pairs only |
| --- | --- | ---: | --- | ---: | ---: | --- |
| prompt-v2 | prompt-v1 | 160 | 59.1% (53.3% to 64.8%) | 74.1% | 44.1% | 64.0% of 100 |

## By meeting_type

Descriptive only. Small groups vary by chance.

| meeting_type | Pairs | Winner followed the order | Of those, shown first won |
| --- | ---: | ---: | ---: |
| planning | 40 | 45.0% | 18 of 18 |
| standup | 40 | 20.0% | 8 of 8 |
| one-on-one | 40 | 15.0% | 6 of 6 |
| review | 40 | 10.0% | 4 of 4 |

## Read with care

- Every rerun repeats one of the two orders. When the judge leans, rerun noise differs between the orders, so the rerun numbers are rough.

## How this was computed

- Each judgment was matched with the judgment of the same item and the same two answers in the swapped order. When an order was judged more than once, the first judgment (lowest run, or first in the file) is used for the swap and the first two for the rerun comparison.
- The lean test is an exact sign test on the pairs whose winner followed the order. Without a lean, those flips go to the first and second positions equally often.
- Intervals are 95% percentile bootstrap intervals over items (seed 2026). The share of verdicts for the answer shown first resamples whole items, so several comparisons on one item stay together.
- Reruns against swaps uses an exact McNemar test on the pairs judged both ways.
- Win rates count a tie as half a win. Both orders uses one verdict from each order of every pair, so the position cancels out. Same winner pairs only drops every pair that changed, which also drops the close calls.
