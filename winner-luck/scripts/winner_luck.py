"""Works out what the best of many variants would score on new questions, after it was picked by its score on these.

Usage:
    python winner_luck.py results.csv --baseline v01 > report.md

results.csv holds one row per question and one column per variant, which can be a prompt, a model or a setting. A cell
is 1 or 0 for pass or fail, or any score where higher is better. The best of many looks better than it is, because luck
helped to pick it. The script plays the contest again on random halves of the questions: one half picks the winner and
the other half, which had no say in that, scores it. Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import io
import json
import math
import random
import re
import sys
from array import array

ID_NAMES = ["id", "item", "item_id", "question_id", "qid", "example_id", "sample_id", "case_id", "case", "test_id",
            "task_id", "index", "unnamed:_0"]
VARIANT_NAMES = ["variant", "variant_id", "prompt_id", "prompt_name", "prompt", "candidate", "config", "setting",
                 "version", "model", "model_name", "system"]
SCORE_NAMES = ["score", "correct", "is_correct", "passed", "pass", "result", "value", "mark", "grade", "accuracy"]
YES = {"1", "true", "yes", "y", "pass", "passed", "correct"}
NO = {"0", "false", "no", "n", "fail", "failed", "incorrect"}
BLANK = {"", "na", "n/a", "nan", "null", "none", "-"}

HALVES = 1000             # random halves. Each is used both ways, so the contest is played twice as often
FRESH = 50                # with many questions, they are dealt into blocks again after this many halves
BLOCKS = 200
MIN_QUESTIONS = 20
MIN_SCORED = 0.9          # a variant scored on a smaller share of the questions is left out
SURE = 0.05               # a lead that luck gives this often or more settles nothing
HOPELESS = 0.005          # variants this far behind can't win, so they don't count as tries
SHOWN = 10                # rows in the table of variants
ONE = 10 ** 6             # scores are added up as whole numbers, with the best possible one stored as this


def fail(message):
    print(f"winner_luck: {message}", file=sys.stderr)
    sys.exit(2)


# Reading files

def read_rows(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as error:
        fail(f"Could not open {path}: {error.strerror}.")
    except UnicodeDecodeError:
        fail(f"{path} isn't saved as UTF-8 text. Save it again as CSV UTF-8.")
    start = text.lstrip()[:1]
    if not start:
        fail(f"{path} is empty.")
    try:
        if start == "[":
            records = json.loads(text)
        elif start == "{":
            records = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            header = text.split("\n", 1)[0]
            separator = max(",;\t|", key=header.count)      # the one used most in the header line
            records = list(csv.DictReader(io.StringIO(text), delimiter=separator))
    except json.JSONDecodeError as error:
        fail(f"Could not read the JSON in {path}, line {error.lineno}: {error.msg}.")
    rows = []
    for record in records:
        if not isinstance(record, dict):
            fail(f"Each JSON record in {path} must be an object with named fields.")
        rows.append({str(name).strip(): "" if value is None else str(value).strip()
                     for name, value in record.items() if name is not None})
    if not rows:
        fail(f"{path} has no rows under its header.")
    return rows


def find_column(columns, wanted, names):
    """The column asked for, or the first known name in the file, or None."""
    if wanted:
        if wanted in columns:
            return wanted
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return next((lower[name] for name in names if name in lower), None)


def read_score(text):
    """A cell as a number, or None for a blank one. Raises ValueError when it isn't a score."""
    text = text.strip().lower()
    if text in BLANK:
        return None
    marked = re.match(r"\[(pass|fail)", text)               # some tools write [PASS] in front of the output
    if text in YES or marked and marked[1] == "pass":
        return 1.0
    if text in NO or marked:
        return 0.0
    number = float(text[:-1]) / 100 if text.endswith("%") else float(text)
    if not math.isfinite(number):
        raise ValueError(text)
    return number


def load(args):
    """The variants' names, one list of scores per question, the group of each question, and notes for the report."""
    rows = read_rows(args.file)
    columns = list(dict.fromkeys(name for row in rows for name in row))
    named = list(dict.fromkeys(name.strip() for name in (args.variants or "").split(",") if name.strip()))
    id_col = find_column(columns, args.id, ID_NAMES)
    group_col = find_column(columns, args.group, [])
    variant_cols = variant_columns(rows, columns, id_col, args.variant)
    score_col = find_column(columns, args.score, SCORE_NAMES)
    if named and all(name in columns for name in named):
        variant_cols = []                                   # the names are columns, so each row is a question
    if variant_cols and score_col:
        names, table, groups, notes = load_long(rows, id_col, group_col, variant_cols, score_col, named)
    else:
        names, table, groups, notes = load_wide(rows, columns, {id_col, group_col}, group_col, named)
    if len(names) < 2:
        fail(f"Found {count(len(names), 'variant')} in {args.file}, and a contest needs two or more. The columns are: "
             f"{', '.join(columns)}. Name the ones with the variants' scores with --variants.")
    if args.baseline and args.baseline not in names:
        fail(f"No variant named {args.baseline!r}. The variants are: {', '.join(names)}.")
    return drop_gaps(names, table, groups, notes, args.baseline)


def variant_columns(rows, columns, id_col, wanted):
    """The column with the variant's name in a file with one row per result, or several that name it together."""
    if wanted:
        return [find_column(columns, name.strip(), []) for name in wanted.split(",") if name.strip()]
    known = [column for name in VARIANT_NAMES for column in columns if column.lower().replace(" ", "_") == name]
    for column in known:
        questions = {}
        for row in rows:
            questions.setdefault(row.get(column, ""), set()).add(row.get(id_col, ""))
        if len(questions) > 1 and min(map(len, questions.values())) > 1:    # the question's own text has only one
            return [column]
    return known[:1]


def load_wide(rows, columns, taken, group_col, named):
    """One row per question and one column per variant."""
    found, other = {}, []
    for column in named or columns:
        if column not in columns:
            fail(f"No variant named {column!r}. The columns are: {', '.join(columns)}.")
        if column in taken:
            continue
        try:
            scores = [read_score(row.get(column, "")) for row in rows]
        except ValueError as error:
            if named:
                fail(f"The {column} column has a value that isn't a score: {error}.")
            other.append(column)
            continue
        found[column] = scores
    if not named:
        # A word count or a price isn't a variant: it leaves the scale of the others, or has far more different values
        share = [column for column in found if all(score is None or 0 <= score <= 1 for score in found[column])]
        plain = [column for column in share if len(set(found[column]) - {None}) <= 2]
        keep = share if len(share) >= max(2, len(found) / 2) else list(found)
        if len(plain) >= max(2, len(keep) / 2):
            keep = [column for column in keep if len(set(found[column])) <= 20]
        other += [column for column in found if column not in keep]
        found = {column: found[column] for column in keep}
    notes = [f"Not used as variants: {', '.join(other)}."] if other else []
    names = list(found)
    table = [[found[name][i] for name in names] for i in range(len(rows))]
    return names, table, [row.get(group_col, "") if group_col else str(i) for i, row in enumerate(rows)], notes


def load_long(rows, id_col, group_col, variant_cols, score_col, named):
    """One row per variant and question. Repeated runs of the same pair are averaged."""
    if not id_col:
        fail("Could not find the question's id. Name its column with --id.")
    cells, groups, names = {}, {}, []
    for row in rows:
        question, name = row.get(id_col, ""), " / ".join(filter(None, (row.get(column, "") for column in variant_cols)))
        if not question or not name or named and name not in named:
            continue
        try:
            score = read_score(row.get(score_col, ""))
        except ValueError as error:
            fail(f"The {score_col} column has a value that isn't a score: {error}.")
        if name not in cells:
            cells[name] = {}
            names.append(name)
        groups.setdefault(question, row.get(group_col, "") if group_col else question)
        if score is not None:
            cells[name].setdefault(question, []).append(score)
    missing = [name for name in named if name not in cells]
    if missing:
        fail(f"No variant named {missing[0]!r}. The variants are: {', '.join(names)}.")
    table = [[sum(runs) / len(runs) if (runs := cells[name].get(question)) else None for name in names]
             for question in groups]
    several = any(len(runs) > 1 for scores in cells.values() for runs in scores.values())
    notes = ["Some questions have several scores for the same variant. They were averaged."] if several else []
    return names, table, list(groups.values()), notes


def drop_gaps(names, table, groups, notes, baseline):
    """Every variant has to be scored on the same questions."""
    scored = [sum(row[j] is not None for row in table) / len(table) for j in range(len(names))]
    keep = [j for j in range(len(names)) if scored[j] >= MIN_SCORED]
    gone = [names[j] for j in range(len(names)) if j not in set(keep)]
    if baseline in gone:
        fail(f"{baseline} was scored on only {pct(scored[names.index(baseline)], 0)} of the questions. All variants "
             "need the same ones.")
    if len(keep) < 2:
        fail("The variants were scored on different questions. Score them all on the same ones first.")
    if gone:
        notes.append(f"Left out, because they weren't scored on all the questions: {listing(gone)}. They were tries "
                     "too, so the luck is a little bigger than it says here.")
    full = [i for i, row in enumerate(table) if all(row[j] is not None for j in keep)]
    if len(full) < 0.8 * len(table):
        fail(f"Only {len(full):,} of the {len(table):,} questions have a score for every variant. Score them all on "
             "the same ones first.")
    if len(full) < len(table):
        notes.append(f"{count(len(table) - len(full), 'question')} without a score for every variant "
                     f"{'was' if len(table) - len(full) == 1 else 'were'} left out.")
    if len(full) < MIN_QUESTIONS:
        fail(f"{count(len(full), 'question')} {'is' if len(full) == 1 else 'are'} too few. Use at least "
             f"{MIN_QUESTIONS}, and 100 or more if you can.")
    return [names[j] for j in keep], [[table[i][j] for j in keep] for i in full], [groups[i] for i in full], notes


# The contest

class Contest:
    """Everything the report needs, worked out from the same random halves of the questions."""

    def __init__(self, names, table, groups, baseline):
        self.names, self.questions = names, len(table)
        lowest = min(0.0, min(map(min, table)))
        span = max(1.0, max(map(max, table)) - lowest)
        self.share = lowest == 0 and span == 1              # pass or fail, or a score from 0 to 1
        units = {}                                          # questions that belong together stay in the same half
        for row, group in zip(table, groups):
            units.setdefault(group, []).append([round((score - lowest) / span * ONE) for score in row] + [1])
        self.units = len(units)
        packed = [pack([sum(column) for column in zip(*rows)]) for rows in units.values()]
        totals = unpack(sum(packed), len(names) + 1)
        self.scores = [total / totals[-1] / ONE * span + lowest for total in totals[:-1]]
        self.best = max(range(len(names)), key=lambda j: self.scores[j])
        self.base = names.index(baseline) if baseline else None
        self.play(packed, totals, span, lowest)
        self.compare()

    def play(self, packed, totals, span, lowest):
        """Picks the winner on one half and scores it on the other, then the other way round."""
        dice, plays = random.Random(0), 2 * HALVES
        self.wins, self.swings, real, lead = [0.0] * len(self.names), [], 0.0, 0.0
        for number in range(HALVES):
            if number % FRESH == 0:
                dice.shuffle(packed)
                blocks = [sum(packed[k::BLOCKS]) for k in range(BLOCKS)] if len(packed) > 2 * BLOCKS else packed
            taken = len(blocks) // 2
            first = unpack(sum(dice.sample(blocks, taken)), len(totals))
            halves = []
            for half in (first, [total - part for total, part in zip(totals, first)]):
                halves.append([part / half[-1] for part in half[:-1]])
            for here, there in (halves, halves[::-1]):
                top = max(here)
                picked = [j for j, score in enumerate(here) if score == top]
                scored = sum(there[j] for j in picked) / len(picked)
                real += scored / plays
                lead += (scored - there[self.base]) / plays if self.base is not None else 0.0
                for j in picked:
                    self.wins[j] += 1 / len(picked) / plays
            # Half the gap between two halves swings as far as a score on all the questions does by luck
            size = math.sqrt(taken * (len(blocks) - taken)) / len(blocks) / ONE * span
            self.swings.append([size * (a - b) for a, b in zip(*halves)])
        self.real = min(real / ONE * span + lowest, self.scores[self.best])
        self.lead = lead / ONE * span

    def compare(self):
        """How often luck alone puts the best variant as far ahead of each one as it is here."""
        behind = [self.scores[self.best] - score - 1e-12 for score in self.scores]
        alive = range(len(self.names))
        for _ in range(2):
            tops = [(max(swing[j] for j in alive), -min(swing[j] for j in alive)) for swing in self.swings]
            self.chance = [(1 + sum((up - swing[j] >= gap) + (down + swing[j] >= gap)
                                    for swing, (up, down) in zip(self.swings, tops))) / (2 * HALVES + 1)
                           for j, gap in enumerate(behind)]
            alive = [j for j in alive if self.chance[j] >= HOPELESS or j == self.best]
        ordered = sorted(top for pair in tops for top in pair)
        self.safe = self.scores[self.best] - ordered[math.ceil((1 - SURE) * len(ordered)) - 1]
        self.race = sorted((j for j in range(len(self.names)) if self.chance[j] >= SURE or j == self.best),
                           key=lambda j: (-self.scores[j], j != self.best, -self.wins[j]))

    def questions_for(self, lead):
        """New questions that show a lead of this size over the baseline 8 times in 10."""
        noise = sum((swing[self.best] - swing[self.base]) ** 2 for swing in self.swings) / HALVES
        needed = self.questions * noise * (1.96 + 0.84) ** 2 / lead ** 2
        size = 10 ** max(0, len(str(int(needed))) - 2)
        return max(MIN_QUESTIONS, math.ceil(needed / size) * size)


def pack(numbers):
    """Many totals side by side in one big number, so that adding two of these adds all of them at once."""
    return int.from_bytes(array("Q", numbers).tobytes(), sys.byteorder)


def unpack(number, size):
    lanes = array("Q")
    lanes.frombytes(number.to_bytes(8 * size, sys.byteorder))
    return lanes.tolist()


def climbs(scores):
    """Whether later variants score higher than earlier ones, far more than a random order would show (Spearman)."""
    size, middle = len(scores), (len(scores) - 1) / 2
    if size < 8 or min(scores) == max(scores):
        return False
    places = {}
    for place, score in enumerate(sorted(scores)):
        places.setdefault(score, []).append(place)
    ranks = [sum(places[score]) / len(places[score]) - middle for score in scores]
    order = [j - middle for j in range(size)]
    together = sum(a * b for a, b in zip(order, ranks))
    return together / math.sqrt(sum(a * a for a in order) * sum(b * b for b in ranks)) * math.sqrt(size - 1) > 3


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def how_often(chance):
    """The chance in plain words."""
    if chance > 0.4:
        return "every second contest like this one, or more often"
    if chance >= SURE:
        return f"about 1 of {round(1 / chance)} contests like this one"
    if chance >= 0.01:
        return f"{round(100 * chance)} of 100 contests like this one"
    return "fewer than 1 of 100 contests like this one"


class Style:
    """Scores from 0 to 1 are shown in percent, any other scale as it is."""

    def __init__(self, share):
        self.share = share

    def exact(self, score):
        return pct(score) if self.share else f"{score:,.2f}"

    def rough(self, score):
        return pct(score, 0) if self.share else f"{score:,.1f}"

    def gap(self, size, digits=1):
        text = f"{100 * size:.{digits}f}" if self.share else f"{size:,.2f}"
        return f"{text} point{'' if text in ('1', '1.0') else 's'}"

    def small(self, size):
        """Less than half a point in percent, or half a tenth on another scale."""
        return size < (0.005 if self.share else 0.05)


def report(names, table, groups, notes, args):
    contest = Contest(names, table, groups, args.baseline)
    style, tries = Style(contest.share), len(names)
    print("# Winner luck\n")
    print_headline(contest, style, args)
    best = names[contest.best]
    ties = [names[j] for j in range(tries) if contest.scores[j] == contest.scores[contest.best] and j != contest.best]
    if ties:
        notes.append(f"{listing(ties)} got the same score as {best}.")
    if not args.bred and climbs(contest.scores):
        notes.append("Later variants score higher than earlier ones. If each was written after reading how the ones "
                     "before it did on these questions, run this again with --bred. This report is too kind then.")
    if contest.units < contest.questions:
        notes.append(f"The {contest.questions:,} questions come in {contest.units:,} groups. Each group stayed in one "
                     "half.")
    if notes:
        print("".join(f"- {note}\n" for note in notes))
    if args.baseline:
        print_baseline(contest, style, args)
    if not args.bred:
        print_race(contest, style)
    print("## How this was worked out\n")
    print(f"The script played the contest again {2 * HALVES:,} times. Each time, a random half of the questions picked "
          "the winner, and the other half, which had no say in that, scored it. The average of those scores is the "
          "figure for new questions. "
          + ("That takes out the luck of the last pick, but not the luck that came in while the versions were "
             "written.\n" if args.bred else "The safe claim holds in about 95 of 100 contests.\n"))
    print("## What this can't tell\n")
    print("- Tries that aren't in the file. Every variant that was tested and thrown away adds luck.")
    if not args.bred:
        print("- Whether the variants were written from the results on these questions. If they were, add --bred.")
    print("- How it does on another kind of question. New ones here means more of the same kind.\n")
    print_next(contest, style, args)


def print_headline(contest, style, args):
    best, tries, questions = contest.names[contest.best], len(contest.names), f"{contest.questions:,}"
    here, real = contest.scores[contest.best], contest.real
    luck, safe = style.gap(here - real, 0), f"A safe claim is at least {style.rough(contest.safe)}.\n"
    if args.bred:
        print(f"**{best} got {style.exact(here)} on these questions. On new ones, expect less than {style.rough(real)}."
              f"** It is the best of {tries:,}, and they were written from the results on the same {questions} "
              f"questions. At least {luck} of its score {'is' if luck == '1 point' else 'are'} luck, and part of the "
              "luck can't be seen from here.\n")
    elif style.small(here - real):
        print(f"**{best} got {style.exact(here)} on these questions, and new ones should give about the same.** It is "
              f"the best of {tries:,}, and picking it on the same {questions} questions added hardly any luck. {safe}")
    else:
        print(f"**{best} got {style.exact(here)} on these questions. On new ones, expect about {style.rough(real)}.** "
              f"It is the best of {tries:,} and was picked on the same {questions} questions that give it its score, "
              f"so about {luck} of that score {'is' if luck == '1 point' else 'are'} luck. {safe}")


def print_baseline(contest, style, args):
    best, base = contest.names[contest.best], args.baseline
    if best == base:
        print(f"## Is anything better than {base}?\n")
        print(f"Nothing here is. {base} has the best score itself.\n")
        return
    print(f"## Is {best} better than {base}?\n")
    lead = contest.scores[contest.best] - contest.scores[contest.base]
    start = f"{base} got {style.exact(contest.scores[contest.base])}, so {best} leads by {style.gap(lead)} here"
    if args.bred:
        print(f"{start}. **These questions can't settle it.** The variants were written from the results on them, and "
              "that alone can make a lead like this.\n")
        return
    left = "next to nothing" if style.small(contest.lead) or contest.lead < 0 else f"about {style.gap(contest.lead, 0)}"
    sure = contest.chance[contest.base] < SURE
    print(f"{start} and by {left} on new ones. If none of the {len(contest.names):,} were better than {base}, the best "
          f"of them would still be this far ahead in {how_often(contest.chance[contest.base])}. "
          + (f"**So {best} is better than {base}**, though by less than it looks here.\n" if sure else
             f"**That isn't enough to say that {best} is better.**\n"))


def print_race(contest, style):
    race, tries, best = contest.race, len(contest.names), contest.names[contest.best]
    print("## Still in the race\n")
    if len(race) == 1:
        print(f"Only {best}. The others are too far behind for luck to explain it.\n")
    else:
        print(f"{'All' if len(race) == tries else f'{len(race):,} of the'} {tries:,}. The scores can't tell these "
              "apart from the best one, so among them pick by cost, length or taste.\n")
    print("| Variant | Score here | Wins when played again |")
    print("| --- | --- | --- |")
    for j in race[:SHOWN]:
        wins = "under 1%" if contest.wins[j] < 0.005 else pct(contest.wins[j], 0)
        print(f"| {contest.names[j]} | {style.exact(contest.scores[j])} | {wins} |")
    print()
    if len(race) > SHOWN:
        print(f"Also in the race: {listing([contest.names[j] for j in race[SHOWN:]])}.\n")
    out = [contest.names[j] for j in range(tries) if j not in set(race)]
    if out:
        print(f"Out of it: {listing(out)}.\n")


def print_next(contest, style, args):
    best, base = contest.names[contest.best], args.baseline
    here, rival = contest.scores[contest.best], base if base and base != best else ""
    print("## Next\n")
    if args.bred:
        print(f"- Don't report {style.exact(here)}. Score {best}{f' and {rival}' if rival else ''} on questions that "
              "none of the versions were written from, and report that.")
    elif not style.small(here - contest.real):
        print(f"- Report about {style.rough(contest.real)} for {best}, not {style.exact(here)}. Or score it on new "
              "questions and report that.")
    if rival:
        seen = here - contest.scores[contest.base]
        lead = round(contest.lead, 2) if style.share else contest.lead
        if args.bred or lead <= 0 or style.small(lead):
            lead = 0.05 if style.share else seen
        print(f"- To see whether {best} really beats {rival}, give both the same new questions. If it is "
              f"{style.gap(lead, 0)} better, about {contest.questions_for(lead):,} questions show that 8 times in 10.")
    if not args.bred:
        print("- For the next contest, more questions help most: four times as many halve the luck.")


def main():
    parser = argparse.ArgumentParser(description="What would the best of many variants score on new questions?")
    parser.add_argument("file", help="the score of every variant on every question. CSV or JSON lines")
    parser.add_argument("--baseline", help="the variant you started from, to check whether the best one is better")
    parser.add_argument("--bred", action="store_true",
                        help="the variants were written from the results of earlier ones on these questions")
    parser.add_argument("--variants", help="which variants to use, separated by commas. The default is all of them")
    parser.add_argument("--group", help="a column that says which questions belong together, such as a document")
    parser.add_argument("--id", help="the column with the question's id")
    parser.add_argument("--variant", help="the column with the variant's name, when each row is one variant's result")
    parser.add_argument("--score", help="the column with the score, in the same layout")
    args = parser.parse_args()
    report(*load(args), args)


if __name__ == "__main__":
    main()
