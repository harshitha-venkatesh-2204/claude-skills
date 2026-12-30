# The score on the real mix

**The lead that `new` has in the eval doesn't hold on the real mix.** There `current` is ahead by 6.0 points. The real difference is very likely between -3.3 and 15.2 points, so there is no winner yet.

- The kinds come from `topic` in both files. The mix rests on 1,200 requests, one row each.
- **No question covers 8.8% of the requests:** `print and scan` (4.4%) and `other` (4.3%). The scores on the real mix are for the other 91.2%.

## Scores

| Model | In the eval | On the real mix | Range | For all requests |
| --- | --- | --- | --- | --- |
| current | 86.5% | **82.0%** | 72.0% to 89.0% | 65.7% to 90.0% |
| new | 89.0% | **76.1%** | 66.1% to 83.8% | 60.3% to 85.2% |

**In the eval** every question counts the same. **On the real mix** every kind counts as often as people ask for it. The range holds the real score in about 95 of 100 cases, for questions and requests like these. **For all requests** also allows for the kinds without a question: they could all go wrong, or all go right.

On the real mix the 200 questions are worth only about 110, because the kinds that people ask for most don't have the most questions.

## Against `current`

| Model | In the eval | On the real mix |
| --- | --- | --- |
| new | +2.5 (-2.4 to 7.4) | -6.0 (-15.2 to 3.3) |

Differences are in points, with their range. If a range includes 0, that difference could be luck.

## By kind

| Kind | Questions | Share of the eval | Share of the traffic | current | new | current fails, per 1,000 requests |
| --- | --- | --- | --- | --- | --- | --- |
| E-books | 14 | 7.0% | 24.6% | 64% | 50% | 88 |
| Find a book | 50 | 25.0% | 22.7% | 94% | 94% | 14 |
| Opening hours | 44 | 22.0% | 12.9% | 91% | 98% | 12 |
| Renew a loan | 34 | 17.0% | 12.4% | 88% | 88% | 15 |
| Fees | 8 | 4.0% | 9.7% | 75% | 38% | 24 |
| Library card | 22 | 11.0% | 6.7% | 91% | 95% | 6 |
| print and scan | 0 | 0.0% | 4.4% | - | - | ? |
| other | 0 | 0.0% | 4.3% | - | - | ? |
| Book a room | 28 | 14.0% | 2.3% | 75% | 96% | 6 |

The real mix moves the score of `current` by -4.5 points. What pulls it down most: `E-books` (-4.4) and `Fees` (-0.8).

## Which questions to add first

Read a sample of the requests under `other` first (4.3% of all) and sort them into kinds. Until then nobody knows what to write for them.

| Kind | Has | Add |
| --- | --- | --- |
| E-books | 14 | 32 |
| Fees | 8 | 9 |
| print and scan | 0 | 9 |

With these 50 the ranges shrink most. For all requests, the range of `current` would go from 24.3 points to about 15. Take the new questions from real requests, picked at random within each kind and not only among those that went wrong.

To be sure that `current` is better than `new`, it takes about 60 new questions, spread in this way, if its lead stays at 6.0 points.

## What this can't tell

- Whether the questions of a kind are as hard as the real requests of that kind. If people ask harder ones, the real score is lower than any of these.
- Whether the requests are typical. A single day or a single customer can have a mix of its own.

Say which mix a score belongs to. For `current`: "82.0% on the mix of 1,200 requests, without the 8.8% that no question covers. 86.5% with every question counted the same."
