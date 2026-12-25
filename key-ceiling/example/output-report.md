# Key ceiling

**About 5.8% of the keys are wrong (4.2% to 9.3%). A model that gets every question right would be marked at about 94.2% (90.7% to 95.8%), not 100%.**

150 of the 800 questions in input-results.csv were rechecked. The answer differed from the key on 23. On the second look the key was wrong on 16, right on 6 and 1 had no clear right answer.
Without the second look all 23 would have counted as wrong keys, and the highest score would have come out at 89.9%.

- About 0.9% of the questions have no clear right answer (3 found). They don't count as wrong keys, but even a perfect model would lose some of them.

## Where the wrong keys are

| Questions where | In the file | Checked | Wrong keys found | Wrong keys in the file, estimated |
| --- | --- | --- | --- | --- |
| most models disagree with the key | 51 | 21 | 12 | 29 (21 to 37) |
| some models disagree with the key | 350 | 81 | 4 | 17 (7 to 37) |
| every model matches the key | 399 | 48 | 0 | 0 (0 to 19) |
| all | 800 | 150 | 16 | 46 (34 to 75) |

## The scores on a right key

| Model | As marked | On a right key | Marked right on a wrong key |
| --- | --- | --- | --- |
| birch | 88.5% | 91.3% (87.3% to 94.0%) | 2 of 16 |
| cedar | 85.0% | 90.2% (86.3% to 93.4%) | 0 of 16 |
| maple | 79.9% | 82.7% (78.3% to 85.9%) | 2 of 16 |
| willow | 70.6% | 68.2% (63.4% to 71.9%) | 9 of 16 |

The ranges allow for the small check and for the number of questions in the file.

## Which gaps hold

| Models | Gap as marked | Gap on a right key | Reading |
| --- | --- | --- | --- |
| birch against cedar | +3.5 | +1.1 (-3.8 to +4.7) | too close to call, though it looked clear as marked |
| birch against maple | +8.6 | +8.6 (+4.0 to +13.3) | birch is ahead |
| birch against willow | +17.9 | +23.1 (+19.0 to +27.9) | birch is ahead |
| cedar against maple | +5.1 | +7.5 (+3.5 to +12.8) | cedar is ahead |
| cedar against willow | +14.4 | +22.0 (+17.3 to +28.2) | cedar is ahead |
| maple against willow | +9.2 | +14.5 (+10.0 to +19.6) | maple is ahead |

Gaps are in points. One is too close to call when its range on a right key includes zero.
Even with every key checked, 800 questions are probably too few to settle birch against cedar.

## Next

- Fix the 16 keys listed in check/wrong_keys.csv and mark the models again. The highest score would go from about 94.2% to about 96.2%.
- About 30 wrong keys are probably left. They are thickest where most models disagree with the key: about 17 in the 30 questions of that kind nobody has checked.
- The highest score is known to about 2.9 points either way. 300 checks instead of 150 would make that about 1.6. To add them, run plan again on the same folder with --checks 300. It keeps the answers already given.
