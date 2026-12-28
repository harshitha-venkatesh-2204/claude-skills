"""Works out what asking a model several times and taking a vote would add, and what it costs.

Usage:
    python vote_gain.py runs.csv --base small > report.md

runs.csv holds one row per answer, with the question's id, the answer, the right answer, and the model if there are
several. Votes can be checked for every model that answered each question three times or more. The script goes through
all the votes that the recorded answers could have made, so a few runs go a long way, and it doesn't call any model.
With several models it also tries a council of them, and a cheap model that hands over when two of its answers differ.
Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import io
import json
import math
import re
import sys
from collections import Counter
from functools import lru_cache
from math import comb
from typing import NamedTuple, Optional

ID_NAMES = ["question_id", "qid", "id", "item_id", "item", "question", "example_id", "sample_id", "case_id", "case",
            "test_id", "task_id"]
MODEL_NAMES = ["model", "model_name", "system", "config", "setting", "variant"]
ANSWER_NAMES = ["model_answer", "prediction", "predicted", "pred", "final_answer", "answer", "choice", "vote", "label",
                "response", "output"]
KEY_NAMES = ["key", "gold", "right_answer", "correct_answer", "expected", "expected_answer", "reference", "target",
             "truth", "ground_truth", "gold_answer", "gold_label", "answer_key", "label", "answer"]
MARK_NAMES = ["correct", "is_correct", "passed", "pass", "score", "result", "mark", "grade"]
PRICE_NAMES = ["price", "cost", "usd", "price_usd", "cost_usd", "total_cost"]
YES = {"1", "1.0", "true", "yes", "y", "pass", "passed", "correct", "right"}
NO = {"0", "0.0", "false", "no", "n", "fail", "failed", "incorrect", "wrong"}
BLANK = {"", "na", "n/a", "nan", "null", "none"}
MONEY = "$\u20ac\u00a3"     # dollar, euro and pound

RIGHT = "\0right"         # stands for the right answer, whatever its text is
MIN_QUESTIONS = 20
MIN_GROUPS = 10
MIN_SHARE = 0.95          # a model needs its answers to this share of the questions
MAX_MODELS = 9
VOTES = (3, 5, 7, 9)
SHOWN = 12                # ids in the list of questions that are always wrong


class Tally(NamedTuple):
    """How often each answer to one question came up: the right one, each wrong one, and no answer at all."""
    right: int
    wrongs: tuple
    blank: int

    @property
    def runs(self):
        return self.right + sum(self.wrongs) + self.blank


class Way(NamedTuple):
    """One way to ask: the chance of a right answer for every question, and what it takes on average."""
    name: str
    scores: list
    calls: float
    price: Optional[float]


def fail(message):
    print(f"vote_gain: {message}", file=sys.stderr)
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


def find_columns(columns, names):
    """The columns that have one of the known names, the best known name first."""
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return [lower[name] for name in names if name in lower]


def find_column(columns, wanted, names):
    """The column asked for, or the first known name in the file, or None."""
    if wanted and wanted not in columns:
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    return wanted or next(iter(find_columns(columns, names)), None)


def column_names(rows):
    return list(dict.fromkeys(name for row in rows for name in row))


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def tidy(text):
    """Answers that differ only in case, spaces, brackets, a full stop or the way a number is written are the same."""
    text = " ".join(text.split()).strip(" .:*()[]\"'").casefold()
    try:
        number = float(re.sub(rf"[{MONEY}%]|,(?=\d{{3}}\b)", "", text))
    except ValueError:
        return text
    return f"{number:.12g}" if math.isfinite(number) else text


class Records:
    """The answers of every model to every question, with the right ones already marked as RIGHT."""

    def __init__(self, args):
        self.args, self.notes, self.keys, self.prices = args, [], {}, {}
        self.answers, self.groups = {}, {}
        self.rows, wanted = read_rows(args.file), split_names(args.models)
        if args.runs:
            wanted = self.unfold(split_names(args.runs), wanted)
        self.columns = column_names(self.rows)
        self.read(wanted)
        self.put_in_order(wanted)
        self.keep_complete()

    def unfold(self, runs, others):
        """Turns one row per question, with a column for every answer, into one row per answer."""
        args, columns = self.args, column_names(self.rows)
        for name in [*runs, *others, args.group]:
            find_column(columns, name, [])
        base = args.base if args.base and args.base not in others else "the model"
        free = [column for column in columns if column not in runs + others]
        id_col = find_column(free, args.id, ID_NAMES)
        key_col = find_column(free, args.key, KEY_NAMES)
        rows, self.rows = self.rows, []
        for number, row in enumerate(rows, 1):
            for column in runs + others:
                self.rows.append({"id": row.get(id_col, "") or f"row {number}", "group": row.get(args.group, ""),
                                  "model": column if column in others else base, "key": row.get(key_col, ""),
                                  "answer" if key_col else "mark": row.get(column, "")})
        args.id, args.model, args.group = "id", "model", "group" if args.group else None
        args.answer, args.key, args.mark = ("answer", "key", None) if key_col else (None, None, "mark")
        return [base] + others if others else []

    def read(self, wanted):
        """Reads one row per answer."""
        args, columns = self.args, self.columns
        id_col = find_column(columns, args.id, [])
        if not id_col:                      # a question has several rows, so an id that never repeats is another one
            id_col = next((column for column in find_columns(columns, ID_NAMES)
                           if len({row.get(column, "") for row in self.rows}) < len(self.rows)), None)
        if not id_col:
            fail("Could not find the question's id, which has to be on every row. Name its column with --id. The "
                 f"columns are: {', '.join(columns)}.")
        model_col = find_column(columns, args.model, MODEL_NAMES)
        group_col = find_column(columns, args.group, [])
        answer_col, key_col, mark_col = self.answer_columns()
        self.guessed = not answer_col       # nobody knows then whether two wrong answers were alike
        labels = {tidy(row.get(key_col, "")) for row in self.rows} if key_col else set()
        self.empty = BLANK - labels | {""}  # none can be a right answer
        for row in self.rows:
            question = row.get(id_col, "")
            model = row.get(model_col, "") if model_col else "the model"
            if not question or not model or wanted and model not in wanted:
                continue
            text = row.get(answer_col, "") if answer_col else "wrong"
            answer = self.compared(question, text, row.get(key_col, "")) if key_col else \
                self.marked(row.get(mark_col, ""), text)
            self.answers.setdefault(model, {}).setdefault(question, []).append(answer)
            self.groups.setdefault(question, row.get(group_col, "") if group_col else question)
        self.read_prices(model_col)
        if mark_col and answer_col:
            self.notes.append("Answers that are marked as right count as the same answer, however they are worded.")

    def read_prices(self, model_col):
        """The average price of a call for each model, from a column or from --price small=0.0004,large=0.006."""
        named = "=" in (self.args.price or "")
        pairs = [part.rsplit("=", 1) for part in split_names(self.args.price)] if named else []
        column = None if named else find_column(self.columns, self.args.price, PRICE_NAMES)
        if column:
            pairs = [(row.get(model_col, "") if model_col else "the model", row.get(column, "")) for row in self.rows]
        seen = {}
        for model, text in pairs:
            try:
                seen.setdefault(model.strip(), []).append(float(text.strip().strip(MONEY).replace(",", "")))
            except ValueError:
                if named:
                    fail(f"Could not read the price in {model}={text}.")
        missing = [model for model in self.answers if model not in seen]
        if named and missing:
            fail(f"--price has no price for {listing(missing)}.")
        self.prices = {} if missing else {model: average(prices) for model, prices in seen.items()}

    def answer_columns(self):
        """The columns with the answer, the right answer, and a mark that says right or wrong."""
        args, columns = self.args, self.columns
        find_column(columns, args.answer, []), find_column(columns, args.key, [])
        answers = [args.answer] if args.answer else find_columns(columns, ANSWER_NAMES)
        keys = [args.key] if args.key else find_columns(columns, KEY_NAMES)
        mark = find_column(columns, args.mark, MARK_NAMES)
        if mark and mark.lower() == "correct" and not args.mark:        # it can also hold the right answer
            if any(row.get(mark, "").lower() not in YES | NO | BLANK for row in self.rows):
                keys, mark = keys + [mark], None
        pairs = [(answer, key, None) for key in keys for answer in answers if answer != key]
        if pairs and not args.mark:
            return pairs[0]
        if not mark:
            fail("Could not find both the answer and the right one. Name their columns with --answer and --key, or "
                 f"the column that says right or wrong with --mark. The columns are: {', '.join(columns)}.")
        return next((answer for answer in answers if answer != mark), None), None, mark

    def compared(self, question, text, key):
        """RIGHT when the answer is the same as the key, else the answer's text."""
        answer, key = tidy(text), tidy(key)
        if not key:
            fail(f"There is no right answer for question {question}.")
        if self.keys.setdefault(question, key) != key:
            fail(f"Question {question} has two different right answers. Does another question have the same id?")
        return RIGHT if answer == key else "" if answer in self.empty else answer

    def marked(self, mark, text):
        """The same from a mark that says right or wrong."""
        mark, answer = mark.strip().lower(), tidy(text)
        if mark in YES:
            return RIGHT
        if mark in NO:
            return "" if answer in self.empty else answer
        if mark in BLANK:
            return ""
        fail(f"{mark!r} doesn't say right or wrong. A vote needs answers that are one or the other.")

    def put_in_order(self, wanted):
        """The models in the order a council asks them: as named, or the cheap ones first."""
        missing = [name for name in wanted if name not in self.answers]
        if missing or not self.answers:
            fail(f"No answers from {missing[0]!r}. The models are: {', '.join(self.answers)}." if missing else
                 f"Found no answers in {self.args.file}.")
        self.models = wanted or sorted(self.answers, key=lambda model: self.prices.get(model, 0))
        if len(self.models) > MAX_MODELS:
            fail(f"{len(self.models)} models are too many to compare. Name the ones that you would really use, "
                 f"{MAX_MODELS} at the most, with --models.")

    def keep_complete(self):
        """Every way to ask has to be tried on the same questions."""
        questions, self.size = list(self.groups), {}
        for model in self.models:
            counts = sorted((len(self.answers[model].get(question, ())) for question in questions), reverse=True)
            self.size[model] = counts[math.ceil(MIN_SHARE * len(counts)) - 1]
            if not self.size[model]:
                fail(f"{model} answered only {counts.index(0):,} of the {len(questions):,} questions, and all models "
                     "need the same ones. To leave it out, name the others with --models.")
        self.questions = [question for question in questions
                          if all(len(self.answers[model].get(question, ())) >= self.size[model]
                                 for model in self.models)]
        gone, left = len(questions) - len(self.questions), len(self.questions)
        if gone:
            self.notes.append(f"{count(gone, 'question')} without all the answers {'was' if gone == 1 else 'were'} "
                              "left out. If the model gave no answer there, add an empty one, which counts as wrong.")
        if left < MIN_QUESTIONS:
            fail(f"{count(left, 'question')} with all the answers {'is' if left == 1 else 'are'} too few. Use at "
                 f"least {MIN_QUESTIONS}, and 100 or more if you can.")
        groups = len({self.groups[question] for question in self.questions})
        if groups < MIN_GROUPS:
            fail(f"The questions come in only {count(groups, 'group')}, and that is too few to say how sure a gain is. "
                 f"Use at least {MIN_GROUPS}.")

    def tallies(self, model):
        found = []
        for question in self.questions:
            counts = Counter(self.answers[model][question])
            right, blank = counts.pop(RIGHT, 0), counts.pop("", 0)
            found.append(Tally(right, tuple(sorted(counts.values())), blank))
        return found


# Counting votes: what the recorded answers to one question could have done

@lru_cache(None)
def vote(tally, votes):
    """The chance that a vote gets it right, and the chance that it does so when the first answer was right already.

    Goes through every set of `votes` answers. When answers tie, the one that came first wins, and that is each of
    them equally often.
    """
    won = kept = 0
    for mine in range(1, min(tally.right, votes) + 1):
        ways = {(votes - mine, 1): comb(tally.right, mine)}     # answers still to draw, and how many share the lead
        for wrong in tally.wrongs:
            after = Counter()
            for (left, leaders), number in ways.items():
                for taken in range(min(wrong, mine, left) + 1):
                    after[left - taken, leaders + (taken == mine)] += number * comb(wrong, taken)
            ways = after
        for (left, leaders), number in ways.items():
            number *= comb(tally.blank, left)
            won += number / leaders
            kept += number * mine / votes
    every = comb(tally.runs, votes)
    return won / every, kept / every


@lru_cache(None)
def calls(tally, votes):
    """How many calls the same vote takes when you stop as soon as one answer has more than half of the votes."""
    need, runs = votes // 2 + 1, tally.runs
    taken, going = 0.0, 1.0
    for number in range(need, votes + 1):
        ends = sum(comb(same, need - 1) * comb(runs - same, number - need) * (same - need + 1)
                   for same in (tally.right, *tally.wrongs) if same >= need)
        ends /= comb(runs, number - 1) * (runs - number + 1)
        taken += number * ends
        going -= ends
    return taken + votes * going


def all_different(counts, blank, size):
    """In how many ways `size` answers can be drawn so that no two match. An empty answer never matches."""
    ways = [1] + [0] * size
    for same in counts:
        for taken in range(size, 0, -1):
            ways[taken] += ways[taken - 1] * same
    return sum(ways[taken] * comb(blank, size - taken) for taken in range(size + 1))


@lru_cache(None)
def until_match(tally, most):
    """The chance of a right answer, and the calls, when you ask until two answers match, `most` times at the most."""
    right, wrongs, blank = tally
    won = sum(right * (right - 1) * all_different(wrongs, blank, number - 2)
              / comb(tally.runs, number - 1) / (tally.runs - number + 1) for number in range(2, most + 1))
    won += sum(right * all_different(wrongs, 0, given - 1) * comb(blank, most - given) / given
               for given in range(1, most + 1)) / comb(tally.runs, most)       # no match, so the first answer counts
    return won, sum(all_different((right, *wrongs), blank, number) / comb(tally.runs, number)
                    for number in range(most))


def match(tally):
    """The chance that two answers match, and that they match and are right."""
    pairs = comb(tally.runs, 2)
    right = comb(tally.right, 2) / pairs
    return right + sum(comb(same, 2) for same in tally.wrongs) / pairs, right


def council(shares):
    """One answer from each model in turn, until one answer has more than half of the votes.

    `shares` says for every model how often it gives each answer. Returns the chance of a right answer, and the chance
    for each model that it gets asked. When answers tie, the one backed by the model asked last wins.
    """
    need, states, won, asked = len(shares) // 2 + 1, {(): 1.0}, 0.0, []
    for share in shares:
        asked.append(sum(states.values()))
        after = Counter()
        for votes, chance in states.items():
            for answer, part in share.items():
                now = dict(votes)
                same = now.pop(answer, 0) + 1
                if answer and same >= need:
                    won += chance * part * (answer == RIGHT)
                    continue
                if answer:
                    now[answer] = same                  # goes to the end, so the order says who was backed last
                after[tuple(now.items())] += chance * part
        states = after
    for votes, chance in states.items():
        top = max((same for _, same in votes), default=0)
        won += chance * ([answer for answer, same in votes if same == top][-1:] == [RIGHT])
    return won, asked


# Comparing ways to ask

class Check:
    """Every way to ask, tried on the same questions, to compare with one call of the base model.

    The votes of one model are looked at more closely. That is the base model if it has the answers for it.
    """

    def __init__(self, records, base):
        self.records, self.base, self.models = records, base, records.models
        self.size, self.prices = records.size, records.prices
        self.groups = [records.groups[question] for question in records.questions]
        self.tallies = {model: records.tallies(model) for model in self.models}
        self.once = {model: self.way(model, "once", [tally.right / tally.runs for tally in self.tallies[model]], 1)
                     for model in self.models}
        voter = base if self.size[base] >= 3 else max(self.models, key=self.size.get)
        self.voter = voter if self.size[voter] >= 3 or self.size[base] < 2 else base
        self.votes = {votes: self.voting(self.voter, votes) for votes in self.numbers(self.size[self.voter])}
        self.ways = [*self.once.values(), *self.votes.values()]
        if self.votes:
            self.add_until_match()
        self.ways += [self.voting(model, 3) for model in self.models if model != self.voter and self.size[model] >= 3]
        self.ways += [self.hand_over(first, second) for first, second in self.pairs()]
        self.council = self.ask_council() if len(self.models) >= 3 else None
        if self.council:
            self.ways.append(self.council)

    def pairs(self):
        """Which model could be asked twice, and which one could step in when those two answers differ."""
        found = [(self.voter, other) for other in self.models if other != self.voter]
        found += [(other, self.base) for other in self.models if other not in (self.voter, self.base)
                  and self.prices.get(other, 0) <= self.prices.get(self.base, 0)]
        return [(first, second) for first, second in found if self.size[first] >= 2]

    @staticmethod
    def numbers(size):
        """How many votes to try with so many runs: 3 to 9, and the most there are, to show how much is left."""
        most = min(size, 25)
        most -= 1 - most % 2
        return [votes for votes in VOTES if votes <= size] + ([most] if most > VOTES[-1] else [])

    def way(self, model, text, scores, number):
        name = text if len(self.models) == 1 else f"{model}, {text}"
        return Way(name, scores, number, self.prices[model] * number if self.prices else None)

    def voting(self, model, votes):
        tallies = self.tallies[model]
        return self.way(model, f"{votes} votes", [vote(tally, votes)[0] for tally in tallies],
                        average([calls(tally, votes) for tally in tallies]))

    def add_until_match(self):
        most = min(self.size[self.voter], VOTES[-1])
        scores, taken = zip(*(until_match(tally, most) for tally in self.tallies[self.voter]))
        way = self.way(self.voter, f"until 2 answers match ({most} at most)", list(scores), average(taken))
        if way.calls > self.votes[3].calls + 1e-9:      # the same as 3 votes when no question has 3 different answers
            self.ways.append(way)

    def hand_over(self, first, second):
        """One model twice, and another one only when those two answers differ."""
        pairs = [match(tally) for tally in self.tallies[first]]
        scores = [right + (1 - same) * other for (same, right), other in zip(pairs, self.once[second].scores)]
        handed = 1 - average([same for same, _ in pairs])
        price = 2 * self.prices[first] + handed * self.prices[second] if self.prices else None
        return Way(f"{first} twice, then {second} if they differ", scores, 2 + handed, price)

    def ask_council(self):
        scores, turns, agree, any_right = [], [], [], []
        for question in self.records.questions:
            shares = []
            for model in self.models:
                given = self.records.answers[model][question]
                shares.append({answer: number / len(given) for answer, number in Counter(given).items()})
            won, asked = council(shares)
            scores.append(won)
            turns.append(asked)
            agree.append(sum(math.prod(share.get(answer, 0) for share in shares) for answer in shares[0] if answer))
            any_right.append(1 - math.prod(1 - share.get(RIGHT, 0) for share in shares))
        self.agree, self.any_right = average(agree), average(any_right)
        asked = [average(turn) for turn in zip(*turns)]
        price = sum(turn * self.prices[model] for turn, model in zip(asked, self.models)) if self.prices else None
        return Way(f"council of {listing(self.models)}", scores, sum(asked), price)

    def against(self, way, other):
        """How much better one way is than another, with the range that holds the real gain 95 times in 100."""
        return margin([a - b for a, b in zip(way.scores, other.scores)], self.groups)

    def by_cost(self):
        """The ways from cheap to expensive, and the names of those that aren't clearly better than a cheaper one."""
        ways = sorted(self.ways, key=lambda way: (way.price if self.prices else way.calls, -average(way.scores)))
        return ways, {way.name for number, way in enumerate(ways)
                      if any(self.against(way, cheaper)[1] <= 0 for cheaper in ways[:number])}


def average(numbers):
    return sum(numbers) / len(numbers)


def margin(numbers, groups):
    mean, sums = average(numbers), Counter()
    for number, group in zip(numbers, groups):                  # questions that belong together count as one
        sums[group] += number - mean
    size = len(sums)
    error = math.sqrt(size / (size - 1) * sum(total ** 2 for total in sums.values())) / len(numbers)
    z, free = 1.959964, size - 1
    t = z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2)       # Student's t
    return mean, mean - t * error, mean + t * error


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def tenths(gain, sign=""):
    """A gain in points with one decimal."""
    text = f"{100 * gain:{sign}.1f}"
    return "0.0" if float(text) == 0 else text


def points(gain):
    return f"{tenths(gain)} point{'' if tenths(gain) == '1.0' else 's'}"


def change(gain, low, high):
    """A gain with its range, as in +2.1 (0.9 to 3.3)."""
    return f"{tenths(gain, '+')} ({tenths(low)} to {tenths(high)})"


def money(amount):
    """Two decimals, or two digits when it is less than a tenth."""
    if amount <= 0 or amount >= 0.1:
        return f"{amount:,.2f}"
    return f"{amount:.{1 - math.floor(math.log10(amount))}f}"


def report(records, args):
    check = Check(records, choose_base(records, args.base))
    print("# Vote gain\n")
    if check.votes:
        print(vote_verdict(check) + "\n")
    elif check.council:
        print(council_verdict(check) + "\n")
    else:
        print("No model has three answers to each question, and a vote takes three. What can be checked is one model "
              "asked twice, with another one stepping in when the two answers differ.\n")
    notes = records.notes + answer_notes(check)
    if notes:
        print("".join(f"- {note}\n" for note in notes))
    print_ways(check)
    if check.votes:
        print_limits(check)
    if check.size[check.voter] >= 2:
        print_matches(check)
    if check.council:
        print_council(check)
    print_method(check)
    print_next(check)


def choose_base(records, wanted):
    models, size = records.models, records.size
    if wanted and wanted not in models:
        fail(f"No answers from {wanted!r}. The models are: {', '.join(models)}.")
    base = wanted or max((model for model in records.answers if model in models), key=size.get)
    if max(size.values()) < 3 and len(models) < 3 and (len(models) < 2 or max(size.values()) < 2):
        fail(f"{count(max(size.values()), 'answer')} per question can't make a vote. Run the model on the same "
             "questions until each has at least three answers. Five are better.")
    return base


def vote_verdict(check):
    three, once = check.votes[3], check.once[check.voter]
    gain, low, high = check.against(three, once)
    start = (f"**Asking {'' if len(check.models) == 1 else check.voter + ' '}three times and taking a vote gets "
             f"{pct(average(three.scores))} right")
    won, kept = (average(part) for part in zip(*(vote(tally, 3) for tally in check.tallies[check.voter])))
    if low > 0:
        text = (f"{start}, {points(gain)} more than asking once.** The real gain is very likely between {tenths(low)} "
                f"and {points(high)}. Each extra right answer takes about {(three.calls - 1) / gain:,.0f} extra calls.")
    elif high < 0:
        text = (f"{start}, {points(-gain)} less than asking once.** The real loss is very likely between "
                f"{tenths(-high)} and {points(-low)}.")
    else:
        text = (f"{start}, and asking once {pct(average(once.scores))}. That isn't a clear difference.** The real one "
                f"is very likely between {tenths(low)} and {tenths(high, '+')} points.")
    return (f"{text} Of 100 questions, the vote fixes {tenths(won - kept)} that one call gets wrong and spoils "
            f"{tenths(average(once.scores) - kept)} that it gets right. If you stop as soon as two answers match, it "
            f"takes {three.calls:.1f} calls and gives the same result.")


def council_verdict(check):
    """A council has to beat each of its members, so it is compared with the one that comes closest."""
    ranges = {model: check.against(check.council, check.once[model]) for model in check.models}
    rival = min(check.models, key=lambda model: ranges[model][1])
    gain, low, high = ranges[rival]
    start = f"**A council of {listing(check.models)} gets {pct(average(check.council.scores))} right. That "
    if low > 0:
        start += "is more than any of them gets alone.** The one that comes closest is"
    else:
        start += f"{'is less than' if high < 0 else 'is not clearly more than'} {rival} gets alone.** One call of"
    return (f"{start} {rival}{', with' if low > 0 else ' gets'} {pct(average(check.once[rival].scores))}, so the "
            f"difference is {change(gain, low, high)}.")


def answer_notes(check):
    """What the answers themselves say about whether a vote can work."""
    notes, voter, tallies = [], check.voter, check.tallies[check.voter]
    right = average(check.once[voter].scores)
    same = average([match(tally)[0] for tally in tallies]) if check.size[voter] >= 2 else 1
    if right < 0.05:
        notes.append(f"Only {pct(right)} of the answers of {voter} match the key. Check that both are written the same "
                     "way, because they are compared word for word.")
    elif same < 0.3:
        notes.append(f"Two answers of {voter} to the same question match only {pct(same, 0)} of the time. If they are "
                     "sentences, boil each one down to its final answer first.")
    if check.records.guessed:
        note = ("The file only says right or wrong, so all wrong answers count as the same one. That is exact for yes "
                "or no questions and the worst case for others.")
        if check.votes:
            best = [vote(tally._replace(wrongs=(1,) * sum(tally.wrongs)), 3)[0] for tally in tallies]
            note += f" If no two wrong answers were alike, three votes would get {pct(average(best))} right."
        notes.append(note)
    blanks = sum(tally.blank for tally in tallies)
    if blanks:
        notes.append(f"{count(blanks, 'answer')} of {voter} {'is' if blanks == 1 else 'are'} empty, which counts as "
                     "wrong and gets no vote. Asking again only after an empty answer is the cheapest fix for those.")
    groups = len(set(check.groups))
    if groups < len(check.groups):
        notes.append(f"The {len(check.groups):,} questions come in {count(groups, 'group')}, and the ranges allow for "
                     "that.")
    if len(check.models) > 1 and not check.prices:
        notes.append("The file has no price for each call, so this can't say which way gives the most for the money.")
    return notes


def print_ways(check):
    once, alone, priced = check.once[check.base], len(check.models) == 1, bool(check.prices)
    print("## Ways to ask\n")
    heads = ["Way to ask", "Right", "Against one call" + ("" if alone else f" of {check.base}"), "Calls"]
    heads += ["Price of 1,000 questions", "One more right answer costs"] if priced else \
        ["Extra calls for one more right answer"] if alone else []
    print("| " + " | ".join(heads) + " |")
    print("| " + " | ".join("---" for _ in heads) + " |")
    ways, starred = check.by_cost() if alone or priced else (check.ways, set())
    dash = False
    for way in ways:
        gain, low, high = check.against(way, once)
        cells = [way.name + (" *" if way.name in starred else ""), pct(average(way.scores)),
                 "" if way is once else change(gain, low, high), "1" if way.calls == 1 else f"{way.calls:.1f}"]
        extra = way.price - once.price if priced else way.calls - 1
        each = "" if way is once else "-" if low <= 0 else "nothing" if extra <= 0 else \
            money(extra / gain) if priced else f"{extra / gain:,.0f}"
        cells += [money(1000 * way.price), each] if priced else [each] if alone else []
        dash = dash or cells[-1] == "-"
        print("| " + " | ".join(cells) + " |")
    print("\n" + ("A star means that it isn't clearly better than a cheaper way in the table. " if starred else "")
          + ("A dash means that there is no clear gain. " if dash else "")
          + "The range after each difference holds the real one in about 95 of 100 cases. Calls are counted for "
          "stopping as soon as the vote is decided.\n")
    if len(check.votes) > 1:
        most = max(check.votes)
        gain, low, high = check.against(check.votes[most], check.votes[3])
        print(f"Going from 3 votes to {most} " + (f"adds {points(gain)} more, between {tenths(low)} and "
              f"{tenths(high)}.\n" if low > 0 else f"doesn't clearly add anything: {change(gain, low, high)}.\n"))


def print_limits(check):
    tallies, size = check.tallies[check.voter], check.size[check.voter]
    total = len(tallies)
    always = sum(tally.right == tally.runs for tally in tallies)
    never = sum(not tally.right for tally in tallies)
    mixed = total - always - never
    leads = sum(tally.right > max(tally.wrongs, default=0) for tally in tallies) - always
    behind = sum(0 < tally.right < max(tally.wrongs, default=0) for tally in tallies)
    more = "" if all(tally.runs == size for tally in tallies) else " or more"
    whose = "" if len(check.models) == 1 else f" from {check.voter}"
    print("## What votes can't fix\n")
    print(f"There are {size}{more} answers{whose} to each question. {always:,} of the {total:,} questions "
          f"({pct(always / total, 0)}) were right every time and {never:,} ({pct(never / total, 0)}) wrong every time, "
          f"and no number of votes changes those. The other {mixed:,} went both ways. The right answer leads in "
          f"{leads:,} of them, where votes help, and a wrong one leads in {behind:,}, where votes hurt."
          + (f" In {mixed - leads - behind:,} neither leads." if mixed > leads + behind else "") + "\n")
    right, three = average(check.once[check.voter].scores), average(check.votes[3].scores)
    luck = right ** 2 * (3 - 2 * right)
    if right > 0.5 and luck > three + 0.005:
        print(f"If every mistake were bad luck, three votes would get {pct(luck)} right or more. They get "
              f"{pct(three)}, because the same questions go wrong again and again.\n")


def print_matches(check):
    same, both = (average(part) for part in zip(*(match(tally) for tally in check.tallies[check.voter])))
    print("## When two answers match\n")
    if not 0.005 < same < 0.995:
        print(f"Two answers {'nearly always' if same > 0.5 else 'hardly ever'} match, so comparing them says "
              "nothing.\n")
        return
    matching, differing = both / same, (average(check.once[check.voter].scores) - both) / (1 - same)
    print(f"Two answers{'' if len(check.models) == 1 else ' of ' + check.voter} match on {pct(same, 0)} of the "
          f"questions, and then they are right {pct(matching, 0)} of the time. When they differ, each of them is right "
          f"only {pct(differing, 0)} of the time. "
          + (f"So those {pct(1 - same, 0)} are the place for a better model or a person.\n"
             if matching > differing + 0.1 else "That is no useful warning.\n"))


def print_council(check):
    *first, last = check.models
    print(f"## A council of {listing(check.models)}\n")
    if check.votes:
        print(council_verdict(check) + "\n")
    print((f"First {listing(first)} answer, and {last} decides when they differ. That takes " if len(first) == 2 else
           "They answer in this order until more than half of them agree. In a tie, the answer backed by the one asked "
           "last counts. That takes ")
          + f"{check.council.calls:.1f} calls. All {len(check.models)} give the same answer on {pct(check.agree, 0)} "
          f"of the questions. At least one of them is right on {pct(check.any_right, 0)}, and no way of choosing "
          "between their answers can get more.\n")


def print_method(check):
    print("## How this was worked out\n")
    sizes = [f"{check.size[model]} from {model}" for model in check.models]
    print(f"The file has {len(check.groups):,} questions and for each of them "
          + (f"{check.size[check.voter]} answers" if len(sizes) == 1 else listing(sizes)) + ". The script went through "
          "all the votes that these answers could have made, not only the first one, and took the average. The ranges "
          "are for new questions of the same kind.\n")
    print("## What this can't tell\n")
    print("- What more votes would do than there are answers here.")
    print("- How good one call is at other settings. Here, one call means one of these runs. A single call at "
          "temperature 0 can do as well as a vote, so record that too, as a model of its own.")
    if not check.records.guessed:
        print("- Whether two answers mean the same. They were compared as text, without case, extra spaces and the "
              "way that numbers are written.")
    print()


def print_next(check):
    tallies = check.tallies[check.voter]
    print("## Next\n")
    wrong = [question for question, tally in zip(check.records.questions, tallies) if not tally.right]
    if check.votes and wrong:
        print("- Read the questions that were wrong every time, because votes can't fix them: "
              f"{', '.join(wrong[:SHOWN])}{f' and {len(wrong) - SHOWN:,} more' if len(wrong) > SHOWN else ''}.")
    if check.votes:
        gain, low, high = check.against(check.votes[3], check.once[check.voter])
        needed = len(tallies) * ((high - low) / 2 / 1.96 * (1.96 + 0.84) / gain) ** 2 if low <= 0 < gain else 0
        if 0 < needed < 100000:
            size = 10 ** max(0, len(str(int(needed))) - 2)
            print(f"- If the gain is really {points(gain)}, about {math.ceil(needed / size) * size:,} questions with "
                  "as many runs would show it 8 times in 10.")
    if check.size[check.voter] in (3, 4):
        print("- Next time, record five answers to each question. For the same number of calls, that tells more than "
              "three answers to more questions.")
    print("- Whichever way you ask, stop as soon as the vote is decided. The other calls can't change it.")


def main():
    parser = argparse.ArgumentParser(description="What would asking several times and taking a vote add?")
    parser.add_argument("file", help="the recorded answers. CSV or JSON lines")
    parser.add_argument("--base", help="the model you use now, to compare everything with one call of it")
    parser.add_argument("--models", help="the models to use, separated by commas, in the order a council would ask "
                                         "them. The last one breaks ties, so name the one you trust most last")
    parser.add_argument("--runs", help="the columns with repeated answers of one model, when each row is a question")
    parser.add_argument("--group", help="a column that says which questions belong together, such as a document")
    parser.add_argument("--id", help="the column with the question's id")
    parser.add_argument("--model", help="the column with the model's name")
    parser.add_argument("--answer", help="the column with the model's answer")
    parser.add_argument("--key", help="the column with the right answer")
    parser.add_argument("--mark", help="the column that says right or wrong, when there is no right answer to compare")
    parser.add_argument("--price", help="the column with the price of each call, or the price for each model, as in "
                                        "small=0.0004,large=0.006")
    args = parser.parse_args()
    report(Records(args), args)


if __name__ == "__main__":
    main()
