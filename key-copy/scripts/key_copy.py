"""Checks whether a model has seen an answer key, from how often it repeats the key's known mistakes.

Usage:
    python key_copy.py results.csv --wrong wrong_keys.csv > report.md

results.csv holds the key and the answers of two or more models to the same questions. wrong_keys.csv lists questions
whose key is known to be wrong, such as the list that key-ceiling writes. A model that has seen the key gives its wrong
answers too, far more often than the other models do and than its mistakes on other questions would explain.
Needs Python 3 and nothing else.
"""

import argparse
import csv
import io
import json
import math
import os
import random
import re
import sys
from decimal import Decimal

ID_NAMES = ["id", "item", "item_id", "question_id", "example_id", "sample_id", "case_id", "task_id", "prompt_id"]
KEY_NAMES = ["key", "answer_key", "gold", "gold_label", "gold_answer", "reference", "reference_answer", "target",
             "correct_answer", "expected", "expected_answer", "ground_truth", "truth"]
MODEL_NAMES = ["model", "model_name", "model_id", "system", "llm", "agent"]
ANSWER_NAMES = ["answer", "model_answer", "prediction", "pred", "predicted", "response", "output", "choice", "label"]
MARK_NAMES = ["correct", "is_correct", "passed", "pass", "mark", "score", "grade"]
QUESTION_NAMES = ["question", "prompt", "problem", "text", "input", "message", "sentence", "title"]
RIGHT_NAMES = ["right_answer", "corrected_answer", "corrected_key", "new_key", "fixed_key", "correct_answer", "fix"]
WRONG_KEY_NAMES = ["key", "wrong_key", "old_key", "original_key", "answer_key", "gold", "gold_label", "reference"]

YES = {"1", "true", "yes", "y", "pass", "passed", "correct"}
NO = {"0", "false", "no", "n", "fail", "failed", "incorrect"}

MIN_WRONG = 5             # fewer known wrong keys than this can't single out a model
SURE = 0.01               # the chance of accusing any honest model, over all models together
HINT = 0.05
TRICKY = 1.5              # how far the odds of a repeat may rise: wrong keys sit on trickier questions than the rest
USUALLY = 0.8             # how often a model has to be noticed before the report says it usually would be
TRIES = 100               # simulated models for that
CLEAREST = 8              # questions listed as the clearest evidence
Z = 1.959964


def fail(message):
    print(f"key_copy: {message}", file=sys.stderr)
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


def find_column(columns, wanted, names):
    """The column asked for, or the first known name in the file, or None."""
    if wanted:
        if wanted in columns:
            return wanted
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return next((lower[name] for name in names if name in lower), None)


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def clean(value):
    """Answers are compared without case, outer quotes and brackets or a final full stop. 1,200.0 reads as 1200."""
    text = re.sub(r"\s+", " ", str(value).replace("_", " ")).strip().lower().strip("\"'`* ")
    text = re.sub(r"^[\[({]\s*([^\[\](){},;]*?)\s*[\])}]$", r"\1", text)      # (B) is B, but (3, 4) stays as it is
    text = re.sub(r"^([a-z])\s*[).:]$", r"\1", text)                          # B) and B. are B too
    text = text.rstrip(" .;!") or text
    if re.fullmatch(r"[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?|[+-]?\.\d+", text):
        text = format(Decimal(text.replace(",", "")).normalize(), "f")
    return text


def read_mark(value, column):
    text = clean(value)
    if text in YES or text in NO:
        return int(text in YES)
    if text:
        fail(f"The {column} column has {value!r}. Marks have to be 0 or 1, true or false, or pass or fail.")
    return None


def load(args):
    """The questions with their key, and what every model answered."""
    rows = read_rows(args.file)
    columns = columns_of(rows)
    items = read_rows(args.items) if args.items else None
    named = split_names(args.models)
    wide = named and all(name in columns for name in named)
    model_col = None if wide else find_column(columns, args.model, MODEL_NAMES)
    if model_col:
        data = load_long(rows, items, args, columns, model_col, named)
    else:
        data = load_wide(rows, items, args, columns, named)
    if len(data["answers"]) < 2:
        fail(f"Found {count(len(data['answers']), 'model')} in {args.file}. The check compares models with each other, "
             "so it needs two or more. Name their columns with --models.")
    total = len(data["ids"])
    for model, answers in data["answers"].items():
        gone = answers.count("")
        if gone > total / 5:
            fail(f"{model} has no answer on {gone:,} of the {total:,} questions. Leave it out with --models, or give "
                 "all of its answers.")
        if gone:
            data["notes"].append(f"{model} has no answer on {count(gone, 'question')}, "
                                 f"{'which counts' if gone == 1 else 'which count'} as marked wrong.")
    if data["other"]:
        data["notes"].append(f"Not used as models: {', '.join(data['other'])}. If a model is missing, name them all "
                             "with --models.")
    return data


def key_column(rows, args, taken, path):
    columns = columns_of(rows)
    free = [column for column in columns if column not in taken]
    found = find_column(free, args.key, KEY_NAMES + ["answer", "label"])
    if not found:
        fail(f"Could not find the answer key in {path}. Name its column with --key. The columns are: "
             f"{', '.join(columns)}.")
    return found


def load_long(rows, items, args, columns, model_col, named):
    """One row per model and question. The key is in the same file or in one of its own."""
    id_col = find_column(columns, args.id, ID_NAMES)
    if not id_col:
        fail(f"Could not find the question's id. Name its column with --id. The columns are: {', '.join(columns)}.")
    names = ANSWER_NAMES
    if not items and not args.key and not find_column(columns, None, KEY_NAMES):
        # Next to a prediction or a response, a column called answer or label is the key's
        names = [name for name in ANSWER_NAMES if name not in ("answer", "label")] + ["answer", "label"]
    answer_col = find_column([column for column in columns if column != args.key], args.answer, names)
    if not answer_col:
        fail("Could not find the models' answers. Pass or fail isn't enough here, because the check looks at which "
             f"wrong answer a model gave. Name the column with --answer. The columns are: {', '.join(columns)}.")
    mark_col = find_column(columns, args.mark, MARK_NAMES)
    source = items or rows
    key_col = key_column(source, args, set() if items else {model_col, answer_col, mark_col}, args.items or args.file)
    key_id = find_column(columns_of(source), args.id, ID_NAMES)
    if not key_id:
        fail(f"Could not find the question's id in {args.items}. Name its column with --id.")
    first = {}                                # the first row with a key, for each question
    for row in source:
        if row.get(key_id, "") and row.get(key_col, ""):
            kept = first.setdefault(row[key_id], row)
            if clean(kept[key_col]) != clean(row[key_col]):
                fail(f"Question {row[key_id]!r} has two keys, {kept[key_col]!r} and {row[key_col]!r}. It can have one.")
    models = [name for name in dict.fromkeys(row.get(model_col, "") for row in rows) if name]
    unknown = [name for name in named if name not in models]
    if unknown:
        fail(f"No model named {unknown[0]!r}. The models are: {', '.join(models)}.")
    models = named or models
    place = {name: number for number, name in enumerate(first)}
    answers = {model: [""] * len(place) for model in models}
    marks = {model: [None] * len(place) for model in models}
    seen, lost, repeats, notes = set(), set(), 0, []
    for row in rows:
        model, name = row.get(model_col, ""), row.get(id_col, "")
        if model not in answers or not name:
            continue
        if name not in place:
            lost.add(name)
        elif (model, name) in seen:
            repeats += 1
        else:
            seen.add((model, name))
            answers[model][place[name]] = row.get(answer_col, "")
            if mark_col:
                marks[model][place[name]] = read_mark(row.get(mark_col, ""), mark_col)
    if repeats > len(rows) / 10:
        fail(f"{repeats:,} of the {len(rows):,} rows repeat a question for the same model. Give one answer per model "
             "and question.")
    if repeats:
        notes.append(f"{count(repeats, 'row')} repeated a question for the same model. Only the first one counts.")
    if lost:
        notes.append(f"{count(len(lost), 'question')} had no key and {'was' if len(lost) == 1 else 'were'} left out.")
    text_col = find_column(columns_of(source), None, QUESTION_NAMES)
    return {"ids": list(first), "keys": [row[key_col] for row in first.values()], "answers": answers, "marks": marks,
            "text": [row.get(text_col, "") if text_col else "" for row in first.values()], "notes": notes,
            "other": []}


def load_wide(rows, items, args, columns, named):
    """One row per question, with a column for the key and one for each model's answers."""
    notes = []
    if items:
        id_col, item_id = find_column(columns, args.id, ID_NAMES), find_column(columns_of(items), args.id, ID_NAMES)
        if not id_col or not item_id:
            fail(f"{args.file} and {args.items} need an id column each, to match their rows. Name it with --id.")
        given = {row.get(id_col, ""): row for row in rows}
        rows = [{**row, **given.pop(row.get(item_id, ""), {})} for row in items]
        if given:
            notes.append(f"{count(len(given), 'question')} had no key and {'was' if len(given) == 1 else 'were'} left "
                         "out.")
        columns = columns_of(rows)
    unknown = [name for name in named if name not in columns]
    if unknown:
        fail(f"No column named {unknown[0]!r}. The columns are: {', '.join(columns)}.")
    id_col = find_column(columns, args.id, ID_NAMES)
    key_col = key_column(rows, args, set(named), args.items or args.file)
    text_col = find_column([column for column in columns if column not in named], None, QUESTION_NAMES)
    kept = [(number, row) for number, row in enumerate(rows, 1) if row.get(key_col, "")]
    if len(kept) < len(rows):
        left = len(rows) - len(kept)
        notes.append(f"{count(left, 'row')} had no key and {'was' if left == 1 else 'were'} left out.")
    keys = [clean(row[key_col]) for _, row in kept]
    models, other = named, []
    if not named:
        for column in columns:
            if column in (id_col, key_col, text_col):
                continue
            if find_column([column], None, KEY_NAMES + RIGHT_NAMES):      # a second key or a corrected one
                other.append(column)
                continue
            pairs = [(clean(row.get(column, "")), key) for (_, row), key in zip(kept, keys) if row.get(column, "")]
            # A model's column gives the key's answer on many rows. A topic or a word count doesn't
            same = sum(answer == key for answer, key in pairs)
            (models if pairs and same >= len(pairs) / 4 else other).append(column)
    ids, seen = [], {}
    for number, row in kept:
        name = (row.get(id_col, "") if id_col else "") or f"row {number}"
        seen[name] = seen.get(name, 0) + 1
        ids.append(name if seen[name] == 1 else f"{name} (row {number})")
    if len(ids) - len(seen) > len(ids) / 10:
        fail(f"{len(ids) - len(seen):,} of the {len(ids):,} rows repeat an id. If each row is one model's answer, name "
             "the column with the model's name with --model. If they are different questions, give each its own id.")
    return {"ids": ids, "keys": [row[key_col] for _, row in kept],
            "answers": {model: [row.get(model, "") for _, row in kept] for model in models},
            "marks": {model: [None] * len(kept) for model in models},
            "text": [row.get(text_col, "") if text_col else "" for _, row in kept], "notes": notes, "other": other}


def read_wrong(args, data):
    """The questions whose key is known to be wrong: the key's answer, and the right one where the list gives it."""
    place = {clean(name): number for number, name in enumerate(data["ids"])}
    if os.path.exists(args.wrong):
        rows = read_rows(args.wrong)
        columns = columns_of(rows)
        id_col = find_column(columns, args.wrong_id, ID_NAMES)
        if not id_col and len(columns) == 1:              # a bare list of ids, perhaps with no header
            id_col = columns[0]
            if clean(id_col) in place:
                rows.insert(0, {id_col: id_col})
        if not id_col:
            fail(f"Could not find the question's id in {args.wrong}. Name its column with --wrong-id. The columns are: "
                 f"{', '.join(columns)}.")
        right_col = find_column(columns, None, RIGHT_NAMES)
        key_col = find_column([column for column in columns if column != right_col], None, WRONG_KEY_NAMES)
        listed = [[row.get(column, "") if column else "" for column in (id_col, key_col, right_col)]
                  for row in rows if row.get(id_col, "")]
    else:                                                 # ids on the command line, as q14 or q14=the right answer
        if "/" in args.wrong or re.search(r"\.(csv|tsv|jsonl?|txt)$", args.wrong):
            fail(f"Could not open {args.wrong}: No such file or directory.")
        listed = [(name.strip(), "", right.strip()) for name, _, right in
                  (part.partition("=") for part in args.wrong.split(",")) if name.strip()]
    wrong, lost, odd = {}, [], []
    for name, key, right in listed:
        i = place.get(clean(name))
        if i is None:
            lost.append(name)
            continue
        now = clean(data["keys"][i])
        if key and clean(key) != now and clean(right) != now:
            odd.append(name)
            continue
        key = key or data["keys"][i]
        if right and clean(right) == clean(key):
            fail(f"The list gives {right!r} as the right answer to {name}, and that is the key's answer too. If the "
                 "results already have the corrected key, add a column named key with the old one.")
        wrong[i] = (key, right)
    if len(odd) > len(listed) / 10:
        fail(f"The list and the results have different keys for {count(len(odd), 'question')}, such as {odd[0]}. The "
             "list may belong to another version of the test. If the results already have the corrected key, add the "
             "right answers to the list under right_answer.")
    if odd:
        data["notes"].append(f"{count(len(odd), 'question')} {'has' if len(odd) == 1 else 'have'} one key on the list "
                             f"and another in the results, and {'was' if len(odd) == 1 else 'were'} left out: "
                             f"{', '.join(odd)}.")
    if lost:
        data["notes"].append(f"{count(len(lost), 'question')} on the list of wrong keys "
                             f"{'is' if len(lost) == 1 else 'are'} not in the results: {', '.join(lost[:5])}"
                             f"{' and more' if len(lost) > 5 else ''}.")
    if len(wrong) < MIN_WRONG:
        fail(f"{count(len(wrong), 'known wrong key')} {'is' if len(wrong) == 1 else 'are'} too few to tell anything. "
             f"Use at least {MIN_WRONG}, and 20 or more if the check should also clear models.")
    if len(wrong) == len(data["ids"]):
        fail("Every question in the results is on the list of wrong keys. The check needs the other questions too, to "
             "see how each model usually goes wrong.")
    return wrong


# The two comparisons

class Check:
    """Who gives the key's wrong answers, and who shares wrong answers with whom on the other questions."""

    def __init__(self, data, wrong):
        self.models, self.wrong = list(data["answers"]), wrong
        self.total = len(data["ids"])
        self.keys = [clean(wrong[i][0] if i in wrong else key) for i, key in enumerate(data["keys"])]
        self.said = {model: [clean(answer) for answer in answers] for model, answers in data["answers"].items()}
        self.marks = {}
        # A mark in the file stands, unless the results already have the corrected key for that question
        stale = {i for i in wrong if clean(data["keys"][i]) != self.keys[i]}
        for model in self.models:
            given = data["marks"][model]
            self.marks[model] = [int(said == key) if mark is None or i in stale else mark
                                 for i, (said, key, mark) in enumerate(zip(self.said[model], self.keys, given))]
        self.repeats = [{model for model in self.models if self.said[model][i] == self.keys[i]} for i in wrong]
        self.shared = []                      # for every wrong answer on another question, the models that gave it
        for i in range(self.total):
            if i not in wrong:
                groups = {}
                for model in self.models:
                    if self.said[model][i] not in ("", self.keys[i]):
                        groups.setdefault(self.said[model][i], set()).add(model)
                self.shared += groups.values()

    def sizes(self, group, model):
        """Cases where 1, 2, 3 or more models of the group give the same wrong answer, and those that include the model.

        First for the key's mistakes, then for wrong answers to the other questions. An answer that all of them give, or
        none, says nothing about who is different.
        """
        tables = []
        for cases in (self.repeats, self.shared):
            all_, own = [0] * len(group), [0] * len(group)
            for case in cases:
                size = len(case & group)
                if 0 < size < len(group):
                    all_[size] += 1
                    own[size] += model in case
            tables.append((all_, own))
        return tables

    def chance(self, model, group):
        """How likely an honest model is to repeat this many of the key's mistakes, by the more doubtful comparison."""
        return max(chances(len(group), *self.sizes(group, model)))

    def rates(self, model, others):
        """On the known wrong keys: the model's rate of repeats, the others' average, and its habit elsewhere.

        The habit is how often it gives a wrong answer that another model gives too, against the same for the others.
        """
        def habit(name):
            group = others | {model}
            return sum(name in case and len(case & group) > 1 for case in self.shared)
        n = len(self.repeats)
        own = sum(model in case for case in self.repeats) / n
        average = sum(len(case & others) for case in self.repeats) / len(others) / n
        usual = sum(map(habit, others)) / len(others)
        return own, average, habit(model) / usual if usual else 1.0

    def seen(self, model, others):
        """The share of the test the model has probably seen, with a range, and its score without that share."""
        own, average, habit = self.rates(model, others)
        n = len(self.repeats)
        guesses = sorted([(own - average) / (1 - average) if average < 1 else 0.0, own - average * habit])
        low, high = jeffreys(round(own * n), n)
        # How sure the others' average is: it varies by question and from model to model
        by_question = [len(case & others) / len(others) for case in self.repeats]
        by_model = [sum(name in case for case in self.repeats) / n for name in others]
        blur = Z * math.sqrt(variance(by_question) / n + variance(by_model) / len(others))
        least = max(0.0, guesses[0] - math.hypot(own - low, blur) / (1 - average if average < 1 else 1))
        most = min(1.0, guesses[1] + math.hypot(high - own, blur))
        middle = min(max(sum(guesses) / 2, least), most)
        marked = sum(self.marks[model]) / self.total
        without = [max(0.0, (marked - share) / (1 - share)) if share < 1 else None for share in (middle, most, least)]
        return (middle, least, most), marked, without

    def noticed_from(self, model, group, bar):
        """The smallest share of the test, in steps of 5%, that would usually give this model away if it had seen it."""
        others = group - {model}
        cases = [len(case & others) for case in self.repeats]
        average = sum(cases) / len(cases) / len(others)
        honest = [(size + average) / (len(others) + 1) for size in cases]
        _, (all_, own) = self.sizes(group, model)
        dice = random.Random(1)

        def noticed(share):
            hits = 0
            for _ in range(TRIES):
                key_all, key_own = [0] * len(group), [0] * len(group)
                for size, rate in zip(cases, honest):
                    repeated = dice.random() < share + (1 - share) * rate
                    if 0 < size + repeated < len(group):
                        key_all[size + repeated] += 1
                        key_own[size + repeated] += repeated
                now_all, now_own = all_[:], own[:]
                for size in range(1, len(group)):         # it would make that much fewer mistakes elsewhere
                    fewer = sum(dice.random() < share for _ in range(own[size]))
                    now_all[size] -= fewer
                    now_own[size] -= fewer
                    if size > 1:
                        now_all[size - 1] += fewer
                hits += max(chances(len(group), (key_all, key_own), (now_all, now_own))) < bar
            return hits >= USUALLY * TRIES

        low, high = 0, 21                     # in twentieths. 21 means not even a model that has seen all of it
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (low, middle) if noticed(middle / 20) else (middle, high)
        return high / 20 if high <= 20 else None


def chances(many, key_table, other_table):
    """The chance of this many repeats or more, by each comparison.

    Against the other models: whoever gives the key's wrong answer is equally likely to be any of them.
    Against its own habit: it is among them as often as among equally many models that share a wrong answer elsewhere,
    with odds up to TRICKY times as high.
    """
    (key_all, key_own), (all_, own) = key_table, other_table
    hits, alike, habit = sum(key_own), [1.0], [1.0]
    for size in range(1, many):
        cases = key_all[size]
        for _ in range(cases):
            alike = add_case(alike, size / many)
        if cases:
            habit = spread(habit, draw(cases + all_[size], key_own[size] + own[size], cases, TRICKY))
    return tail(alike, hits), tail(habit, hits)


def add_case(odds, rate):
    return [now * (1 - rate) + before * rate for now, before in zip(odds + [0.0], [0.0] + odds)]


def spread(first, second):
    out = [0.0] * (len(first) + len(second) - 1)
    for i, a in enumerate(first):
        for j, b in enumerate(second):
            out[i + j] += a * b
    return out


def draw(total, marked, taken, pull):
    """The odds of 0, 1, 2 and so on marked cases when some are taken from a total.

    A marked case is favored by the pull. With a pull of 1 all are alike (Fisher's noncentral hypergeometric).
    """
    def ways(n, k):
        return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    logs = [ways(marked, k) + ways(total - marked, taken - k) + k * math.log(pull)
            if taken - k <= total - marked else -math.inf for k in range(min(marked, taken) + 1)]
    top = max(logs)
    weights = [math.exp(log - top) for log in logs]
    whole = sum(weights)
    return [weight / whole for weight in weights]


def tail(odds, hits):
    return min(1.0, sum(odds[hits:]))


def variance(values):
    middle = sum(values) / len(values)
    return sum((value - middle) ** 2 for value in values) / (len(values) - 1) if len(values) > 1 else 0.0


def beta_share(a, b, x):
    """The regularized incomplete beta function, by its continued fraction."""
    if x <= 0 or x >= 1:
        return float(x >= 1)
    if x > (a + 1) / (a + b + 2):
        return 1 - beta_share(b, a, 1 - x)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)) / a
    c, d = 1.0, 1 / (1 - (a + b) * x / (a + 1))
    total = d
    for m in range(1, 500):
        for step in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                     -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 / ((1 + step * d) or 1e-300)
            c = (1 + step / c) or 1e-300
            total *= c * d
        if abs(c * d - 1) < 1e-12:
            break
    return front * total


def jeffreys(hits, n):
    """A 95% range for a share, from hits in n."""
    limits = []
    for part, edge in ((0.025, hits <= 0), (0.975, hits >= n)):
        low, high = 0.0, 1.0
        for _ in range(0 if edge else 60):
            middle = (low + high) / 2
            if beta_share(hits + 0.5, n - hits + 0.5, middle) < part:
                low = middle
            else:
                high = middle
        limits.append(float(part > 0.5) if edge else (low + high) / 2)
    return limits


def sift(check):
    """Takes out the model that stands out most, as long as one does, and compares the rest with each other again."""
    group, found = set(check.models), []
    while len(group) > 1:
        odds = {model: check.chance(model, group) for model in check.models if model in group}
        worst = min(odds, key=odds.get)
        if odds[worst] * len(group) >= SURE:
            return found, group, odds
        found.append(worst)
        group.remove(worst)
    return found, group, {}


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def about(value):
    return "hardly any" if value < 0.5 else f"about {round(value):,}"


def how_rare(chance):
    """The chance in plain words. It rests on simple assumptions, so it never claims more than once in 10,000."""
    if chance <= 1e-4:
        return "less than once in 10,000 checks"
    times = 1 / chance
    size = 10 ** (len(str(int(times))) - 1)
    return f"about once in {int(times / size) * size:,} checks"


def report(args, data, wrong):
    check = Check(data, wrong)
    found, rest, odds = sift(check)
    n = len(wrong)
    hits = {model: sum(model in case for case in check.repeats) for model in check.models}
    hints = [model for model in check.models if odds and model in rest and odds[model] * len(rest) < HINT]
    print("# Key copy\n")
    print_headline(check, found, hints)
    for model in found + hints:
        others = rest - {model}
        _, average, habit = check.rates(model, others)
        chance = check.chance(model, others | {model}) * (len(others) + 1)
        alone, usual = len(others) == 1, f"{average * n:,.1f}".removesuffix(".0")
        print(f"{model} gives the key's wrong answer on {hits[model]:,} of the {n:,} questions whose key is known to "
              f"be wrong. {'The other model does' if alone else 'The other models do'} that {usual} "
              f"{'time' if usual == '1' else 'times'}{'' if alone else ' on average'}, and {model}'s mistakes on other "
              f"questions would explain {about(average * habit * n)}. If {model} hadn't seen the key, a gap like this "
              f"would turn up {how_rare(chance)}.\n")
    notes = data["notes"] + warnings(check, hits, n)
    if notes:
        print("".join(f"- {note}\n" for note in notes))
    print_table(check, found, rest, hints, hits, n)
    for model in found:
        print_seen(check, data, model, rest)
    print_limits(check, [model for model in check.models if model in rest and model not in hints], rest, n)
    print_next(found, hints, n)
    if args.evidence:
        write_evidence(args.evidence, check, data, wrong)


def print_headline(check, found, hints):
    if found:
        one = len(found) == 1
        print(f"**{listing(found)} {'has' if one else 'have'} very likely seen this answer key**, unless "
              f"{found[0] if one else 'they'} or {'a model related to it' if one else 'models related to them'} helped "
              "to write the key.\n")
    elif hints:
        print(f"**No model clearly stands out, but {listing(hints)} {'is' if len(hints) == 1 else 'are'} worth a "
              "closer look.**\n")
    else:
        print(f"**No model stands out.** Each of the {len(check.models):,} gives this key's wrong answers about as "
              "often as the other models' answers and its own mistakes elsewhere would explain.\n")


def warnings(check, hits, n):
    """What about the list or the models could keep the check from seeing anything."""
    notes, average = [], sum(hits.values()) / len(hits)
    for model in check.models:
        if not hits[model] and average >= 3:              # by luck alone that happens about once in 20 times
            notes.append(f"{model} repeats none of the wrong keys. If the list was made by reading {model}'s mistakes, "
                         f"that is why, and this check can't say anything about {model}. A list from a random check "
                         "treats all models alike.")
    if average > n / 2:
        notes.append(f"The models repeat {pct(average / n, 0)} of the wrong keys on average, which is a lot. If all of "
                     "them have seen the key, none stands out, and this check can't tell.")
    return notes


def print_table(check, found, rest, hints, hits, n):
    rights = {i: clean(right) for i, (_, right) in check.wrong.items() if right}
    print(f"## On the {n:,} questions with a wrong key\n")
    print("| Model | Score as marked | Gives the key's wrong answer |" + (" Gives the right answer |" if rights else "")
          + " Reading |")
    print("| --- | --- | --- |" + (" --- |" if rights else "") + " --- |")
    for model in sorted(check.models, key=lambda name: -hits[name]):
        cells = [model, pct(sum(check.marks[model]) / check.total), f"{hits[model]:,}"]
        if rights:
            cells.append(f"{sum(check.said[model][i] == right for i, right in rights.items()):,}")
        cells.append("has very likely seen the key" if model in found else
                     "more than expected, worth a closer look" if model in hints else
                     "nothing unusual" if len(rest) > 1 else "nobody left to compare it with")
        print("| " + " | ".join(cells) + " |")
    print()


def print_seen(check, data, model, others):
    (middle, least, most), marked, (without, low, high) = check.seen(model, others)
    print(f"## What {model} has seen\n")
    print(f"- About {pct(middle, 0)} of this test ({pct(least, 0)} to {pct(most, 0)}).")
    if most > 0.95 or without is None:
        print(f"- It is marked at {pct(marked)}. It may have seen nearly all of the test, so that score says little "
              "about what it can do.")
    else:
        print(f"- It is marked at {pct(marked)}. Without the part it has seen that would be about {pct(without, 0)} "
              f"({pct(low, 0)} to {pct(high, 0)}).")
    alone = [i for i, case in zip(check.wrong, check.repeats) if model in case and not case & others]
    if alone:
        print(f"- On {len(alone):,} of the {len(check.wrong):,} questions it gives the key's wrong answer and "
              f"{'the other model' if len(others) == 1 else 'none of the others'} "
              f"{'does not' if len(others) == 1 else 'does'}. "
              + ("That one is the clearest:" if len(alone) == 1 else "Those are the clearest:" if len(alone) <= CLEAREST
                 else f"Those are the clearest. The first {CLEAREST}:"))
        text = any(data["text"][i] for i in alone)
        print("\n| Id |" + (" Question |" if text else "") + f" The key and {model} say | Right answer |")
        print("| --- |" + (" --- |" if text else "") + " --- | --- |")
        for i in alone[:CLEAREST]:
            words = data["text"][i].replace("|", "/").replace("\n", " ")
            words = words if len(words) <= 90 else words[:87].rstrip() + "..."
            print(f"| {data['ids'][i]} |" + (f" {words} |" if text else "")
                  + f" {check.wrong[i][0]} | {check.wrong[i][1] or 'not on the list'} |")
    print()


def print_limits(check, clear, rest, n):
    print("## What this check can't tell\n")
    if len(rest) > 1:
        shares = {model: check.noticed_from(model, rest, SURE / len(rest)) for model in clear}
        known = sorted({share for share in shares.values() if share})
        if known:
            span = (f"{pct(known[0], 0)} of the test" if len(known) == 1 else
                    f"{pct(known[0], 0)} to {pct(known[-1], 0)} of the test, depending on the model")
            print(f"- With {n:,} known wrong keys, a model would usually be noticed (8 times in 10) if it had seen "
                  f"{span}. One that has seen less can slip through, so nothing unusual doesn't mean clean.")
        blind = [model for model in clear if not shares[model]]
        if blind:
            print(f"- For {listing(blind)} there is too little here to notice anything, even after seeing the whole "
                  "test. Find more wrong keys first.")
    print("- The models are compared with each other. If all of them have seen the key, none stands out.")
    print("- A model can repeat the key's mistakes without having seen this test. That happens when it or a relative "
          "of it helped to write the key, and when it learned from the same wrong source as the person who did.\n")


def print_next(found, hints, n):
    print("## Next\n")
    if found:
        one = len(found) == 1
        print(f"- Find out how the key was written. If {found[0] if one else 'one of them'} or a related model helped, "
              "that explains the match, and it says nothing about having seen the test.")
        print("- Read the questions listed above and make sure the key is really wrong there.")
        print(f"- Give all the models new questions of the same kind, with other names or numbers. If {listing(found)} "
              f"{'drops' if one else 'drop'} much further there than the others, that settles it.")
        print(f"- Until then, leave {'its score' if one else 'their scores'} on this test out of any comparison.")
    if hints:
        print(f"- Don't say anything about {listing(hints)} yet. Find more wrong keys and run this again first.")
    if n < 20:
        print(f"- Find more wrong keys. {n:,} can make a strong case against a model, but they can't clear one.")
    elif not found and not hints:
        print("- Nothing here speaks against comparing these models on this test. More known wrong keys would show "
              "smaller leaks.")


def write_evidence(path, check, data, wrong):
    text = any(data["text"][i] for i in wrong)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id"] + (["question"] if text else []) + ["key", "right_answer", "repeated_by", *check.models])
        for (i, (key, right)), case in zip(wrong.items(), check.repeats):
            writer.writerow([data["ids"][i]] + ([data["text"][i]] if text else []) + [key, right]
                            + ["; ".join(model for model in check.models if model in case)]
                            + [data["answers"][model][i] for model in check.models])


def main():
    parser = argparse.ArgumentParser(description="Has a model seen this answer key? Then it repeats its mistakes.")
    parser.add_argument("file", help="results of two or more models on the same questions. CSV or JSON lines")
    parser.add_argument("--wrong", required=True, help="a file with the questions whose key is known to be wrong, or "
                        "their ids separated by commas")
    parser.add_argument("--items", help="a separate file with the key for each id")
    parser.add_argument("--models", help="which models to use, or the columns with their answers, separated by commas")
    parser.add_argument("--evidence", help="also write every model's answer to the listed questions to this file")
    parser.add_argument("--id", help="the column with the question's id")
    parser.add_argument("--key", help="the column with the answer key")
    parser.add_argument("--model", help="the column with the model's name, when each row is one model's answer")
    parser.add_argument("--answer", help="the column with the model's answer, in the same layout")
    parser.add_argument("--mark", help="the column with pass or fail, in the same layout")
    parser.add_argument("--wrong-id", help="the column with the question's id in the list of wrong keys")
    args = parser.parse_args()
    data = load(args)
    report(args, data, read_wrong(args, data))


if __name__ == "__main__":
    main()
