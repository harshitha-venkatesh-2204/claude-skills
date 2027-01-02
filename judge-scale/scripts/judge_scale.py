"""Works out how many of an LLM judge's grades mean something, and whether fewer grades would do.

Usage:
    python judge_scale.py grades.csv > report.md
    python judge_scale.py grades.csv --criteria accuracy,tone > report.md

grades.csv holds one row for each grade: the answer, the number of the run and the grade. Answers that were graded
twice or more show which grades hold up. Grades from people can be in the file too. The script says how much of its
scale the judge uses, how much of that holds up, which grades can be merged, and what pass or fail would cost.
Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import io
import itertools
import json
import math
import random
import re
import sys
from collections import Counter

ITEM_NAMES = ["answer_id", "response_id", "output_id", "item_id", "case_id", "question_id", "qid", "task_id", "test_id",
              "example_id", "doc_id", "request_id", "prompt_id", "item", "case", "question", "task", "test", "example",
              "document", "doc", "id", "prompt", "input", "name", "answer", "response", "output"]
VERSION_NAMES = ["system", "system_id", "model", "model_name", "version", "variant", "agent", "assistant",
                 "candidate", "prompt_version", "config", "arm", "setup"]
TEXT_NAMES = ["answer", "response", "output", "completion", "summary"]
JUDGE_NAMES = ["judge", "judge_model", "judge_name", "grader", "rater", "evaluator", "scorer"]
CRITERION_NAMES = ["criterion", "criteria", "metric", "dimension", "aspect", "rubric"]
RUN_NAMES = ["run", "trial", "attempt", "epoch", "repeat", "repetition", "round", "run_id", "seed"]
GRADE_NAMES = ["grade", "grades", "score", "scores", "rating", "ratings", "judge_grade", "judge_score",
               "judge_rating", "stars", "points", "mark", "value", "verdict", "label", "result", "passed", "pass"]
PEOPLE_NAMES = ["human", "human_grade", "human_score", "human_rating", "people", "expert", "expert_score", "gold",
                "gold_score"]
TALK = re.compile("reason|expla|comment|ration|critique|time|date|cost|token|latency", re.I)
FAIL = {"false", "no", "n", "fail", "failed", "incorrect", "wrong"}
PASS = {"true", "yes", "y", "pass", "passed", "correct", "right"}
EMPTY = {"", "na", "nan", "null", "none"}
MIN_TWICE = 20
MIN_PEOPLE = 30
MOST = 12           # a finer scale is first cut into at most so many parts
MOST_GRADES = 201   # 0 to 100 in half points
MOST_COST = 3       # the logarithm of twenty times as many answers, which stands for no use at all
NEARLY = 1.1        # fewer grades do nearly as well if they take at most a tenth more answers
DETAILS = 6
LISTED = 5


def fail(message):
    print(f"judge_scale: {message}", file=sys.stderr)
    sys.exit(2)


# Reading the file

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
            csv.field_size_limit(2 ** 31 - 1)               # a cell can hold a whole conversation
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


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def plain(text):
    """Very good, very_good and Very-Good all become "verygood"."""
    return re.sub(r"[\s_\-/]+", "", text).lower()


class Judge:
    """The grades of one judge for one criterion."""

    def __init__(self, name):
        self.name, self.answers, self.people = name, {}, {}     # answer: its grades, answer: what people say


class Grades:
    """Reads the file and sorts its grades by judge and criterion, and by answer."""

    def __init__(self, args):
        self.args, self.notes = args, []
        self.rows = read_rows(args.file)
        self.columns = list(dict.fromkeys(name for row in self.rows for name in row))
        self.order = [plain(word) for word in split_names(args.order)]
        self.names = dict(enumerate(split_names(args.order), 1))        # grades that are words
        self.whole = self.whole_scale()
        self.criteria = self.named(args.criteria)
        self.grade_cols = self.criteria or self.named(args.grade) or self.find_grades()
        self.item = self.pick(args.item, ITEM_NAMES, lambda name: name not in self.grade_cols)
        if not self.item:
            fail(f"Could not find the column with the answer. Name it with --item. The columns are: "
                 f"{', '.join(self.columns)}.")
        self.run = self.pick(args.run, RUN_NAMES, lambda name: len(self.values(name)) > 1)
        self.by = self.named(args.by) or [name for names in (JUDGE_NAMES, CRITERION_NAMES)
                                          for name in self.known(names)[:1] if name != self.run]
        self.people = self.pick(args.people if args.people in self.columns else None,
                                [] if args.people else PEOPLE_NAMES, self.is_grade)
        if args.people and not self.people and not any(args.people in self.values(name) for name in self.by):
            fail(f"{args.people!r} is neither a column of the file nor a judge in it.")
        taken = {self.item, self.run, self.people, *self.grade_cols, *self.by}
        self.parts = self.named(args.version) or [name for name in self.known(VERSION_NAMES)
                                                  if name not in taken and len(self.values(name)) > 1]
        self.parts += [name for name in self.known(TEXT_NAMES) if name not in taken and name not in self.parts]
        self.collect(taken | set(self.parts))

    def whole_scale(self):
        """All grades that the judge could give, if the person said so."""
        ends = re.fullmatch(r"(-?\d+)\s*(?:-|to)\s*(-?\d+)", self.args.scale or "")
        if self.args.scale and not (ends and int(ends[1]) < int(ends[2]) <= int(ends[1]) + 100):
            fail("Give the lowest and the highest grade of the scale, such as --scale 1-5.")
        return list(self.names) or (list(range(int(ends[1]), int(ends[2]) + 1)) if ends else [])

    def values(self, column):
        return {row.get(column, "") for row in self.rows} - {""}

    def known(self, names):
        """The columns of the file that have one of these names, in the order of the names."""
        lower = {column.lower().replace(" ", "_"): column for column in self.columns}
        return [lower[name] for name in names if name in lower]

    def named(self, text):
        """The columns that the person named."""
        for name in split_names(text):
            if name not in self.columns:
                fail(f"No column named {name!r}. The columns are: {', '.join(self.columns)}.")
        return split_names(text)

    def pick(self, wanted, names, fits=lambda name: True):
        """The column that the person named, or the first one with a known name that fits."""
        return (self.named(wanted) + [name for name in self.known(names) if fits(name)] + [None])[0]

    def find_grades(self):
        """The column with the grade, or several that only differ in a number, such as score_1 and score_2."""
        column = self.pick(None, GRADE_NAMES, self.is_grade)
        alike = {}
        for name in self.columns:
            match = re.fullmatch(r"(.*?(?:grade|score|rating|run|round|judge).*?)[\s_\-]*\d+", name, re.I)
            if match and self.is_grade(name):
                alike.setdefault(match[1].lower(), []).append(name)
        several = next((names for names in alike.values() if len(names) > 1), [])
        if not column and not several:
            fail("Could not find the column with the grades. Name it with --grade, or name one column for each "
                 f"criterion with --criteria. The columns are: {', '.join(self.columns)}. If the grades are words, "
                 "give their order, such as --order \"poor,fair,good\".")
        return [column] if column else several

    def is_grade(self, column):
        found = [text for text in self.values(column) if plain(text) not in EMPTY]
        return bool(found) and all(self.grades_in(text) for text in found)

    def grades_in(self, text):
        """The grades in one cell, or nothing if it holds something else. It can be a list, such as [4, 5] or 4; 5."""
        parts = re.findall(r"[^\[\],;|]+", text) if re.search(r"[\[;|]", text) else [text]
        found = [self.grade_from(part.strip(" '\"")) for part in parts if plain(part) not in EMPTY]
        return [] if None in found else found

    def grade_from(self, text):
        """4, 4.5, 80%, 4/5 and 4 out of 5 are grades. So are pass and fail, and words with an order."""
        word = plain(text)
        if self.order:
            return self.order.index(word) + 1 if word in self.order else None
        number = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:%|(?:/|out of)\s*\d+(?:\.\d+)?)?", text)
        return float(number[1]) if number else 0 if word in FAIL else 1 if word in PASS else None

    def collect(self, used):
        """Puts the grades of each answer together."""
        self.judges, people, runs, first, lost, odd = {}, {}, set(), {}, 0, set()
        for row in self.rows:
            key = tuple(row.get(name, "") for name in [self.item] + self.parts)
            who = tuple(row.get(name, "") for name in self.by)
            for column in self.grade_cols:
                text, names = row.get(column, ""), (*who, column if self.criteria else "")
                if not key[0] or plain(text) in EMPTY:
                    lost += 1
                    continue
                found = self.grades_in(text)
                if not found:
                    fail(f"{text!r} in the column {column} is no grade. If the grades are words, give their order from "
                         "the worst to the best, such as --order \"poor,fair,good\".")
                if not self.people and self.args.people in who:
                    people.setdefault(frozenset(names) - {self.args.people}, {}).setdefault(key, []).extend(found)
                    continue
                judge = self.judges.setdefault(names, Judge(re.sub(r"\s+", " ", " / ".join(filter(None, names)))))
                judge.answers.setdefault(key, []).extend(found)
                if self.people:
                    judge.people.setdefault(key, []).extend(self.grades_in(row.get(self.people, "")))
                place = (who, column, key)
                if self.run and (*place, row.get(self.run, "")) in runs:
                    fail(f"{shown(key)} has two grades in {self.run} {row.get(self.run)!r}. Name the column that tells "
                         "them apart, with --by if it holds another judge or criterion, and with --version if it holds "
                         "another version of the answer.")
                runs.add((*place, row.get(self.run, "")))
                if not self.run:        # rows of one answer that differ somewhere else may be different answers
                    before = first.setdefault(place, row)
                    odd.update(name for name in self.columns if row.get(name) != before.get(name) and name not in used
                               and not TALK.search(name) and len(self.values(name)) <= 20)
        for names, judge in self.judges.items():
            for rest, found in people.items():
                if rest <= set(names):
                    judge.people.update(found)
            judge.people = {key: average(judge.people[key]) for key in judge.answers if judge.people.get(key)}
            given = {grade for grades in judge.answers.values() for grade in grades}
            if len(given) > MOST_GRADES:
                fail(f"There are {len(given):,} different grades. It takes at most {MOST_GRADES}, which is 0 to 100 in "
                     "half points. Round them first.")
            other = given - set(self.whole)
            if self.whole and other:
                fail(f"{min(other):g} isn't on the scale from {self.whole[0]} to {self.whole[-1]}. Leave out --scale "
                     "if the judge can give other grades too.")
        if not self.judges:
            fail("There is no grade in the file.")
        texts = {plain(row.get(name, "")) for row in self.rows for name in self.grade_cols}
        if not self.order and texts & (FAIL | PASS):
            self.names = {0: "fail", 1: "pass"}
        if lost:
            self.notes.append(f"{count(lost, 'row')} without a grade {'was' if lost == 1 else 'were'} left out.")
        for name in sorted(odd):
            self.notes.append(f"The rows of one answer differ in the column {code(name)}. If that tells different "
                              "answers apart, name it with `--version`.")


# The calculation

def student(free):
    """How many standard errors hold 95 of 100 cases."""
    z, free = 1.959964, max(3, free)
    return z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2)


def average(numbers):
    return sum(numbers) / len(numbers)


def order_table(cells, size):
    """For each pair of a first and a second grade: how many of the cells lie on the same side in both gradings, minus
    those that change sides."""
    below = [[0.0] * (size + 1) for _ in range(size + 1)]       # the cells under both grades
    for (first, second), weight in cells.items():
        below[first + 1][second + 1] = weight
    for row in range(1, size + 1):
        for column in range(1, size + 1):
            below[row][column] += below[row - 1][column] + below[row][column - 1] - below[row - 1][column - 1]
    last = below[size]
    return [[below[a][b] + (last[size] - below[a + 1][size] - last[b + 1] + below[a + 1][b + 1])
             - (below[a][size] - below[a][b + 1]) - (last[b] - below[a + 1][b]) for b in range(size)]
            for a in range(size)]


class Scale:
    """What the grades of one judge are worth."""

    def __init__(self, judge):
        self.judge, self.keys = judge, list(judge.answers)
        self.levels = sorted({grade for grades in judge.answers.values() for grade in grades})
        place = {grade: number for number, grade in enumerate(self.levels)}
        self.grades = [Counter(place[grade] for grade in grades) for grades in judge.answers.values()]
        self.total, size = len(self.grades), len(self.levels)
        self.shares = [{level: number / sum(grades.values()) for level, number in grades.items()}
                       for grades in self.grades]
        self.share = [sum(share.get(level, 0) for share in self.shares) / self.total for level in range(size)]
        same = sum((share * self.total) ** 2 for share in self.share) - \
            sum(part ** 2 for share in self.shares for part in share.values())
        self.used = min(size, self.total * (self.total - 1) / same) if same > 1e-9 else size
        self.twice = [number for number, grades in enumerate(self.grades) if sum(grades.values()) > 1]
        self.checked = len(self.twice) >= MIN_TWICE
        if self.checked:
            self.again()
        self.asked = len(judge.people) >= MIN_PEOPLE
        self.by_people = self.asked and self.follows_people()
        self.parts = self.cut()
        useful = self.by_people or self.checked and self.same < 1 and self.low > 1.02 and not self.asked
        self.best = self.merge() if useful and len(self.parts) > 2 else {}

    def again(self):
        """Compares two gradings of the same answers, over all pairs of runs."""
        self.pairs, cells = {}, Counter()
        for number in self.twice:
            grades = self.grades[number]
            runs = sum(grades.values())
            self.pairs[number] = {(a, b): grades[a] * (grades[b] - (a == b)) / runs / (runs - 1)
                                  for a in grades for b in grades if grades[a] * (grades[b] - (a == b))}
            cells.update(self.pairs[number])
        size, number = len(self.levels), len(self.twice)
        self.next = {cell: weight / number for cell, weight in cells.items()}
        self.same = sum(weight for (a, b), weight in self.next.items() if a == b)
        table, each = order_table(cells, size), []
        for pairs in self.pairs.values():
            used = sorted({a for a, _ in pairs})
            small = {(used.index(a), used.index(b)): weight for (a, b), weight in pairs.items()}
            own = order_table(small, len(used))
            each.append((sum(weight * table[a][b] for (a, b), weight in pairs.items()) -
                         sum(weight * own[a][b] for (a, b), weight in small.items())) / (number - 1))
        kept = average(each)            # Kendall's tau a between two gradings
        reach = student(number - 1) * 2 * math.sqrt(sum((one - kept) ** 2 for one in each) / (number - 1) / number)
        # A judge with so many grades, all given equally often, who never changes its mind, keeps as much.
        self.hold, self.low, self.high = [1 / (1 - min(max(0, value), 1 - 1 / size))
                                          for value in (kept, kept - reach, kept + reach)]

    def follows_people(self):
        """Whether the grades clearly rise with those from people: a correlation of more than two standard errors."""
        pairs = [(sum(self.levels[level] * part for level, part in share.items()), self.judge.people[key])
                 for key, share in zip(self.keys, self.shares) if key in self.judge.people]
        grade, other = [average(values) for values in zip(*pairs)]
        both = sum((a - grade) * (b - other) for a, b in pairs)
        spreads = sum((a - grade) ** 2 for a, _ in pairs) * sum((b - other) ** 2 for _, b in pairs)
        return both > 0 and both ** 2 * len(pairs) > 4 * spreads

    def cut(self):
        """The grades, or ranges of them if there are many. Each part is a list of places in the scale."""
        if len(self.levels) <= MOST:
            return [[level] for level in range(len(self.levels))]
        parts, full = [[]], 0
        for level, share in enumerate(self.share):
            if parts[-1] and full >= 1 / MOST:
                parts.append([])
                full = 0
            parts[-1].append(level)
            full += share
        return parts

    def merge(self):
        """For each number of grades: the best way to merge the scale into so many, and how many answers they take for
        each one now.

        A difference between two versions shows the better, the closer the grades follow how good the answers are. What
        people say stands for that, or what the judge says the next time. Half the squared correlation means that it
        takes twice as many answers."""
        each = self.sums()
        number, all_sums = len(each), total(each)
        rng, rounds = random.Random(0), max(10, min(100, 1_000_000 // number))
        samples = [total(rng.choices(each, k=number)) for _ in range(rounds)]
        blocks = [each[start::1000] for start in range(min(1000, number))]
        best = {}
        for size, groups in self.groups(all_sums[3:3 + len(self.parts)]).items():
            costs = [cost(all_sums, group, number) for group in groups]
            least = min(costs)
            group = groups[costs.index(least)]
            luck, choice = [], []       # the best of many cuts looks better than it is, and another one could be best
            for some in samples:
                again = [cost(some, one, number) for one in groups]
                place = again.index(min(again))
                luck.append(costs[place] - again[place])
                choice.append((costs[place] - least) ** 2)
            without = [cost([a - b for a, b in zip(all_sums, total(block))], group, number - len(block))
                       for block in blocks]
            apart = [abs(one - average(without)) for one in without]
            # The last part is an allowance for two more answers like the one that counts most.
            reach = student(number - 1) * math.sqrt(sum(one ** 2 for one in apart) * (1 - 1 / len(blocks)) +
                                                    average(choice) + (2 * max(apart)) ** 2)
            value = least + average(luck)
            if value < MOST_COST:
                best[size] = (math.exp(value), math.exp(value - reach), math.exp(value + reach), group)
        return best

    def sums(self):
        """What the correlations need from each answer: its average grade, squared grade and product with the other
        grade, then its share of each part of the scale, and that share times the other grade."""
        part_of, each = {level: number for number, part in enumerate(self.parts) for level in part}, []
        if self.by_people:
            cells = [[(level, share, self.judge.people[key]) for level, share in shares.items()]
                     for key, shares in zip(self.keys, self.shares) if key in self.judge.people]
        else:
            cells = [[(a, weight, self.levels[b]) for (a, b), weight in pairs.items()] for pairs in self.pairs.values()]
        for found in cells:
            whole, weight, other = [0.0] * 3, [0.0] * len(self.parts), [0.0] * len(self.parts)
            for level, share, value in found:
                grade = self.levels[level]
                whole = [old + share * new for old, new in zip(whole, (grade, grade ** 2, grade * value))]
                weight[part_of[level]] += share
                other[part_of[level]] += share * value
            each.append(whole + weight + other)
        return each

    def groups(self, weight):
        """The ways to merge the scale into two to five grades that each go to at least a tenth of the answers. Each
        way is the new grade for every part of the scale."""
        found = {}
        for size in range(2, min(5, len(self.parts) - 1) + 1):
            for cuts in itertools.combinations(range(1, len(self.parts)), size - 1):
                if min(sum(weight[a:b]) for a, b in zip((0, *cuts), (*cuts, None))) >= sum(weight) / 10:
                    found.setdefault(size, []).append([sum(part >= cut for cut in cuts)
                                                       for part in range(len(self.parts))])
        return found


def total(rows):
    return [sum(values) for values in zip(*rows)]


def follows(grade, square, both, other):
    """The squared correlation of a grade with the other one, up to a factor that is the same for every scale."""
    spread, shared = square - grade ** 2, both - grade * other
    return shared ** 2 / spread if spread > 1e-12 and shared > 1e-12 else 0


def cost(sums, group, number):
    """The logarithm of how many answers a merged scale takes for each one now."""
    sums = [value / number for value in sums]
    weight, other = sums[3:3 + len(group)], sums[3 + len(group):]
    whole = follows(*sums[:3], sum(other))
    merged = follows(sum(new * part for new, part in zip(group, weight)),
                     sum(new ** 2 * part for new, part in zip(group, weight)),
                     sum(new * part for new, part in zip(group, other)), sum(other))
    return min(MOST_COST, math.log(whole / merged)) if whole and merged else MOST_COST


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def times(number):
    return {1: "once", 2: "twice"}.get(number, f"{number} times")


def pct(share):
    percent = 100 * share
    return f"{percent:.0f}%" if percent >= 9.95 or percent == 0 else f"{percent:.1f}%"


def listing(words, last="and"):
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def word(number):
    return {2: "two", 3: "three", 4: "four", 5: "five"}[number]


def code(text):
    """A name from the file, safe inside a table."""
    return "`" + re.sub(r"\s+", " ", text).replace("`", "'").replace("|", "/")[:60] + "`"


def shown(key):
    """The name of an answer, without its whole text."""
    return code(" / ".join(part for part in key if part and len(part) <= 40) or key[0])


def table(header, rows):
    return ["| " + " | ".join(row) + " |" for row in [header, ["---"] * len(header)] + rows]


class Report:
    """Says what the numbers of one judge mean."""

    def __init__(self, scale, names=None, whole=()):
        self.scale, self.names, self.whole = scale, names or {}, whole
        self.size = len(whole or scale.levels)
        self.never = [self.called(grade) for grade in whole if grade not in scale.levels and len(whole) <= MOST]
        self.top = scale.share[-1] if not whole or whole[-1] == scale.levels[-1] else 0
        self.near = next((size for size, found in sorted(scale.best.items()) if found[0] <= NEARLY), None)

    def called(self, grade):
        return self.names.get(grade, f"{grade:g}")

    def name(self, level):
        return self.called(self.scale.levels[level])

    def span(self, grades):
        first, last = self.called(grades[0]), self.called(grades[-1])
        return first if first == last else f"{first} to {last}"

    def merged(self, size):
        """A merged scale in words, such as 1 to 2, 3, 4 to 5. Grades that never came up go with the next lower one."""
        levels, group = self.scale.levels, self.scale.best[size][3]
        starts = [levels[next(part for part, number in zip(self.scale.parts, group) if number == wanted)[0]]
                  for wanted in range(size)]
        grades = self.whole or levels
        starts[0] = grades[0]
        return [self.span([grade for grade in grades if first <= grade < after])
                for first, after in zip(starts, starts[1:] + [math.inf])]

    def verdict(self):
        scale, size = self.scale, self.size
        if len(scale.levels) == 1:
            return "**Every answer got the same grade.** So these grades can't show which answer is better."
        grades = f"its {size} grades"
        uses = f"uses all {size} grades about equally often" if scale.used > 0.95 * size else \
            f"really uses about {scale.used:.1f} of {grades}, because " + (
                f"{pct(max(scale.share))} of the answers get the same one" if max(scale.share) >= 0.7 else
                "some come up far more often than others")
        if not scale.checked:
            number = len(scale.twice)
            text = "**Nobody can say yet whether these grades hold up.** " + (
                f"Only {count(number, 'answer')} {'was' if number == 1 else 'were'} graded twice. It takes at least "
                f"{MIN_TWICE}." if number else "No answer was graded twice.") + f" The judge {uses}."
        elif scale.same == 1:
            text = "**The second grading shows nothing.** Every answer got the same grade again, so the judge runs " \
                   f"at temperature 0 or the grades came from a cache. It {uses}."
        elif scale.hold - 1 > 0.8 * (scale.used - 1):
            text = f"**Nearly everything that this judge tells apart holds up.** It {uses}. When it grades the same " \
                   f"answers again, they are still worth about {scale.hold:.1f}."
        elif scale.hold < 1.25:
            text = f"**This judge can hardly tell these answers apart.** It {uses}. And when it grades the same " \
                   f"answers again, they are worth only about {scale.hold:.1f}."
        else:
            text = f"**Of {grades}, about {scale.hold:.1f} hold up.** The judge {uses.replace(grades, 'them')}. And " \
                   f"when it grades the same answers again, {pct(1 - scale.same)} of them get another grade."
        return text + self.fewer()

    def fewer(self):
        """Whether fewer grades would do."""
        if self.scale.asked and not self.scale.by_people:
            return " But its grades don't clearly follow those from people. Look into that first."
        if 2 not in self.scale.best:
            return ""
        need, low, high = [100 * number for number in self.scale.best[2][:3]]
        takes = f"takes about {need:.0f} answers ({low:.0f} to {high:.0f}) to see a difference between two versions " \
                "that 100 show now."
        if self.near == 2:
            bad, good = self.merged(2)
            text = f"pass or fail would do nearly as well, with {bad} on one side and {good} on the other. It {takes}"
        elif self.near:
            text = f"{word(self.near)} grades would do nearly as well: {', '.join(self.merged(self.near))}. Pass or " \
                   f"fail would cost more. It {takes}"
        else:
            text = f"fewer grades would lose something. Pass or fail {takes}"
        return f" Going by the grades from people, {text}" if self.scale.by_people else \
            f" {text[0].upper()}{text[1:]}"

    def facts(self):
        scale = self.scale
        sizes = Counter(sum(grades.values()) for grades in scale.grades)
        runs = sorted(sizes)
        lines = [f"{count(scale.total, 'answer')}, graded " + (
            times(runs[0]) if len(runs) == 1 else "once or twice" if runs == [1, 2] else
            f"{runs[0]} to {runs[-1]} times") + " each." + (
                f" The grades go from {self.name(0)} to {self.name(-1)}" if len(scale.levels) > 1 else
                f" Every grade is {self.name(0)}") + (
                f", and it never gave a {listing(self.never, 'or')}." if self.never else ".")]
        if scale.checked and len(scale.levels) > 1:
            far = sum(share for (a, b), share in scale.next.items() if abs(scale.levels[a] - scale.levels[b]) >= 2)
            lines.append(f"{pct(1 - scale.same)} of the answers get another grade the next time" + (
                f", and {pct(far)} get one that is 2 or more away." if 0 < far < 0.99 * (1 - scale.same) else "."))
            if scale.same < 1:
                lines.append(f"{scale.hold:.1f} grades hold up ({scale.low:.1f} to {scale.high:.1f}). That means they "
                             "are worth as much as those of a judge who has so many, gives each equally often and "
                             "never changes its mind.")
        if self.top >= 0.25 and self.size > 2:
            lines.append(f"{pct(self.top)} have the top grade already, so an improvement on them can't show.")
        people = count(len(scale.judge.people), "answer")
        if scale.asked:
            lines.append(f"{people} also have a grade from people" + (
                "." if scale.by_people else ", and the judge's grades don't clearly follow them."))
        elif scale.judge.people:
            lines.append(f"Only {people} {'has' if people[:2] == '1 ' else 'have'} a grade from people. It takes at "
                         f"least {MIN_PEOPLE} to use them.")
        return [f"- {line}" for line in lines]

    def meaning(self):
        """What each grade means the next time, and for people."""
        scale, rows = self.scale, []
        header = ["Grade", "Answers"] + (["Same again", "Next time on average"] if scale.checked else []) + \
            (["People on average"] if scale.asked else [])
        for part in scale.parts:
            share = sum(scale.share[level] for level in part)
            row = [self.span([scale.levels[level] for level in part]), pct(share)]
            if scale.checked:
                after = {b: 0.0 for _, b in scale.next}
                for (a, b), weight in scale.next.items():
                    after[b] += weight * (a in part)
                total = sum(after.values())
                row += [pct(sum(after.get(level, 0) for level in part) / total),
                        f"{sum(scale.levels[b] * weight for b, weight in after.items()) / total:.1f}"] if total else \
                    ["", ""]
            if scale.asked:
                found = [(sum(shares.get(level, 0) for level in part), scale.judge.people[key])
                         for key, shares in zip(scale.keys, scale.shares) if key in scale.judge.people]
                total = sum(weight for weight, _ in found)
                row.append(f"{sum(weight * value for weight, value in found) / total:.1f}" if total else "")
            rows.append(row)
        return table(header, rows)

    def costs(self):
        rows = [[f"{self.size}", "as it is", "100"]]
        for size in sorted(self.scale.best, reverse=True):
            need, low, high, _ = self.scale.best[size]
            rows.append([f"{size}", ", ".join(self.merged(size)),
                         f"{100 * need:.0f} ({100 * low:.0f} to {100 * high:.0f})"])
        return table(["Grades", "Merged like this", "Answers it takes"], rows) + [
            "", "That's how many answers show the same difference between two versions, by their average grade. The "
            "range in brackets holds the real number in about 95 of 100 cases. Each merged grade goes to at least a "
            "tenth of the answers." + (
                " It goes by how well the grades follow those from people." if self.scale.by_people else "")]

    def advice(self):
        scale, lines, several = self.scale, [], len(self.scale.levels) > 1
        if several and not scale.checked:
            lines.append("Let the judge grade about 100 of the answers again, picked at random, with the same prompt "
                         "and without a cache.")
        elif several and scale.same == 1:
            lines.append("Let the judge grade them again at a temperature above 0 and without a cache. If that can't "
                         "be changed, compare it with a second judge or with people.")
        if scale.checked and scale.hold < 1.25 or max(scale.share) >= 0.7:
            lines.append("Give it ten answers that you know are bad. If they get the same grades as the others, the "
                         "judge is the problem and not the answers.")
        if scale.asked and not scale.by_people:
            lines.append("Read some answers that the judge and people see very differently. Change what the prompt "
                         "asks for before you change the scale.")
        if self.near:
            lines.append(f"Try a prompt with {'pass or fail' if self.near == 2 else word(self.near) + ' grades'}. In "
                         f"the old scale that's {', '.join(self.merged(self.near))}. Say in one sentence what each of "
                         "them means, grade the same answers twice with it, and run this script on the result.")
        if self.never:
            lines.append("Show the judge an example of each grade that it never gave, or take those out of the scale.")
        apart = []
        for number in scale.twice if scale.checked else []:
            found = sorted(scale.grades[number])
            if found[-1] - found[0] >= max(2, (len(scale.levels) - 1) / 4):
                apart.append((found[0] - found[-1], number, found))
        if apart:
            lines.append("Read the answers whose grades are furthest apart. They show what the rubric leaves open: " +
                         listing([f"{shown(scale.keys[number])} ({self.name(found[0])} and {self.name(found[-1])})"
                                  for _, number, found in sorted(apart)[:LISTED]]) + ".")
        return [f"- {line}" for line in lines]

    def details(self, mark):
        lines = [self.verdict(), "", *self.facts(), "", f"{mark} What each grade means", "", *self.meaning()]
        if self.scale.best:
            lines += ["", f"{mark} Would fewer grades do?", "", *self.costs()]
        advice = self.advice()
        return lines + (["", f"{mark} What to do next", "", *advice] if advice else [])


def overview(reports):
    """One line for each judge and criterion."""
    rows = []
    for report in reports:
        scale = report.scale
        rows.append([code(scale.judge.name), f"{scale.total:,}", f"{scale.used:.1f} of {report.size}",
                     f"{scale.hold:.1f} ({scale.low:.1f} to {scale.high:.1f})" if scale.checked and scale.same < 1 else
                     "not known",
                     f"{report.near or report.size}" if scale.best else "",
                     f"{100 * scale.best[2][0]:.0f}" if 2 in scale.best else ""])
    return table(["Judge or criterion", "Answers", "Grades it uses", "Grades that hold up", "So many would do",
                  "Pass or fail takes"], rows) + [
        "", "Grades it uses: fewer than the scale has if some come up far more often than others. Grades that hold "
        "up: they are worth as much as those of a judge who has so many, gives each equally often and never changes "
        "its mind. Pass or fail takes: the answers it takes to see a difference between two versions that 100 show "
        "now."]


def report(grades):
    reports = [Report(Scale(judge), grades.names, grades.whole) for judge in grades.judges.values()]
    lines = ["# What the judge's scale is worth", ""]
    if len(reports) == 1:
        lines += reports[0].details("##")
    else:
        lines += overview(reports)
        wanted = [one for one in reports if not grades.args.only or one.scale.judge.name == grades.args.only]
        if not wanted:
            fail(f"No judge or criterion is called {grades.args.only!r}. There are "
                 f"{listing([one.scale.judge.name for one in reports])}.")
        if len(wanted) <= DETAILS:
            for one in wanted:
                lines += ["", f"## {one.scale.judge.name}", "", *one.details("###")]
        else:
            lines += ["", "To see what each grade means for one of them, add its name with `--only`."]
    lines += ["", "## What this can't tell", ""]
    if not any(one.scale.asked for one in reports):
        lines.append("- Whether the grades are right. A judge can make the same mistake twice. Grades from people on "
                     "50 to 100 of these answers would show it.")
    lines += ["- Whether it's the judge or the answers. If all answers are about equally good, no judge can tell them "
              "apart.",
              "- How the judge would grade with a shorter scale. Merging the grades that it gave isn't the same as "
              "asking it for pass or fail."]
    print("\n".join(lines + [f"- {note}" for note in grades.notes]))


def main():
    parser = argparse.ArgumentParser(description="How many of an LLM judge's grades mean something, and would fewer "
                                                 "do?")
    parser.add_argument("file", help="the grades, as CSV or JSON, one row for each grade")
    parser.add_argument("--grade", help="the column with the grade, or several if each holds another run")
    parser.add_argument("--criteria", help="the columns with the grades, if each holds another criterion")
    parser.add_argument("--item", help="the column with the answer, or with its question")
    parser.add_argument("--version", help="the column with the version or model that gave the answer")
    parser.add_argument("--by", help="the columns with the judge and the criterion")
    parser.add_argument("--run", help="the column with the number of the run")
    parser.add_argument("--people", help="the column with grades from people, or their name in the column of judges")
    parser.add_argument("--scale", help="the lowest and the highest grade that the judge could give, such as 1-5")
    parser.add_argument("--order", help="the grades if they are words, from the worst to the best")
    parser.add_argument("--only", metavar="NAME", help="the judge or criterion to show in detail")
    report(Grades(parser.parse_args()))


if __name__ == "__main__":
    main()
