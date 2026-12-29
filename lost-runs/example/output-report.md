# Lost runs

**Who wins between `pair` and `solo` depends on how the lost runs are counted.** Leave them out and `pair` leads by 8.4 points. Count them as wrong and `solo` leads by 2.8 points. Counted by reason, `pair` leads by 7.8 points, and the real difference is very likely between 1.3 and 14.4 points. That is a clear lead for `pair`.

- Some runs that should be there have no row in the file: `pair` (18). They count as lost. The script expects as many runs for each question as most questions have. If another number was planned, give it with --planned.
- Runs that hit their own limit count as wrong, or as graded if they have a result. If a limit isn't part of the test, or a slow service caused it, run this again with that word after --setup.
- 48 lost runs have a result in the file all the same, 0% right. It isn't used, because it says more about the setup than about the model.

## Scores

| Model | Runs | Hit its own limit | Lost to the setup | Left out | As wrong | By reason | By reason, at worst and at best |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pair | 360 | 13 | 65 | 78.4% | 62.8% | **74.4%** | 62.8% to 80.8% |
| planner | 360 | 56 | 9 | 79.0% | 66.4% | **67.9%** | 66.4% to 68.9% |
| solo | 360 | 25 | 9 | 69.9% | 65.6% | **66.5%** | 65.6% to 68.1% |

**Left out** is the score of the runs that ended well. **As wrong** counts every other run as wrong, unless the file says it was right. **By reason** does the same with a run that hit its own limit, but gives a run that the setup took the chance of being right that the other runs point to. The last column says what that would come to if all of those had been wrong, or all right.

First place goes to `planner` when the lost runs are left out, to `planner` when they count as wrong, and to `pair` when they are counted by reason.

## Against `solo`

| Model | Left out | As wrong | By reason | At worst and at best |
| --- | --- | --- | --- | --- |
| pair | +8.4 | -2.8 | +7.8 (1.3 to 14.4) | -5.3 to +15.3 |
| planner | +9.0 | +0.8 | +1.4 (-4.6 to 7.4) | -1.7 to +3.3 |

Differences are in points. The range after the one by reason holds the real difference in about 95 of 100 cases, for more questions of the same kind.

## Why runs have no proper result

| What the file says | solo | planner | pair | Counted as |
| --- | --- | --- | --- | --- |
| timeout after 300 s | 23 | 48 | 12 | its own limit, as graded (23% right) |
| 429 rate limit | 5 | 7 | 36 | the setup, estimated |
| no row in the file | 0 | 0 | 18 | never ran, estimated |
| sandbox crashed | 4 | 2 | 11 | the setup, estimated |
| max turns reached (40) | 2 | 8 | 1 | its own limit, wrong |

## What the lost runs would have done

| Model | Lost runs | Would have been right | The runs that finished |
| --- | --- | --- | --- |
| pair | 65 | 64% | 77% |
| planner | 9 | 61% | 68% |
| solo | 9 | 39% | 67% |

A lost run counts as the average of the model's other runs on the same question. Where there is none, the script looks at how the other models do on those questions and on the rest, and moves this model's rate by as much. If the lost runs would have been right less often than the others, they fell on harder questions, and leaving them out makes the score too high.

## What this can't tell

- Whether a lost run was on its way to a wrong answer. If wrong runs take longer and get hit more often for that, the scores by reason are a little too high.
- Whether a run that did finish suffered from the setup too, for example because a tool was down. It counts as it was graded.
- Whether a limit is a fair part of the test.

## Next

- Run the 83 lost runs again (the list is in rerun.csv), each one once, and keep what comes out, also when it is wrong. Add the new rows to the file and check again. Don't repeat runs that hit their own limit, because that gives a model a second chance.
- Say under each score how the lost runs were counted. For `pair`: "74.4% of 360 runs. Of these, 13 hit the model's own limit and count as graded and 65 were lost to the setup and are estimated from similar runs. Counting them as wrong gives 62.8%, and leaving them out 78.4%."
