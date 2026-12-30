"""Works out what an eval score would be on the real mix of requests.

Usage:
    python traffic_fit.py results.csv traffic.csv --weights weights.csv > report.md

results.csv holds one row per question and model (and per run), with the question's id, its kind and the result.
traffic.csv says how often people ask for each kind: one row per kind with a count or a share, or one row per request.
The script counts every kind as often as people ask for it, gives each score a range, and says whether the same model
still wins, which requests no question covers, and which questions to add first.
Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import difflib
import io
import json
import math
import re
import sys
from collections import Counter

ID_NAMES = ["question_id", "qid", "task_id", "case_id", "item_id", "test_id", "example_id", "sample_id", "id",
            "question", "task", "case", "item", "test", "task_name", "case_name", "prompt", "input"]
MODEL_NAMES = ["model", "model_name", "agent", "system", "setup", "config", "setting", "variant", "arm", "version",
               "submission"]
RESULT_NAMES = ["result", "correct", "is_correct", "passed", "pass", "success", "resolved", "solved", "score",
                "reward", "grade", "mark", "verdict", "outcome", "status"]
KIND_NAMES = ["kind", "category", "topic", "intent", "type", "question_type", "task_type", "request_type", "class",
              "label", "group", "segment", "domain", "subject", "area", "tag", "cluster"]
COUNT_NAMES = ["requests", "request_count", "num_requests", "n_requests", "total_requests", "count", "counts",
               "volume", "frequency", "freq", "n"]
SHARE_NAMES = ["share", "percent", "percentage", "pct", "%", "proportion", "fraction", "traffic", "traffic_share",
               "share_of_traffic", "weight"]
YES = {"1", "1.0", "true", "yes", "y", "pass", "passed", "correct", "c", "right", "success", "succeeded", "resolved",
       "solved"}
NO = {"0", "0.0", "false", "no", "n", "fail", "failed", "incorrect", "i", "wrong", "failure", "unresolved",
      "unsolved"}
MIN_QUESTIONS = 10
FEW = 5                   # with fewer questions a kind's own score says little
FEW_REQUESTS = 200
UNKNOWN = 0.25            # the spread of a kind without questions. This is the largest there is
MOST = 1000
SHOWN = 15


def fail(message):
    print(f"traffic_fit: {message}", file=sys.stderr)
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


def columns_of(rows):
    return list(dict.fromkeys(name for row in rows for name in row))


def find_columns(columns, names):
    """The columns that have one of the known names, the best known name first."""
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return [lower[name] for name in names if name in lower]


def named_column(columns, wanted, path):
    if wanted not in columns:
        fail(f"No column named {wanted!r} in {path}. The columns are: {', '.join(columns)}.")
    return wanted


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def plain(text):
    """E-books, e_books and EBooks all become "ebooks"."""
    return re.sub(r"[\s_\-/]+", "", text).lower()


# Names under which requests end up that nobody has sorted
MIXED = {plain(name) for name in ("", "(not in the table)", "other", "others", "unknown", "misc", "miscellaneous",
                                  "none", "unclear", "unsorted", "no kind", "n/a", "nan", "null", "uncategorized",
                                  "unclassified", "something else", "rest", "everything else")}


def number_from(text):
    """A count or a share as a number, or None."""
    try:
        number = float(re.sub(r"[\s,](?=\d{3}\b)", "", text.strip().rstrip("%")))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


class Traffic:
    """How often people ask for each kind."""

    def __init__(self, args):
        self.rows, self.path = read_rows(args.traffic), args.traffic
        self.columns = columns_of(self.rows)
        self.column = named_column(self.columns, args.count, self.path) if args.count else next(
            (name for name in find_columns(self.columns, COUNT_NAMES + SHARE_NAMES)
             if all(number_from(row.get(name, "")) is not None for row in self.rows)), None)
        self.amounts, self.shares, self.rest = [1.0] * len(self.rows), False, 0
        if self.column:
            self.read_amounts([row.get(self.column, "") for row in self.rows])
        self.requests = None if self.shares else sum(self.amounts)     # shares don't say how many requests they are of

    def read_amounts(self, texts):
        self.amounts = [number_from(text) for text in texts]
        for text, amount in zip(texts, self.amounts):
            if amount is None or amount < 0:
                fail(f"{text!r} in the column {self.column} of {self.path} isn't a count or a share.")
        total, signs = sum(self.amounts), any("%" in text for text in texts)
        if not total:
            fail(f"The numbers in the column {self.column} of {self.path} add up to 0.")
        whole = 100 if signs or total > 1.01 else 1
        named = self.column.lower().replace(" ", "_") in SHARE_NAMES
        self.shares = signs or whole == 1 or named and total <= 101
        if self.shares and total > 1.01 * whole:
            fail(f"The shares in {self.path} add up to {total:.0f}%.")
        if self.shares and total < 0.99 * whole:
            self.rest = whole - total           # the kinds that somebody left out of the table

    def by_kind(self, columns):
        found = Counter()
        for row, amount in zip(self.rows, self.amounts):
            found[label(row, columns)] += amount
        if self.rest:
            found["(not in the table)"] += self.rest
        return found


def label(row, columns):
    """The kind that a row belongs to. With several columns it is what they say together."""
    return ", ".join(row.get(name, "") for name in columns).strip(", ")


class Results:
    """The questions with their kind, and the average result of every model on each."""

    def __init__(self, args):
        self.args, self.notes = args, []
        self.rows, self.path = read_rows(args.file), args.file
        self.columns = columns_of(self.rows)
        self.traffic = Traffic(args)
        self.choose_columns()
        self.same = self.renamed(args.same)
        self.choose_kind()
        self.collect()

    def column(self, wanted, names, what, option):
        if wanted:
            return named_column(self.columns, wanted, self.path)
        found = find_columns(self.columns, names)
        if not found:
            fail(f"Could not find {what} in {self.path}. Name its column with {option}. The columns are: "
                 f"{', '.join(self.columns)}.")
        return found[0]

    def choose_columns(self):
        args = self.args
        self.result_col = self.column(args.result, RESULT_NAMES, "the result of each question", "--result")
        values = {name: len({row.get(name, "") for row in self.rows}) for name in self.columns}
        named = [named_column(self.columns, name, self.path) for name in split_names(args.model)]
        known = [name for name in find_columns(self.columns, MODEL_NAMES) if name != self.result_col]
        self.model_cols = named or [name for name in known if values[name] > 1][:1] or known[:1]
        first = self.column(args.id, ID_NAMES, "the question's id", "--id")
        ids = [] if args.id else find_columns(self.columns, ID_NAMES)
        self.id_col = next((name for name in ids if values[name] < len(self.rows)), first)      # not the run's own id

    @staticmethod
    def renamed(text):
        """--same "refund=refunds" makes one kind of the two."""
        pairs = {}
        for pair in split_names(text):
            old, sign, new = pair.partition("=")
            if not sign or not old.strip() or not new.strip():
                fail(f"--same takes pairs such as \"refund=refunds\", not {pair!r}.")
            pairs[plain(old)] = plain(new)
        return pairs

    def key(self, text):
        name = plain(text)
        return self.same.get(name, name)

    def choose_kind(self):
        """The columns with the kinds. Without a known name, it is the two columns that have the most in common."""
        args, traffic = self.args, self.traffic
        both = args.kind if all(name in traffic.columns for name in split_names(args.kind)) else None
        used = {self.result_col, self.id_col, *self.model_cols}
        ours = self.candidates(self.columns, args.kind, used, self.path)
        theirs = self.candidates(traffic.columns, args.traffic_kind or both, {traffic.column}, traffic.path)
        mine = [(columns, Counter(self.key(label(row, columns)) for row in self.rows)) for columns in ours]
        asked = [(columns, self.keyed(traffic.by_kind(columns))) for columns in theirs]
        found = []
        for one, names in mine:
            for two, amounts in asked:
                common = [name for name in amounts if name and name in names]
                found.append(((min(2, len(common)), sum(amounts[name] for name in common) / sum(amounts.values())),
                              one, two))
        good = [pair for pair in found if pair[0] >= (2, 0.5)]
        known = [pair for pair in good if find_columns(pair[1], KIND_NAMES) and find_columns(pair[2], KIND_NAMES)]
        best = known[0] if known else max(found, key=lambda pair: pair[0], default=((0, 0), None, None))
        self.kind_cols, self.traffic_cols = best[1:]
        self.also = [one[0] for _, one, two in good if one == two and one[0] not in self.kind_cols]
        if not best[0][0]:
            here, there = (some([name or "an empty name" for name, _ in names[0][1].most_common()]) if names else
                           "no column for them" for names in (mine, asked))
            fail(f"No kind of question is in both files. {self.path} has {here}, and {traffic.path} has {there}. Name "
                 "the columns with --kind and --traffic-kind, or say which kinds are the same with "
                 "--same \"refund=refunds\".")
        if not traffic.column and len(traffic.by_kind(self.traffic_cols)) == len(traffic.rows):
            fail(f"Every kind has one row in {traffic.path}, and no column was found that says how often it is asked "
                 f"for. Name it with --count. The columns are: {', '.join(traffic.columns)}.")

    @staticmethod
    def candidates(columns, wanted, used, path):
        """The columns that could hold the kinds, the ones with a known name first."""
        if wanted:
            return [[named_column(columns, name, path) for name in split_names(wanted)]]
        known = find_columns(columns, KIND_NAMES)
        rest = [name for name in columns if name not in known + find_columns(columns, ID_NAMES)]
        return [[name] for name in known + rest if name not in used]

    def keyed(self, amounts):
        found = Counter()
        for name, amount in amounts.items():
            found[self.key(name)] += amount
        return found

    def value(self, text):
        """The result as a number from 0 to 1, or None when there is none."""
        word = text.lower()
        if word in YES or word in NO:
            return float(word in YES)
        number = number_from(text)
        if number is None:
            return None
        number /= 100 if text.endswith("%") else 1
        if not 0 <= number <= 1:
            fail(f"{text!r} isn't a result from 0 to 1. Divide the scores by the highest possible one first.")
        return number

    def collect(self):
        """Sorts the results by model and question, and keeps the questions that every model has a result for."""
        runs, self.kind, self.names, skipped = {}, {}, {}, Counter()
        for row in self.rows:
            question, name = row.get(self.id_col, ""), label(row, self.kind_cols)
            model = ", ".join(row.get(column, "") for column in self.model_cols) if self.model_cols else "the model"
            value = self.value(row.get(self.result_col, ""))
            if not question or not model.strip(", ") or value is None or not name:
                skipped["no kind" if question and value is not None and not name else "no result"] += 1
                continue
            kind = self.key(name)
            if self.kind.setdefault(question, kind) != kind:
                fail(f"Question {question!r} has two kinds, {self.names[self.kind[question]]!r} and {name!r}. Give "
                     "every question one kind and one id.")
            self.names.setdefault(kind, name)
            runs.setdefault(model, {}).setdefault(question, []).append(value)
        if not runs:
            fail(f"No row of {self.path} has a question, a kind and a result.")
        for reason, number in skipped.items():
            self.notes.append(f"{count(number, 'row')} with {reason} {'was' if number == 1 else 'were'} left out.")
        self.models = self.choose_models(runs)
        asked = [question for question in self.kind if any(question in runs[model] for model in self.models)]
        self.questions = [question for question in asked if all(question in runs[model] for model in self.models)]
        gone = len(asked) - len(self.questions)
        if gone:
            self.notes.append(f"{count(gone, 'question')} that not every model has a result for "
                              f"{'was' if gone == 1 else 'were'} left out.")
        if len(self.questions) < MIN_QUESTIONS:
            fail(f"{count(len(self.questions), 'question')} {'is' if len(self.questions) == 1 else 'are'} too few. "
                 f"Use at least {MIN_QUESTIONS}.")
        self.values = {model: [average(runs[model][question]) for question in self.questions] for model in self.models}
        self.members = {}
        for number, question in enumerate(self.questions):
            self.members.setdefault(self.kind[question], []).append(number)

    def choose_models(self, runs):
        """The models that answered most of the questions. One that was asked for by name has to be among them."""
        named = split_names(self.args.models)
        for name in named + split_names(self.args.base):
            if name not in runs:
                fail(f"No results of {name!r}. The models are: {', '.join(runs)}.")
        if self.args.base and named and self.args.base not in named:
            named.append(self.args.base)
        total = len(set().union(*(runs[name] for name in named or runs)))
        chosen = []
        for name in named or runs:
            if len(runs[name]) >= total / 2:
                chosen.append(name)
            elif named or name == self.args.base:
                fail(f"{name} has results for only {len(runs[name]):,} of the {total:,} questions, and all models "
                     "need the same ones.")
            else:
                self.notes.append(f"{code(name)} was left out, because it has results for only {len(runs[name]):,} of "
                                  f"the {total:,} questions.")
        if not chosen:
            fail(f"No model has results for half of the questions in {self.path}. Does each question have the same id "
                 "for all models?")
        return chosen


# The calculation

def average(numbers):
    return sum(numbers) / len(numbers)


def student(free):
    """How many standard errors hold 95 of 100 cases."""
    z, free = 1.959964, max(3, free)
    return z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2) + \
        (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * free ** 3)


class Mix:
    """The kinds with their share of the eval and of the traffic, and the scores that follow from them."""

    def __init__(self, results):
        self.results, self.members, traffic = results, results.members, results.traffic
        amounts, self.names = traffic.by_kind(results.traffic_cols), dict(results.names)
        asked, total = results.keyed(amounts), sum(amounts.values())
        for name in amounts:
            self.names.setdefault(results.key(name), name or "(no kind)")
        self.share = {kind: asked[kind] / total for kind in sorted(asked, key=lambda kind: -asked[kind])
                      if asked[kind]}
        self.covered = sum(share for kind, share in self.share.items() if kind in self.members)
        if not self.covered:
            fail("None of the questions that are left is of a kind that people ask for.")
        self.missing = {kind: share for kind, share in self.share.items() if kind not in self.members}
        self.unasked = [kind for kind in self.members if kind not in self.share]
        self.requests = traffic.requests and traffic.requests * self.covered
        size = len(results.questions)
        self.eval = {kind: len(numbers) / size for kind, numbers in self.members.items()}
        self.real = {kind: self.share.get(kind, 0) / self.covered for kind in self.members}
        self.values, self.models = results.values, results.models
        self.plain = {model: average(self.values[model]) for model in self.models}
        self.scores = {model: self.combine(self.values[model], self.real)[0] for model in self.models}
        self.order = sorted(self.models, key=lambda model: -self.scores[model])

    def by_kind(self, values):
        return {kind: average([values[number] for number in numbers]) for kind, numbers in self.members.items()}

    def spreads(self, values, weights):
        """How much the results inside each kind differ.

        Three questions that all went well look more certain than they are. So every kind also gets one question's
        worth of the usual spread: the average over all questions, or over the kinds as they count here, whichever is
        larger. One question that goes the other way is part of that average, so it is never zero."""
        means, sizes = self.by_kind(values), {kind: len(numbers) for kind, numbers in self.members.items()}
        inside = {kind: sum((values[number] - means[kind]) ** 2 for number in numbers)
                  for kind, numbers in self.members.items()}
        usual = 0
        for counts in ({kind: 1 for kind in sizes}, {kind: abs(weights[kind]) / sizes[kind] for kind in sizes}):
            one = sum(counts[kind] * sizes[kind] for kind in sizes) / len(values)
            if one:
                usual = max(usual, (sum(counts[kind] * inside[kind] for kind in sizes) + one) /
                            (sum(counts[kind] * (sizes[kind] - 1) for kind in sizes) + one))
        return {kind: (inside[kind] + usual) / sizes[kind] for kind in sizes}

    def combine(self, values, weights, real=True):
        """The average of the kinds with these weights, its standard error, and what that error rests on."""
        means, spreads = self.by_kind(values), self.spreads(values, weights)
        middle = sum(weights[kind] * means[kind] for kind in weights)
        error = loose = 0
        for kind, weight in weights.items():
            size = len(self.members[kind])
            part = weight ** 2 * spreads[kind] / size
            error += part
            loose += part ** 2 * ((size - 1) / size ** 2 if size > 1 else 1 / max(1, len(values) - len(self.members)))
        if real and self.requests:          # the requests are a sample too
            center = sum(share * means[kind] for kind, share in self.real.items())
            error += sum(share * (means[kind] - center) ** 2 for kind, share in self.real.items()) / self.requests
        return middle, math.sqrt(error), error ** 2 / loose if loose else 1e9

    def alone(self, model, weights, real=True):
        """A score with its range. It is Wilson's, which also works close to 0% and 100%."""
        score, error, free = self.combine(self.values[model], weights, real)
        t = student(free)
        if score * (1 - score) > 1e-9:
            size = score * (1 - score) / error ** 2
        else:
            size = 1 / sum(weight ** 2 / len(self.members[kind]) for kind, weight in weights.items() if weight)
        middle = (score + t * t / size / 2) / (1 + t * t / size)
        reach = t * math.sqrt(max(0, score * (1 - score)) / size + t * t / size ** 2 / 4) / (1 + t * t / size)
        return score, max(0, middle - reach), min(1, middle + reach)

    def against(self, one, two, weights, real=True):
        """A difference with its range."""
        gap, error, free = self.combine([a - b for a, b in zip(self.values[one], self.values[two])], weights, real)
        reach = student(free) * error
        return gap, gap - reach, gap + reach

    def moved(self, model):
        """How far the real mix moves the score, with its range."""
        weights = {kind: self.real[kind] - self.eval[kind] for kind in self.members}
        gap, error, free = self.combine(self.values[model], weights)
        reach = student(free) * error
        return gap, gap - reach, gap + reach

    def turning(self, one, two):
        """The kind that would undo the lead of `one` with the least more traffic, and the share it would need."""
        gaps = self.by_kind([a - b for a, b in zip(self.values[one], self.values[two])])
        lead = sum(self.real[kind] * gap for kind, gap in gaps.items())
        found = []
        for kind, gap in gaps.items():
            if gap < 0 and self.real[kind]:
                more = lead / (lead - gap) * (1 - self.real[kind])
                found.append((more, kind, (self.real[kind] + more) * self.covered))
        return min(found)[1:] if found and lead > 0 else None

    def plan(self, model, extra):
        """Spreads new questions so that the range shrinks most: many for a kind that is asked for often, has mixed
        results and few questions so far."""
        spreads = self.spreads(self.values[model], self.real)
        want = {kind: share * math.sqrt(spreads.get(kind, UNKNOWN)) for kind, share in self.share.items()
                if kind in self.members or kind not in MIXED}
        have = {kind: len(self.members.get(kind, ())) for kind in want}
        low, high = 0, (sum(have.values()) + extra) / min(want.values())
        for _ in range(200):
            level = (low + high) / 2
            if sum(max(0, level * want[kind] - have[kind]) for kind in want) > extra:
                high = level
            else:
                low = level
        exact = {kind: max(0, low * want[kind] - have[kind]) for kind in want}
        new = {kind: int(number) for kind, number in exact.items()}
        for kind in sorted(want, key=lambda kind: new[kind] - exact[kind])[:extra - sum(new.values())]:
            new[kind] += 1
        return {kind: number for kind, number in new.items() if number}

    def shrunk(self, model, new):
        """How wide the range would be with these new questions, as a part of what it is now."""
        spreads = self.spreads(self.values[model], self.real)
        noise = 0
        if self.requests:
            means = self.by_kind(self.values[model])
            noise = sum(share * (means[kind] - self.scores[model]) ** 2 for kind, share in self.real.items()) \
                / self.requests * self.covered ** 2
        now, later = (noise + sum(share ** 2 * spreads.get(kind, UNKNOWN) / (len(self.members.get(kind, ())) + extra)
                                  for kind, share in self.share.items()
                                  for extra in [more.get(kind, 0)] if kind in self.members or extra)
                      for more in ({}, new))
        return math.sqrt(later / now)

    def widths(self, model, new):
        """How wide the range for all requests is now, and how wide it would be with these new questions."""
        _, low, high = self.alone(model, self.real)
        rest = sum(share for kind, share in self.missing.items() if kind not in new)
        now = self.covered * (high - low)
        return now + 1 - self.covered, now * self.shrunk(model, new) + rest

    def enough(self, one, two):
        """About how many new questions it takes to be sure of a lead, if it stays as it is."""
        gap, low, _ = self.against(one, two, self.real)
        return next((extra for extra in range(10, MOST + 1, 10)
                     if (gap - low) * self.shrunk(one, self.plan(one, extra)) < abs(gap)), None)


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def some(names, most=6):
    """The first few names of a long list."""
    return listing(names if len(names) <= most + 1 else names[:most] + [f"{len(names) - most:,} more"])


def tenths(gap, sign=""):
    """A difference in points with one decimal."""
    text = f"{100 * gap:{sign}.1f}"
    return "0.0" if float(text) == 0 else text


def points(gap):
    return f"{tenths(gap)} point{'' if tenths(gap) == '1.0' else 's'}"


def change(gap, low, high):
    """A difference with its range, as in +2.1 (0.9 to 3.3)."""
    return f"{tenths(gap, '+')} ({tenths(low)} to {tenths(high)})"


def code(name):
    """A name inside a sentence."""
    return "`" + name.replace("`", "'") + "`"


def table(heads, rows):
    for cells in [heads, ["---"] * len(heads)] + rows:
        print("| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |")
    print()


def report(results, args):
    mix = Mix(results)
    print("# The score on the real mix\n")
    if len(mix.models) == 1:
        print(one_verdict(mix, mix.models[0]) + "\n")
    else:
        print(pair_verdict(mix, *chosen_pair(mix, args.base)) + "\n")
    print("".join(f"- {note}\n" for note in find_notes(mix)))
    print_scores(mix)
    if len(mix.models) > 1:
        print_pairs(mix, args.base or mix.order[0])
    print_kinds(mix)
    print_plan(mix, args)
    print_limits(mix)
    if args.weights:
        write_weights(mix, args.weights)


def chosen_pair(mix, base):
    """The comparison to talk about first. Without a base it is the winner on the real mix against the eval's."""
    others = [model for model in mix.order if model != base]
    if base:
        return others[0], base
    first = max(mix.models, key=mix.plain.get)
    return (mix.order[0], first) if mix.plain[first] > mix.plain[mix.order[0]] else (others[0], others[1])


def pair_verdict(mix, one, two):
    gap, low, high = mix.against(one, two, mix.real)
    if gap < 0:
        one, two, gap, low, high = two, one, -gap, -high, -low
    reach = f"The real difference is very likely between {tenths(low)} and {points(high)}"
    if tenths(gap) == "0.0":
        return f"**On the real mix {code(one)} and {code(two)} are level.** {reach}."
    before = float(tenths(mix.plain[one] - mix.plain[two]))
    if float(tenths(low)) <= 0:
        start = f"The lead that {code(two)} has in the eval doesn't hold on the real mix.** There {code(one)}" \
            if before < 0 else f"On the real mix it isn't clear that {code(one)} is better than {code(two)}.** It"
        return f"**{start} is ahead by {points(gap)}. {reach}, so there is no winner yet."
    too = " too" if before > 0 else ""
    text = f"**On the real mix {code(one)} is better than {code(two)}{too}, by {points(gap)}.** "
    text += f"The eval has {code(two)} ahead by {-before:.1f}. " if before < 0 else \
        f"The eval has it ahead by {before:.1f}. " if before else "The eval has the two level. "
    text += f"{reach}, so that is a clear lead."
    if 1 - mix.covered > gap * mix.covered:
        text += f" But the {pct(1 - mix.covered)} of the requests that no question covers could still undo it."
    turn = mix.turning(one, two)
    if turn and turn[1] < 1:
        text += f" Going by these scores, it would be gone if {code(mix.names[turn[0]])} made up {pct(turn[1], 0)} " \
                f"of the requests instead of {pct(mix.share[turn[0]], 0)}."
    return text


def one_verdict(mix, model):
    score, low, high = mix.alone(model, mix.real)
    gap, least, most = mix.moved(model)
    if abs(gap) < 0.01:
        start = f"The mix makes little difference. The score is {pct(score)} on the real mix and " \
                f"{pct(mix.plain[model])} in the eval."
    else:
        start = f"On the real mix the score is {pct(score)}, not {pct(mix.plain[model])}."
    text = f"On more questions and requests like these it would very likely be between {pct(low)} and {pct(high)}."
    if abs(gap) >= 0.01:
        near, far = sorted((abs(least), abs(most)))
        text += f" The mix of the eval puts it {points(abs(gap))} too {'high' if gap < 0 else 'low'}"
        text += f" ({tenths(near)} to {tenths(far)})." if least * most > 0 else ", but that could be luck."
    return f"**{start}** {text}"


def find_notes(mix):
    """What the person should check before using the numbers."""
    results, traffic, notes = mix.results, mix.results.traffic, []
    one, two = (listing([code(name) for name in names]) for names in (results.kind_cols, results.traffic_cols))
    where = f"The kinds come from {one} in both files. " if one == two else \
        f"The kinds come from {one} in the results and from {two} in the traffic. "
    if traffic.shares:
        notes.append(where + "The traffic is given as shares, so the ranges take them as exact.")
    else:
        notes.append(where + f"The mix rests on {count(round(traffic.requests), 'request')}"
                     + (", one row each." if not traffic.column else f", from the column {code(traffic.column)}."))
        if traffic.requests < FEW_REQUESTS:
            notes.append(f"{count(round(traffic.requests), 'request')} give a rough mix. The ranges allow for that, "
                         "and more requests would make them narrower.")
    if mix.missing:
        kinds = [f"{code(mix.names[kind])} ({pct(share)})" for kind, share in mix.missing.items()]
        notes.append(f"**No question covers {pct(1 - mix.covered)} of the requests:** {some(kinds)}. The scores on the "
                     f"real mix are for the other {pct(mix.covered)}.")
    left = [mix.names[kind] for kind in mix.unasked]
    close = [(mix.names[kind], mix.names[match]) for kind in mix.missing if kind not in MIXED
             for match in difflib.get_close_matches(kind, list(mix.members), 1, 0.75)]
    if close:
        pairs = [f"{code(name)} in the traffic and {code(match)} in the results" for name, match in close]
        notes.append(f"These may be the same kind: {some(pairs, 3)}. If so, run this again with "
                     f"--same \"{close[0][0]}={close[0][1]}\".")
    if left:
        number = sum(len(mix.members[kind]) for kind in mix.unasked)
        notes.append(f"{count(number, 'question')} {'is' if number == 1 else 'are'} about something that nobody asks "
                     f"in the traffic: {some([code(name) for name in left])}. "
                     f"{'It counts' if number == 1 else 'They count'} for nothing on the real mix.")
    thin = [f"{code(mix.names[kind])} ({len(mix.members[kind])})" for kind, share in mix.share.items()
            if kind in mix.members and len(mix.members[kind]) < FEW and share >= 0.05]
    if results.also:
        notes.append(f"Both files also have the column {code(results.also[0])}. To split the kinds by it as well, use "
                     f"--kind \"{','.join(results.kind_cols + results.also[:1])}\".")
    vague = [code(mix.names[kind]) for kind in mix.share if kind in mix.members and kind in MIXED]
    if vague:
        notes.append(f"Both files have the kind {listing(vague)}. It counts as the same one, but the questions under "
                     "it can be about other things than the requests.")
    if thin:
        notes.append(f"{'This kind has' if len(thin) == 1 else 'These kinds have'} much traffic and fewer than {FEW} "
                     f"questions: {some(thin)}. {'Its score is' if len(thin) == 1 else 'Their scores are'} little more "
                     "than a guess.")
    return notes + results.notes


def print_scores(mix):
    print("## Scores\n")
    rows, some_missing = [], 1 - mix.covered > 0.0005
    for model in mix.order:
        score, low, high = mix.alone(model, mix.real)
        rows.append([model, pct(mix.plain[model]), f"**{pct(score)}**", f"{pct(low)} to {pct(high)}"])
        if some_missing:
            rows[-1].append(f"{pct(mix.covered * low)} to {pct(mix.covered * high + 1 - mix.covered)}")
    table(["Model", "In the eval", "On the real mix", "Range"] + ["For all requests"] * some_missing, rows)
    print("**In the eval** every question counts the same. **On the real mix** every kind counts as often as people "
          "ask for it. The range holds the real score in about 95 of 100 cases, for questions and requests like these."
          + (" **For all requests** also allows for the kinds without a question: they could all go wrong, or all go "
             "right." if some_missing else "") + "\n")
    worth = 1 / sum(share ** 2 / len(mix.members[kind]) for kind, share in mix.real.items() if share)
    if worth < 0.8 * len(mix.results.questions):
        print(f"On the real mix the {len(mix.results.questions):,} questions are worth only about {round(worth):,}, "
              "because the kinds that people ask for most don't have the most questions.\n")


def print_pairs(mix, base):
    print(f"## Against {code(base)}\n")
    rows = [[model, change(*mix.against(model, base, mix.eval, False)), change(*mix.against(model, base, mix.real))]
            for model in mix.order if model != base]
    table(["Model", "In the eval", "On the real mix"], rows)
    print("Differences are in points, with their range. If a range includes 0, that difference could be luck.\n")


def print_kinds(mix):
    """Every kind with its share of both files and what it does to the score of the first few models."""
    models = mix.order[:3]
    means = {model: mix.by_kind(mix.values[model]) for model in models}
    best, rows = models[0], []
    kinds = list(mix.share) + mix.unasked
    for kind in kinds:
        there = kind in mix.members
        share = mix.share.get(kind, 0)
        rows.append([mix.names[kind], f"{len(mix.members[kind]):,}" if there else "0", pct(mix.eval.get(kind, 0)),
                     pct(share), *([pct(means[model][kind], 0) for model in models] if there else ["-"] * len(models)),
                     f"{1000 * share * (1 - means[best][kind]):.0f}" if there else "?"])
    print("## By kind\n")
    table(["Kind", "Questions", "Share of the eval", "Share of the traffic", *models,
           f"{best} fails, per 1,000 requests"], rows[:2 * SHOWN])
    if len(rows) > 2 * SHOWN:
        print(f"And {len(rows) - 2 * SHOWN} more kinds.\n")
    if len(mix.models) > len(models):
        print(f"Only the first {len(models)} of the {len(mix.models)} models are in this table.\n")
    push = {kind: (mix.real[kind] - mix.eval[kind]) * (means[best][kind] - mix.plain[best]) for kind in mix.members}
    gap = mix.scores[best] - mix.plain[best]
    ways = sorted((kind for kind in push if push[kind] * gap > 0), key=lambda kind: -abs(push[kind]))[:3]
    if abs(gap) >= 0.01:
        parts = [f"{code(mix.names[kind])} ({tenths(push[kind], '+')})" for kind in ways
                 if kind == ways[0] or abs(push[kind]) > 0.1 * abs(gap)]
        print(f"The real mix moves the score of {code(best)} by {tenths(gap, '+')} points. What pulls it "
              f"{'down' if gap < 0 else 'up'} most: {listing(parts)}.\n")


def print_plan(mix, args):
    print("## Which questions to add first\n")
    mixed = [kind for kind in mix.missing if kind in MIXED]
    if mixed:
        share = sum(mix.missing[kind] for kind in mixed)
        print(f"Read a sample of the requests under {listing([code(mix.names[kind]) for kind in mixed])} first "
              f"({pct(share)} of all) and sort them into kinds. Until then nobody knows what to write for them.\n")
    best = mix.order[0]
    new = mix.plan(best, args.add)
    now, later = mix.widths(best, new)
    order = sorted(new, key=lambda kind: -new[kind])
    table(["Kind", "Has", "Add"],
          [[mix.names[kind], f"{len(mix.members.get(kind, ())):,}", f"{new[kind]:,}"] for kind in order[:SHOWN]])
    if len(order) > SHOWN:
        print(f"And {sum(new[kind] for kind in order[SHOWN:]):,} for {len(order) - SHOWN} more kinds.\n")
    print(f"With these {args.add:,} the ranges shrink most. For all requests, the range of {code(best)} would go from "
          f"{points(now)} to about {round(100 * later)}. Take the new questions from real requests, picked at random "
          "within each kind and not only among those that went wrong.\n")
    if len(mix.models) > 1:
        one, two = sorted(chosen_pair(mix, args.base), key=mix.order.index)
        gap, low, _ = mix.against(one, two, mix.real)
        if float(tenths(low)) <= 0 and tenths(gap) != "0.0":
            extra = mix.enough(one, two)
            print(f"To be sure that {code(one)} is better than {code(two)}, it takes "
                  f"{f'about {extra:,}' if extra else f'more than {MOST:,}'} new questions, spread in this way, if its "
                  f"lead stays at {points(gap)}.\n")


def print_limits(mix):
    print("## What this can't tell\n")
    print("- Whether the questions of a kind are as hard as the real requests of that kind. If people ask harder ones, "
          "the real score is lower than any of these.")
    print("- Whether the requests are typical. A single day or a single customer can have a mix of its own.")
    best = mix.order[0]
    where = "the given mix of requests" if mix.results.traffic.shares else \
        f"the mix of {count(round(mix.results.traffic.requests), 'request')}"
    print(f"\nSay which mix a score belongs to. For {code(best)}: \"{pct(mix.scores[best])} on {where}"
          + (f", without the {pct(1 - mix.covered)} that no question covers" if mix.missing else "")
          + f". {pct(mix.plain[best])} with every question counted the same.\"")


def write_weights(mix, path):
    """What each question has to count for the plain weighted average to be the score on the real mix."""
    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["question", "kind", "weight"])
            for question in mix.results.questions:
                kind = mix.results.kind[question]
                writer.writerow([question, mix.names[kind], f"{mix.real[kind] / mix.eval[kind]:.4f}"])
    except OSError as error:
        fail(f"Could not write {path}: {error.strerror}.")


def main():
    parser = argparse.ArgumentParser(description="What would an eval score be on the real mix of requests?")
    parser.add_argument("file", help="the results, one row per question and model. CSV or JSON lines")
    parser.add_argument("traffic", help="how often each kind is asked for, or one row per request")
    parser.add_argument("--base", help="the model to compare the others with, such as the one in use now")
    parser.add_argument("--models", help="only look at these models, separated by commas")
    parser.add_argument("--kind", help="the column that says what kind a question is, or several to join")
    parser.add_argument("--traffic-kind", help="the same for the traffic, if the column has another name there")
    parser.add_argument("--count", help="the column of the traffic with the number of requests or the share")
    parser.add_argument("--same", help="kinds that have two names, such as \"refund=refunds\"")
    parser.add_argument("--add", type=int, default=50, help="how many new questions to plan for (50)")
    parser.add_argument("--weights", help="write what each question has to count to this CSV file")
    parser.add_argument("--id", help="the column with the question's id")
    parser.add_argument("--model", help="the column with the model's name, or two columns to join")
    parser.add_argument("--result", help="the column with the result: right or wrong, or a score from 0 to 1")
    args = parser.parse_args()
    if args.add < 1:
        fail("--add has to be 1 or more.")
    report(Results(args), args)


if __name__ == "__main__":
    main()
