Your answer key caps every score at about 94.2% (90.7% to 95.8%), because about 5.8% of its answers are wrong.

None of your models is marked above that. On a right key they would score about this:

| Model | As marked | On a right key |
| --- | --- | --- |
| birch | 88.5% | 91.3% (87.3% to 94.0%) |
| cedar | 85.0% | 90.2% (86.3% to 93.4%) |
| maple | 79.9% | 82.7% (78.3% to 85.9%) |
| willow | 70.6% | 68.2% (63.4% to 71.9%) |

The wrong keys hurt cedar most. Willow is the only model they help: it gave the key's wrong answer on 9 of the 16 wrong keys that turned up.

**Which gaps hold.** Birch's lead of 3.5 points over cedar looked clear, but this check can't tell the two apart. On a right key the lead is about 1.1 points, and anything from cedar ahead by 3.8 to birch ahead by 4.7 would fit. Every other gap holds. Both are ahead of maple, and maple is ahead of willow.

**How the check went.** Your colleague answered 150 of the 800 questions without seeing the key and gave another answer on 23. On the second look the key was wrong on 16 of those and right on 6. One question had no clear right answer.

**What I would do next**

1. Fix the 16 keys in `check/wrong_keys.csv` and mark the models again. That lifts the limit to about 96.2%.
2. Read the 30 questions that most models got wrong and nobody has checked. About 17 of them probably have a wrong key too.
3. Don't count on more checks to settle birch against cedar. Even with every key checked, 800 questions are probably too few for a gap that small. More questions would help.

Should I make the 16 fixes and mark the models again?

Two things this check can't see. A wrong key that fooled your colleague as well is still in there, so the real limit may be a bit lower. And about 0.9% of the questions have no clear right answer, such as how many days there are between 8 September and 9 October 2030, which can be 30 or 31.
