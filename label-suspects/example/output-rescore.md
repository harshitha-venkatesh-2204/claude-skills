# Label suspects report

Results: 8 models (model-a, model-b, model-c, model-d, model-e, model-f, model-g, model-h) on 30 items, from `example/input-results.csv`. Answers: column `answer`. Key and questions: `example/input-items.csv`.

## Verdict

**8 of 30 items are worth a second look.** Review these 5 first: q13, q04, q09, q22, q27. These are leads, not verdicts. Models can share a mistake, so each flag needs the item read before a key is changed.

## Review first

| Item | Key | Most common other answer | Models passing | Why |
| --- | --- | --- | --- | --- |
| q13 | A (Ag) | C (Au), 7 of 8 | 1 of 8 | 7 of 8 models give another answer |
| q04 | A (Sydney) | C (Canberra), 6 of 8 | 2 of 8 | 6 of 8 models give another answer; stronger models fail it more (r = -0.75) |
| q09 | A (Venus) | B (Mercury), 6 of 8 | 2 of 8 | 6 of 8 models give another answer; stronger models fail it more (r = -0.29) |
| q22 | A (Nile) | B (Amazon), 4 of 8 | 4 of 8 | 4 of 8 models give another answer; stronger models fail it more (r = -0.39) |
| q27 | B (6) | A (5), 1 of 8 | 6 of 8 | the answer B was graded both pass and fail |

- q13: What is the chemical symbol for gold?
- q04: What is the capital of Australia?
- q09: Which planet is closest to the Sun?
- q22: Which river is the longest in the world?
- q27: How many sides does a hexagon have?

## Review

| Item | Key | Most common other answer | Models passing | Why |
| --- | --- | --- | --- | --- |
| q18 | B (Antarctic) | A (Sahara), 6 of 8 | 2 of 8 | 6 of 8 models give another answer; but stronger models pass it more (r = 0.26) |

- q18: What is the largest desert on Earth?

## Worth a look

| Item | Key | Most common other answer | Models passing | Why |
| --- | --- | --- | --- | --- |
| q25 | C (300,000 km/s) | D (3,000,000 km/s), 3 of 8 | 3 of 8 | stronger models fail it more (r = -0.12) |
| q21 | B (90) | A (45), 2 of 8 | 6 of 8 | stronger models fail it more (r = -0.10) |

- q25: Roughly how fast does light travel in a vacuum?
- q21: How many degrees are there in a right angle?

## Models

| Model | Items passed | Pass rate |
| --- | --- | --- |
| model-b | 25 of 30 | 83.3% |
| model-d | 25 of 30 | 83.3% |
| model-e | 24 of 30 | 80.0% |
| model-a | 23 of 30 | 76.7% |
| model-c | 22 of 30 | 73.3% |
| model-f | 21 of 30 | 70.0% |
| model-g | 20 of 30 | 66.7% |
| model-h | 19 of 30 | 63.3% |

## With the proposed keys

Regraded q04 = C, q09 = B, q13 = C, q27 = B by comparing each model's answer with the proposed key. Every other item keeps its grade.

| Model | Items passed now | With the proposed keys | Change |
| --- | --- | --- | --- |
| model-b | 25 of 30 | 28 of 30 | +3 |
| model-d | 25 of 30 | 28 of 30 | +3 |
| model-a | 23 of 30 | 26 of 30 | +3 |
| model-c | 22 of 30 | 26 of 30 | +4 |
| model-e | 24 of 30 | 25 of 30 | +1 |
| model-f | 21 of 30 | 22 of 30 | +1 |
| model-h | 19 of 30 | 20 of 30 | +1 |
| model-g | 20 of 30 | 19 of 30 | -1 |

## How this was computed

- Items were lined up by id (`id`). Only items scored for every model are used.
- Answers were compared ignoring case, spaces, brackets, quotes and a final full stop. An answer that passed for any model counts as the key, as does the key in the items file.
- "Stronger models fail it more" uses the correlation r between passing this item and the number of other items each model passed. Below zero, the models that do better elsewhere do worse here. It counts at -0.1 or lower, and only when at least 2 models pass and 2 fail.
- Review first: an answer graded both ways; half or more of the models agreeing on another answer while stronger models fail it more; or 75% or more agreeing on another answer while stronger models do no better on it. Review: half or more agreeing on another answer when r can't be read, 75% or more agreeing on another answer, or r of -0.5 or lower. Worth a look: r of -0.1 or lower, no model passing, or half or more agreeing on another answer while r is zero or below.
- An item where half the models agree on another answer but the stronger models pass it is left out unless 75% or more agree. That pattern usually means a hard item with a tempting wrong option, not a wrong key.
