**Fix `books without asking` first. It should take your agent from 58.8% to about 69% of runs that pass.**

`wrong price` is the most common failure, so it looks like the one to start with. But in 33 of its 41 runs something else is wrong too, and those would still fail. `books without asking` is in 34 runs, and in 25 of them it's the only problem.

| Fix | Runs with it | Nothing else wrong | The pass rate rises by |
| --- | --- | --- | --- |
| `books without asking` | 34 | 25 | **10.4 points** (very likely 7.1 to 15.0) |
| `wrong price` | 41 | 8 | 3.3 points |
| `ignores a wish` | 13 | 8 | 3.3 points |
| `tight change` | 13 | 8 | 3.3 points |
| `wrong date` | 29 | 5 | 2.1 points |
| `wrong station` | 19 | 5 | 2.1 points |

**What to fix second isn't clear yet.** 22 runs have both a wrong date and a wrong price. If the price is only wrong because the agent looked at the wrong day, then fixing the date brings 8.3 points and not 2.1, and it would be next. The station may do the same in 11 runs.

**What I'd do now:**

1. Fix `books without asking`, then repeat the runs in which nothing else was wrong, such as `trip-04` run 3 and `trip-05` run 2. They should pass.
2. Run all 60 requests again after that, also the ones that passed. A fix can break something that works now.

The 10.4 points are for a fix that catches every case. If yours catches half of them, expect about 5.

**One thing I need from you:** can you send me the logs of `trip-02`, runs 1, 3 and 4? They have both a wrong date and a wrong price, and I'd like to see which came first.
