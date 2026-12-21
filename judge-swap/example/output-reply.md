The order changes a lot of verdicts here. The judge kept the same winner in both orders for 100 of the 160 meetings (62.5%). For 36 meetings (22.5%) the winner followed the order instead, and every one of those went to the answer shown first (p < 0.001). Of all the verdicts that picked a winner, 66.2% went to the answer shown first (95% interval 62.7% to 69.7%). A judge with no lean would sit near 50%.

Some of the change is plain noise. On the 60 meetings judged twice with prompt-v1 shown first, the judge changed its verdict on 10 (16.7%). Swapping changed 25 of the same 60 (41.7%), so the swap adds 25 points on top of rerun noise (95% interval 13.3 to 38.3 points, p < 0.001). All the reruns used one order, so take that split as rough.

The order decides the winner. prompt-v2 wins 74.1% of the time when it's shown first, but only 44.1% when prompt-v1 is, so prompt-v1 comes out ahead in that order. Counting both orders, prompt-v2 wins 59.1% (95% interval 53.3% to 64.8%). A result from either order alone would have been misleading. Close calls that the judge settled by position count as half a win each way, so the real gap between the prompts may be a little larger than that.

Planning meetings flipped most: 18 of 40, against 4 to 8 of 40 for the other meeting types. That table only describes the data, so I'd test the difference before acting on it, for example with slice-check on the pairs file.

The file has no meeting text or summaries, so I couldn't look at what the flipped pairs have in common. With the summaries in the file, I'd write the pairs file and read the flipped ones.

Next steps: report prompt-v2's win rate over both orders with its interval. Try another judge prompt or model on the same 160 meetings and run this check again. Since 16.7% of verdicts change on a plain rerun, two or three judgments per order would also steady the close calls.
