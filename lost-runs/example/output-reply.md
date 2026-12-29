**I wouldn't switch to `planner`. `pair` looks like the better one.**

`planner` comes first in your table because the runs that broke off were dropped. It hit your limits on time and turns in 56 of its 360 runs, far more than the other two, and dropping those hides it.

| Agent | Dropped, as in your table | Counted as wrong | Counted by reason |
| --- | --- | --- | --- |
| `pair` | 78.4% | 62.8% | **74.4%** |
| `planner` | 79.0% | 66.4% | **67.9%** |
| `solo`, in use now | 69.9% | 65.6% | **66.5%** |

By reason means two things. A run that used up its time or its turns counts as it was graded, mostly as wrong, because the limit is part of the test. A run lost to a rate limit or a crash isn't the agent's fault, so it counts with the chance of being right that similar runs give it.

- `pair` is 7.8 points better than `solo`. The real difference is very likely between 1.3 and 14.4.
- `planner` isn't clearly better than `solo`: 1.4 points, with a range from -4.6 to 7.4.

**Before you switch to `pair`, repeat its lost runs.** It lost 65 of 360: 36 to the rate limit, 11 to a crashed sandbox, and 18 never started. The other two lost 9 each. All 83 are listed in `rerun.csv`. Run each one once and keep the result, also when it is wrong. Leave the runs that hit a limit as they are.

**One question for you:** are 300 seconds and 40 turns really part of the test? If your users would wait longer, or the service was slow that day, tell me, and I'll count those runs another way.

**Under the table, you could write:** "Runs that hit the limit of 300 seconds or 40 turns count as graded. Runs lost to rate limits, crashes and an early stop (65 of `pair`, 9 of each other agent) are estimated from similar runs."
