# What to fix first

**Fix `books without asking` first.** It would take the pass rate from 58.8% to about 69.2%. That is 10.4 points more, and very likely between 7.1 and 15.0. The most common one is `wrong price`, in 41 runs against 34. But in 33 of them something else is wrong too, so fixing it brings 3.3 points.

- 240 runs of 60 tasks, 141 passed and 99 failed. What went wrong comes from `failures`.
- 40 runs have more than one failure, so this takes it that everything that went wrong was noted. If most runs were only read up to the first failure, add `--noted first`.

## What each fix would bring

| Kind of failure | Runs | Nothing else wrong | Fixing it brings | The count promises | Best one? |
| --- | --- | --- | --- | --- | --- |
| books without asking | 34 | 25 | +10.4 (7.1 to 15.0) | +14.2 | yes |
| wrong price | 41 | 8 | +3.3 (1.7 to 6.5) | +17.1 | no |
| ignores a wish | 13 | 8 | +3.3 (1.6 to 6.9) | +5.4 | no |
| tight change | 13 | 8 | +3.3 (1.7 to 6.5) | +5.4 | no |
| wrong date | 29 | 5 | +2.1 (0.8 to 5.5) | +12.1 | no |
| wrong station | 19 | 5 | +2.1 (0.9 to 4.9) | +7.9 | no |

Gains are in points of the pass rate. **Fixing it brings** counts the runs in which nothing else is wrong, since only those would pass. The range holds the real gain in about 95 of 100 cases, for runs like these. **The count promises** what you'd expect from the number of runs. A fix only brings that much if this failure also causes everything else that is wrong in them.

To test a fix of `books without asking`, start with the runs in which nothing else is wrong, because they should pass then: `trip-04` run 3, `trip-05` run 2, `trip-06` run 3, `trip-09` run 4, `trip-11` run 4, `trip-14` run 1 and 19 more.

## One after the other

| Fix | Pass rate | More |
| --- | --- | --- |
| `books without asking` | 69.2% | +10.4 |
| then `wrong price` | 72.9% | +3.8 |
| then `wrong date` | 82.1% | +9.2 |
| then `wrong station` | 89.2% | +7.1 |
| then `ignores a wish` | 94.6% | +5.4 |

Later fixes can bring more than they would alone, because fewer other failures are left by then.

## What comes together

- 22 runs have both `wrong date` and `wrong price`. If the first causes the second, fixing `wrong date` brings +8.3 and not +2.1. If it is the other way round, fixing `wrong price` brings +9.6 and not +3.3. Read some of them to see which it is: `trip-02` run 1, `trip-02` run 3, `trip-02` run 4, `trip-03` run 3, `trip-07` run 3, `trip-08` run 2 and 16 more.
- 11 runs have both `wrong station` and `wrong price`. If the first causes the second, fixing `wrong station` brings +5.4 and not +2.1. If it is the other way round, fixing `wrong price` brings +6.7 and not +3.3. Read some of them to see which it is: `trip-03` run 4, `trip-07` run 2, `trip-15` run 1, `trip-20` run 2, `trip-21` run 1, `trip-26` run 1 and 5 more.

## What this can't tell

- Whether one failure causes another. Then a fix brings more than this says.
- Whether a run that crashed or gave up would have failed at something later. Then a fix brings less.
- How many of the cases a fix will really catch. If it catches half of them, it brings half of the gain.
- Whether a fix breaks something that works now. Run all tasks again after it, not only those that failed.
