# How much of the fix is luck

**The fix brought about 7.8 points, not the 19.0 it looks like.** 38 of the 69 failed cases pass now, but about 22 would have passed anyway, with nothing changed. So about 16 are thanks to the fix. The pass rate went from 65.5% to about 73.3%, if nothing changed for the cases that passed before.

- 200 cases. 131 passed before the fix and 69 failed.
- The new version ran once on all 69 failed cases.
- The old version ran once more on all 69 failed cases, with nothing changed. 22 of the failed ones passed, and that is luck.

## The pass rate

| What was run | Pass rate | Gain |
| --- | --- | --- |
| Old version | 65.5% |  |
| Failed cases again, with the fix | 84.5% | +19.0 |
| Failed cases again, with nothing changed | 76.7% | +11.2 |
| What the fix brought | 73.3% | +7.8 (+2.5 to +12.7) |

Gains are in points of the pass rate. The range holds the real one in about 95 of 100 cases. More rounds bring more luck. If the failed cases ran until they pass, up to 3 times and with nothing changed, the pass rate would look like 84.7%.

## Which cases are repaired

No single case can be called repaired yet. A case that failed twice before has to pass 3 times in a row with the fix before luck gets unlikely, below 5 in 100.

## What to run next

| Runs | What to run | What it shows |
| --- | --- | --- |
| 30 | The new version on 30 of the cases that passed, picked at random | Whether the fix broke something. About 5 of them would fail anyway |
| 131 | The new version on all 131 cases that passed | The real pass rate. In a full run luck goes both ways |

Picked at random: `recipe-019`, `recipe-021`, `recipe-028`, `recipe-029`, `recipe-040`, `recipe-050`, `recipe-057`, `recipe-061`, `recipe-070`, `recipe-078`, `recipe-095`, `recipe-096`, `recipe-098`, `recipe-099`, `recipe-100`, `recipe-102`, `recipe-113`, `recipe-117`, `recipe-122`, `recipe-142`, `recipe-151`, `recipe-153`, `recipe-155`, `recipe-157`, `recipe-162`, `recipe-163`, `recipe-173`, `recipe-176`, `recipe-180` and `recipe-189`.

## What this can't tell

- What the fix broke. The cases that passed before didn't run again.
- Whether the fix helps with other cases. It was made with these failures in view.
- How much luck several rounds added. If the failed cases were fixed and run again more than once, run the last version on all cases once.
