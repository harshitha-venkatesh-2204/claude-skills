# Slice check report

`example/input-results.csv`: 240 items, 59 errors (24.6%). Outcome: column `passed`, where 1 means a pass, so errors are the 0s. Tested 19 groups from 5 columns: topic, language, question_words, needs_table, source.

## Verdict

**1 of 19 groups holds up.** The error rate for needs_table = yes is 23.7 points higher than for the rest (p = 0.001). 2 more groups pass a test on their own but not once 19 groups are compared, so they are not enough to report.

## Groups that hold up

| Group | Items | Errors inside | Errors outside | Gap | p alone | p after the check |
| --- | --- | --- | --- | --- | --- | --- |
| needs_table = yes | 73 | 41.1% | 17.4% | +23.7 points | <0.001 | 0.001 |

## Would pass alone, not after the check

| Group | Items | Errors inside | Errors outside | Gap | p alone | p after the check |
| --- | --- | --- | --- | --- | --- | --- |
| source = faq | 61 | 36.1% | 20.7% | +15.4 points | 0.021 | 0.240 |
| source = manual | 51 | 13.7% | 27.5% | -13.8 points | 0.046 | 0.535 |

## Biggest gaps that chance explains

| Group | Items | Errors inside | Errors outside | Gap | p alone | p after the check |
| --- | --- | --- | --- | --- | --- | --- |
| question_words: top quarter (over 45) | 59 | 32.2% | 22.1% | +10.1 points | 0.163 | 0.881 |
| language = es | 31 | 32.3% | 23.4% | +8.8 points | 0.371 | 0.996 |
| topic = returns | 40 | 17.5% | 26.0% | -8.5 points | 0.316 | 0.994 |
| question_words: third quarter (31.5 to 45) | 61 | 19.7% | 26.3% | -6.6 points | 0.381 | 0.997 |
| topic = billing | 37 | 29.7% | 23.6% | +6.1 points | 0.525 | 1.000 |

## The chance line

In 95% of 5,000 shuffles, the biggest gap among these 19 groups stayed below 2.95 standard errors. For a group of 57 items, the middle size here, that is a gap of about 19.2 points. Smaller groups need bigger gaps.

## How this was computed

- Each group is one value of one column, compared with all other items. A numeric column with many values is split into quarters. A column with two values is tested once, on its smaller group. Groups with fewer than 10 items inside or outside are skipped.
- The gap is the error rate inside the group minus the error rate outside it. To compare groups of different sizes fairly, each gap is also measured in standard errors.
- The pass/fail column was shuffled 5,000 times (seed 2026), keeping the groups fixed. "p alone" is how often a shuffle gave this group a gap at least as big. "p after the check" is how often the biggest gap among all groups was at least as big, which allows for comparing many groups at once. A group holds up when that is below 0.05.
- Holding up means the gap is unlikely to be luck in these results. It doesn't show why, and a new set of items is the real test.
