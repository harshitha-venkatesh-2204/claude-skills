# Vote gain

**Asking small three times and taking a vote gets 75.9% right, 2.3 points more than asking once.** The real gain is very likely between 1.2 and 3.3 points. Each extra right answer takes about 54 extra calls. Of 100 questions, the vote fixes 4.0 that one call gets wrong and spoils 1.7 that it gets right. If you stop as soon as two answers match, it takes 2.2 calls and gives the same result.

## Ways to ask

| Way to ask | Right | Against one call of small | Calls | Price of 1,000 questions | One more right answer costs |
| --- | --- | --- | --- | --- | --- |
| small, once | 73.7% |  | 1 | 0.51 |  |
| small, 3 votes | 75.9% | +2.3 (1.2 to 3.3) | 2.2 | 1.13 | 0.027 |
| small, until 2 answers match (5 at most) * | 76.5% | +2.8 (1.4 to 4.2) | 2.3 | 1.16 | 0.023 |
| small twice, then medium if they differ | 80.3% | +6.7 (4.1 to 9.3) | 2.2 | 1.47 | 0.015 |
| small, 5 votes * | 77.1% | +3.4 (1.6 to 5.2) | 3.5 | 1.76 | 0.037 |
| medium, once * | 79.6% | +5.9 (1.1 to 10.8) | 1 | 2.02 | 0.026 |
| small twice, then large if they differ * | 84.0% | +10.3 (7.7 to 12.9) | 2.2 | 3.09 | 0.025 |
| council of small, medium and large | 86.1% | +12.4 (8.9 to 15.9) | 2.3 | 4.91 | 0.035 |
| large, once | 88.3% | +14.7 (10.5 to 18.8) | 1 | 9.10 | 0.059 |

A star means that it isn't clearly better than a cheaper way in the table. The range after each difference holds the real one in about 95 of 100 cases. Calls are counted for stopping as soon as the vote is decided.

Going from 3 votes to 5 adds 1.1 points more, between 0.1 and 2.2.

## What votes can't fix

There are 5 answers from small to each question. 138 of the 240 questions (57%) were right every time and 31 (13%) wrong every time, and no number of votes changes those. The other 71 went both ways. The right answer leads in 42 of them, where votes help, and a wrong one leads in 19, where votes hurt. In 10 neither leads.

If every mistake were bad luck, three votes would get 82.8% right or more. They get 75.9%, because the same questions go wrong again and again.

## When two answers match

Two answers of small match on 77% of the questions, and then they are right 86% of the time. When they differ, each of them is right only 31% of the time. So those 23% are the place for a better model or a person.

## A council of small, medium and large

**A council of small, medium and large gets 86.1% right. That is less than large gets alone.** One call of large gets 88.3%, so the difference is -2.2 (-4.4 to -0.1).

First small and medium answer, and large decides when they differ. That takes 2.3 calls. All 3 give the same answer on 68% of the questions. At least one of them is right on 93%, and no way of choosing between their answers can get more.

## How this was worked out

The file has 240 questions and for each of them 5 from small, 1 from medium and 1 from large. The script went through all the votes that these answers could have made, not only the first one, and took the average. The ranges are for new questions of the same kind.

## What this can't tell

- What more votes would do than there are answers here.
- How good one call is at other settings. Here, one call means one of these runs. A single call at temperature 0 can do as well as a vote, so record that too, as a model of its own.
- Whether two answers mean the same. They were compared as text, without case, extra spaces and the way that numbers are written.

## Next

- Read the questions that were wrong every time, because votes can't fix them: b015, b021, b035, b042, b050, b051, b053, b071, b075, b099, b102, b103 and 19 more.
- Whichever way you ask, stop as soon as the vote is decided. The other calls can't change it.
