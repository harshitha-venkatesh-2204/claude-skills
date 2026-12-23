One of the four judges favors its own model: birch-large. In the 180 pairs that include its own answer, it gave that answer 73.3% of the wins. A judge as noisy as birch-large would give it 58.1% without a lean, so the lean is 15.2 points (95% interval 9.2 to 21.1, p < 0.001).

dune-mini looks guilty too, but the numbers don't support it. It gave its own answers 38.1% of the wins where the judges with no stake gave them 25.1%. It's also a much noisier judge than the rest (signal 0.43, against 0.81 to 0.86), and noise alone would bring its own answers to 36.4%. That leaves 1.7 points (95% interval 5.8 against to 9.1 toward), which could easily be chance.

aster-large and cedar-large show no clear lean. That isn't proof that they have none: their intervals still leave room for a lean of about 6 points toward themselves or 7 against.

Here is what changes when no judge rules on its own model:

- birch-large against cedar-large drops from 66.7% to 59.2%, the biggest move.
- aster-large against birch-large goes from 54.0% to 49.6%. aster-large's small lead is gone, and with an interval of 39.6% to 59.6% the two are too close to call.
- aster-large against dune-mini rises from 82.7% to 88.8%, because dune-mini's noisy verdicts no longer count.

In 13 pairs birch-large took its own answer against both judges with no stake, 7 of them against cedar-large. The file has no questions or answer texts, so I can't say what those answers share, or whether they are questions birch-large got wrong. Send me the texts for the birch-large rows in cases.csv and I'll read them.

Next steps: report the win rates from the judges with no stake for all six comparisons. Drop dune-mini as a judge, or replace it with a stronger one, since its verdicts are mostly noise. Before blaming birch-large's family, check whether its verdicts follow answer length or position. The judge-length and judge-swap skills do that, if installed.
