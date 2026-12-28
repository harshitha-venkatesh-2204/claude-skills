A vote would help, but only a little. Asking `small` three times and taking the most common answer gets 75.9% of the blurbs right. Asking it once gets 73.7%. That is 2.3 points more, and the real gain is very likely between 1.2 and 3.3. Each extra right answer costs about 0.027.

**Better, for a little more money:** ask `small` twice, and ask `medium` only when those two answers differ. That gets 80.3%, which is 6.7 points more than one call of `small` (4.1 to 9.3), and each extra right answer costs about 0.015. This is what I would do.

| Way to ask | Right | Price of 1,000 blurbs |
| --- | --- | --- |
| `small` once, as now | 73.7% | 0.51 |
| `small`, 3 votes | 75.9% | 1.13 |
| `small` twice, then `medium` if they differ | 80.3% | 1.47 |
| Council of all three | 86.1% | 4.91 |
| `large` once | 88.3% | 9.10 |

**The council** gets far more right than `small`, but 2.2 points less than `large` alone (0.1 to 4.4). It costs a little more than half as much as `large`, so it is for when you want most of what `large` can do and can't pay for all of it.

**Why the vote does so little:** 31 of the 240 blurbs were wrong in all five answers of `small`, and no vote fixes those. A vote also spoils some. Of 100 blurbs it fixes 4.0 and spoils 1.7.

**What I don't know**

- Did all five runs of `small` use the same prompt and temperature? If not, tell me which ones differ, and I'll run this again.
- How does `small` do at temperature 0? One call there can be as good as a vote.

**To set it up:** send each blurb to `small` twice. If the answers match, which they do for 77% of the blurbs, use that answer. If they differ, use the answer of `medium`. It is also worth reading the 31 that went wrong every time, starting with b015, b021 and b035. A better prompt may fix what a vote can't.
