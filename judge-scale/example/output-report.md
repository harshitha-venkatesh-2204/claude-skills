# What the judge's scale is worth

**Of its 5 grades, about 1.6 hold up.** The judge really uses about 2.9 of them, because some come up far more often than others. And when it grades the same answers again, 40% of them get another grade. Three grades would do nearly as well: 1 to 3, 4, 5. Pass or fail would cost more. It takes about 148 answers (114 to 191) to see a difference between two versions that 100 show now.

- 200 answers, graded twice each. The grades go from 2 to 5, and it never gave a 1.
- 40% of the answers get another grade the next time, and 2.0% get one that is 2 or more away.
- 1.6 grades hold up (1.4 to 1.8). That means they are worth as much as those of a judge who has so many, gives each equally often and never changes its mind.
- 28% have the top grade already, so an improvement on them can't show.

## What each grade means

| Grade | Answers | Same again | Next time on average |
| --- | --- | --- | --- |
| 2 | 1.5% | 0% | 3.2 |
| 3 | 25% | 59% | 3.3 |
| 4 | 46% | 60% | 4.0 |
| 5 | 28% | 64% | 4.6 |

## Would fewer grades do?

| Grades | Merged like this | Answers it takes |
| --- | --- | --- |
| 5 | as it is | 100 |
| 3 | 1 to 3, 4, 5 | 99 (94 to 105) |
| 2 | 1 to 3, 4 to 5 | 148 (114 to 191) |

That's how many answers show the same difference between two versions, by their average grade. The range in brackets holds the real number in about 95 of 100 cases. Each merged grade goes to at least a tenth of the answers.

## What to do next

- Try a prompt with three grades. In the old scale that's 1 to 3, 4, 5. Say in one sentence what each of them means, grade the same answers twice with it, and run this script on the result.
- Show the judge an example of each grade that it never gave, or take those out of the scale.
- Read the answers whose grades are furthest apart. They show what the rubric leaves open: `plant-078` (3 and 5), `plant-119` (3 and 5), `plant-167` (2 and 4) and `plant-181` (3 and 5).

## What this can't tell

- Whether the grades are right. A judge can make the same mistake twice. Grades from people on 50 to 100 of these answers would show it.
- Whether it's the judge or the answers. If all answers are about equally good, no judge can tell them apart.
- How the judge would grade with a shorter scale. Merging the grades that it gave isn't the same as asking it for pass or fail.
