"""Works out how wrong an answer key is from a small recheck, and the highest score it lets a model get.

Usage:
    python key_ceiling.py plan results.csv --dir check
    python key_ceiling.py settle --dir check
    python key_ceiling.py report --dir check

plan picks the questions to recheck and writes them to check/checklist.csv without the key. Someone fills in the
right answers. settle lists the questions where those answers and the key differ, in check/settle.csv, for a second
look that doesn't say which answer is the key's. report prints how many keys are wrong, the highest score a model
could be marked at, and what the models would score on a right key.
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
from functools import lru_cache
from itertools import combinations
from statistics import NormalDist

ID_NAMES = ["id", "item", "item_id", "question_id", "example_id", "sample_id", "case_id", "task_id", "prompt_id"]
KEY_NAMES = ["key", "answer_key", "gold", "gold_label", "gold_answer", "reference", "reference_answer", "target",
             "correct_answer", "expected", "expected_answer", "ground_truth", "truth"]
MODEL_NAMES = ["model", "model_name", "model_id", "system", "llm", "agent", "labeler", "annotator"]
ANSWER_NAMES = ["answer", "model_answer", "prediction", "pred", "predicted", "response", "output", "choice", "label"]
MARK_NAMES = ["correct", "is_correct", "passed", "pass", "mark", "score", "grade"]
SHOW_NAMES = ["question", "prompt", "problem", "text", "input", "context", "passage", "document", "message", "ticket",
              "review", "sentence", "title", "body", "options", "choices", "a", "b", "c", "d", "e", "image", "url"]

YES = {"1", "true", "yes", "y", "pass", "passed", "correct"}
NO = {"0", "false", "no", "n", "fail", "failed", "incorrect"}
UNCLEAR = {"unclear", "unsure", "?", "can't tell", "cant tell", "cannot tell", "don't know", "dont know"}

CHECKS = 150              # questions to recheck when nobody says how many
MIN_CHECKS = 20
FLOOR = 10                # the plan takes at least this many from every group of questions
MIN_PER_GROUP = 5         # and the report needs this many answers from each
# How the questions are split, and the share of wrong keys to expect in each part when sharing out the checks.
# These guesses only decide where to look. The estimate itself doesn't use them
GROUPS = {0: [("in the whole file", 0.05)],
          1: [("the model disagrees with the key", 0.25), ("the model matches the key", 0.02)],
          2: [("most models disagree with the key", 0.35), ("some models disagree with the key", 0.08),
              ("every model matches the key", 0.02)]}
Z = 1.959964


def fail(message):
    print(f"key_ceiling: {message}", file=sys.stderr)
    sys.exit(2)


# Reading and writing files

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


def write_rows(path, header, rows):
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    # The mark at the start tells Excel that accents and other scripts are in UTF-8. Plain English doesn't need it
    encoding = "utf-8" if text.getvalue().isascii() else "utf-8-sig"
    with open(path, "w", newline="", encoding=encoding) as f:
        f.write(text.getvalue())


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


# Reading the results: one key per question, and what each model answered

def load(args):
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
    keys = [clean(key) for key in data["keys"]]
    if not keys:
        fail("No question has a key.")
    data["models"] = list(data["answers"] or data["marks"])
    for model in data["models"]:
        given = data["answers"].get(model) or data["marks"][model]
        gone = sum(value in ("", None) for value in given)
        if gone > len(given) / 5:
            fail(f"{model} has no answer on {gone:,} of the {len(given):,} questions. Leave it out with --models, or "
                 "give all of its answers.")
        if gone:
            data["notes"].append(f"{model} has no answer on {count(gone, 'question')}, "
                                 f"{'which counts' if gone == 1 else 'which count'} as marked wrong.")
        marks = data["marks"].get(model) or [None] * len(keys)
        if model in data["answers"]:
            matches = [int(clean(answer) == key) for answer, key in zip(given, keys)]
            marks = [match if mark is None else mark for mark, match in zip(marks, matches)]
        data["marks"][model] = [mark or 0 for mark in marks]
        if sum(data["marks"][model]) < len(keys) / 10:
            data["notes"].append(f"{model} matches the key on fewer than one question in ten. Check that the file has "
                                 "its final answers, written the way the key writes them.")
    return data


def questions(rows, args, taken, path):
    """The columns with the id, the key and what to show, in the file that holds one row per question."""
    columns = columns_of(rows)
    id_col = find_column(columns, args.id, ID_NAMES)
    free = [column for column in columns if column not in taken]
    key_col = find_column(free, args.key, KEY_NAMES + ["answer", "label"])
    if not key_col:
        fail(f"Could not find the answer key in {path}. Name its column with --key. The columns are: "
             f"{', '.join(columns)}.")
    show = split_names(args.show)
    for name in show:
        find_column(columns, name, [])
    if key_col in show:
        fail(f"{key_col} holds the key, so whoever checks can't see it. Take it out of --show.")
    if not show:
        show = [column for column in free
                if column not in (key_col, id_col) and column.lower().replace(" ", "_") in SHOW_NAMES]
    return id_col, key_col, show


def load_long(rows, items, args, columns, model_col, named):
    """One row per model and question. The key and the question are in the same file or in one of their own."""
    id_col = find_column(columns, args.id, ID_NAMES)
    if not id_col:
        fail(f"Could not find the question's id. Name its column with --id. The columns are: {', '.join(columns)}.")
    names = ANSWER_NAMES
    if not items and not args.key and not find_column(columns, None, KEY_NAMES):
        # Next to a prediction or a response, a column called answer or label is the key's
        names = [name for name in ANSWER_NAMES if name not in ("answer", "label")] + ["answer", "label"]
    answer_col = find_column([column for column in columns if column != args.key], args.answer, names)
    mark_col = find_column(columns, args.mark, MARK_NAMES)
    if not answer_col and not mark_col:
        fail("Could not find the models' answers. Name their column with --answer. The columns are: "
             f"{', '.join(columns)}.")
    source = items or rows
    taken = set() if items else {model_col, answer_col, mark_col}
    key_id, key_col, show = questions(source, args, taken, args.items or args.file)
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
    answers = {model: [""] * len(place) for model in models} if answer_col else {}
    marks = {model: [None] * len(place) for model in models} if mark_col else {}
    seen, lost, repeats, notes = set(), set(), 0, []
    for row in rows:
        model, name = row.get(model_col, ""), row.get(id_col, "")
        if model not in models or not name:
            continue
        if name not in place:
            lost.add(name)
            continue
        if (model, name) in seen:
            repeats += 1
            continue
        seen.add((model, name))
        if answer_col:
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
    return {"ids": list(first), "keys": [row[key_col] for row in first.values()], "answers": answers, "marks": marks,
            "show": show, "text": [[row.get(column, "") for column in show] for row in first.values()], "notes": notes,
            "other": []}


def read_mark(value, column):
    text = clean(value)
    if text in YES or text in NO:
        return int(text in YES)
    if text:
        fail(f"The {column} column has {value!r}. Marks have to be 0 or 1, true or false, or pass or fail.")
    return None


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
    id_col, key_col, show = questions(rows, args, set(named), args.items or args.file)
    kept = [(number, row) for number, row in enumerate(rows, 1) if row.get(key_col, "")]
    if len(kept) < len(rows):
        left = len(rows) - len(kept)
        notes.append(f"{count(left, 'row')} had no key and {'was' if left == 1 else 'were'} left out.")
    keys = [clean(row[key_col]) for _, row in kept]
    models, other = named, []
    if not named:
        for column in columns_of(rows):
            if column in (id_col, key_col, *split_names(args.show)):
                continue
            pairs = [(clean(row.get(column, "")), key) for (_, row), key in zip(kept, keys) if row.get(column, "")]
            # A model's column gives the key's answer on many rows. A topic or a word count doesn't
            if pairs and sum(answer == key for answer, key in pairs) >= len(pairs) / 4:
                models.append(column)
            elif column not in show:
                other.append(column)
        show = [column for column in show if column not in models]
    raw = {model: [row.get(model, "") for _, row in kept] for model in models}
    filled = {clean(value) for values in raw.values() for value in values if value}
    if filled and filled <= YES | NO and not set(keys) <= YES | NO:      # pass or fail, not what the model answered
        answers, marks = {}, {model: [read_mark(value, model) for value in raw[model]] for model in models}
    else:
        answers, marks = raw, {}
    ids, seen = [], {}
    for number, row in kept:
        name = (row.get(id_col, "") if id_col else "") or f"row {number}"
        seen[name] = seen.get(name, 0) + 1
        ids.append(name if seen[name] == 1 else f"{name} (row {number})")
    if len(ids) - len(seen) > len(ids) / 10:
        fail(f"{len(ids) - len(seen):,} of the {len(ids):,} rows repeat an id. If each row is one model's answer, name "
             "the column with the model's name with --model. If they are different questions, give each its own id.")
    return {"ids": ids, "keys": [row[key_col] for _, row in kept], "answers": answers, "marks": marks, "show": show,
            "text": [[row.get(column, "") for column in show] for _, row in kept], "notes": notes, "other": other}


# Choosing what to check

def group_of(data):
    """Which part each question belongs to, by how many models were marked wrong on it."""
    models, parts = data["models"], []
    for i in range(len(data["ids"])):
        wrong = sum(1 - data["marks"][model][i] for model in models)
        if len(models) < 2:
            parts.append(0 if wrong or not models else 1)
        else:
            parts.append(0 if wrong > len(models) / 2 else 1 if wrong else 2)
    return parts


def share_out(sizes, rates, checks):
    """Splits the checks over the groups so that the estimate comes out as sharp as it can (Neyman allocation)."""
    checks = min(checks, sum(sizes))
    pull = [size * math.sqrt(rate * (1 - rate)) for size, rate in zip(sizes, rates)]
    take = [min(FLOOR, size) for size in sizes]
    if sum(take) > checks:
        take = [min(1, size) for size in sizes]
    while sum(take) < checks:
        # One at a time, to the group where another check helps most
        room = [h for h in range(len(sizes)) if take[h] < sizes[h]]
        take[max(room, key=lambda h: pull[h] / math.sqrt(take[h] * (take[h] + 1)))] += 1
    return take


def plan(args):
    if args.checks < MIN_CHECKS:
        fail(f"{args.checks} checks can't say much about a key. Use at least {MIN_CHECKS}, and 100 or more for a "
             "useful range.")
    data = load(args)
    if not data["show"]:
        others = [name for name in columns_of(read_rows(args.items or args.file)) if name not in data["models"]]
        fail("Name the columns that whoever checks needs to see, such as the question, with --show. Leave out the key "
             f"and anything that explains it. The columns are: {', '.join(others)}.")
    names = GROUPS[min(len(data["models"]), 2)]
    parts = group_of(data)
    sizes = [parts.count(h) for h in range(len(names))]
    list_path = os.path.join(args.dir, "checklist.csv")
    listed, filled, seed, pairs = [], {}, args.seed, {}
    if not os.path.exists(os.path.join(args.dir, "plan.json")):
        for name in ("checklist.csv", "settle.csv", "wrong_keys.csv"):
            if os.path.exists(os.path.join(args.dir, name)):
                fail(f"{args.dir} already has a {name} of its own. Name an empty or a new folder with --dir.")
    else:
        old = read_state(args.dir)
        if any(old[name] != data[name] for name in ("ids", "keys", "answers", "marks")):
            fail(f"{args.dir} already holds a check of another file or of other models. Give this one a folder of its "
                 "own with --dir.")
        if len(old["list"]) >= min(args.checks, len(parts)):
            fail(f"{args.dir} already has {count(len(old['list']), 'question')} to check. Ask for more with --checks, "
                 "or start again in another folder.")
        listed, seed, pairs = old["list"], old["seed"], old["pairs"]
        filled = {clean(row.get("n", "")): (row.get("right_answer", ""), row.get("note", ""))
                  for row in read_rows(list_path)}
    # Every group has one random order. A bigger check goes further down the same order, so it builds on the first one
    dice, done, new = random.Random(seed), set(listed), []
    for h, n in enumerate(share_out(sizes, [rate for _, rate in names], args.checks)):
        members = [i for i, part in enumerate(parts) if part == h]
        dice.shuffle(members)
        new += [i for i in members[:n] if i not in done]
    random.Random(f"{seed}-{len(listed)}").shuffle(new)
    listed = listed + new
    os.makedirs(args.dir, exist_ok=True)
    rows = [[number, data["ids"][i], *data["text"][i], *filled.get(str(number), ("", ""))]
            for number, i in enumerate(listed, 1)]
    write_rows(list_path, ["n", "id", *data["show"], "right_answer", "note"], rows)
    state = {"about": "Holds the key. Keep it away from whoever fills in the checklist.",
             "file": os.path.basename(args.file), "seed": seed, "group": parts, "list": listed, "pairs": pairs}
    state.update({name: data[name] for name in ("models", "show", "notes", "ids", "keys", "answers", "marks")})
    write_state(args.dir, state)
    print_plan(data, names, sizes, [sum(parts[i] == h for i in listed) for h in range(len(names))], len(new), args.dir)


def print_plan(data, names, sizes, take, new, folder):
    total, checks, models = sum(sizes), sum(take), data["models"]
    print(f"{count(total, 'question')}, {count(len(models), 'model') if models else 'no model answers'}. The checklist "
          f"shows: {', '.join(data['show'])}.")
    if models:
        marks = [f"{model} {pct(sum(data['marks'][model]) / total)}" for model in models]
        print(f"Marked against the key: {', '.join(marks)}.")
    if data["other"]:
        print(f"Not used: {', '.join(data['other'])}. If a model's answers or marks are in there, name the models with "
              "--models.")
    for note in data["notes"]:
        print(note)
    print()
    if models:
        print("| Questions where | In the file | To check |\n| --- | --- | --- |")
        for (name, _), size, n in zip(names, sizes, take):
            print(f"| {name} | {size:,} | {n:,} |")
    else:
        print(f"{checks:,} of the {total:,} questions, picked at random.")
    rates = [rate for _, rate in names]
    options = sorted({n for n in (50, 100, 150, 200, 300, 500) if n < total} | {checks})
    print("\nHow far off the highest score could still be, for a typical key:\n")
    print("| Checks | Points either way |\n| --- | --- |")
    for n in options:
        print(f"| {n:,} | {margin(sizes, rates, share_out(sizes, rates, n)):.1f} |")
    print()
    labels = sorted({key.strip() for key in data["keys"]}, key=str.lower)
    if len(labels) <= 12 and len(labels) < total / 5:
        print(f"Answers the key uses: {', '.join(labels)}.")
    path = os.path.join(folder, "checklist.csv")
    if new < checks:
        print(f"Added {count(new, 'question')} at the end of {path}. The answers already in it were kept.")
    else:
        print(f"Wrote {path}, with the key left out. Fill in right_answer for each question, or write unclear when "
              "there is no single right answer.")
    print(f"{os.path.join(folder, 'plan.json')} holds the key, so whoever checks shouldn't open it.")


def write_state(folder, state):
    with open(os.path.join(folder, "plan.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(state, ensure_ascii=False) + "\n")


def read_state(folder):
    path = os.path.join(folder, "plan.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        fail(f"There is no {path}. Run plan first, or point --dir at the folder it wrote.")
    except json.JSONDecodeError:
        fail(f"{path} is damaged. Run plan again in a new folder.")


# The second look

def read_checklist(state, folder):
    """The answers filled in so far, by their number on the list, and how many are still blank."""
    path = os.path.join(folder, "checklist.csv")
    given, strange = {}, 0
    for row in read_rows(path):
        if "n" not in row or "right_answer" not in row:
            fail(f"{path} needs its columns n and right_answer. Keep them as plan wrote them.")
        number = clean(row["n"])
        if not number:
            continue
        if not number.isdecimal() or not 1 <= int(number) <= len(state["list"]) or int(number) in given:
            fail(f"{path} has a row numbered {row['n']!r}, which plan didn't write or which is there twice.")
        given[int(number)] = row["right_answer"]
        strange += clean(row.get("id", "")) != clean(state["ids"][state["list"][int(number) - 1]])
    if strange > len(given) / 10:
        fail(f"The ids in {path} aren't the ones plan picked. The file may belong to another check.")
    given = {number: answer for number, answer in given.items() if answer}
    return given, len(state["list"]) - len(given)


def is_unclear(state, answer):
    word = str(answer).strip().lower()
    # A key can use one of these words as a label of its own. Then it's an answer like any other
    return word in UNCLEAR and all(clean(key) != word for key in state["keys"])


def key_of(state, number):
    return state["keys"][state["list"][number - 1]]


def differences(state, given):
    """The questions where whoever checked gave another answer than the key."""
    return [number for number, answer in sorted(given.items())
            if not is_unclear(state, answer) and clean(answer) != clean(key_of(state, number))]


def settle(args):
    state = read_state(args.dir)
    given, blank = read_checklist(state, args.dir)
    if not given:
        fail(f"No right_answer is filled in yet in {os.path.join(args.dir, 'checklist.csv')}.")
    path = os.path.join(args.dir, "settle.csv")
    before = {}                               # second looks given in an earlier round
    if os.path.exists(path):
        before = {clean(row.get("n", "")): [row.get(name, "") for name in ("right", "right_answer", "note")]
                  for row in read_rows(path)}
    shown = {clean(row["n"]): row for row in read_rows(os.path.join(args.dir, "checklist.csv"))}
    rows, left, pairs = [], 0, {}
    for number in differences(state, given):
        name, pair = str(number), [key_of(state, number), given[number]]
        if random.Random(f"{state['seed']}-second-look-{number}").random() < 0.5:
            pair.reverse()                    # so that the file doesn't say which one is the key's
        pairs[name] = pair
        look = before.get(name) if list(map(clean, state["pairs"].get(name, []))) == list(map(clean, pair)) else None
        left += not (look and look[0])
        text = [shown[name].get(column, "") for column in state["show"]]
        rows.append([number, state["ids"][state["list"][number - 1]], *text, *pair, *(look or ["", "", ""])])
    print(f"{count(len(given), 'question')} checked, {blank:,} still blank. The answer differs from the key on "
          f"{len(rows):,}.")
    if not rows:
        print("Nothing needs a second look. Go on to the report.")
        return
    if len(rows) > max(10, len(given) / 2):
        print("That is more than half. Check that the answers are written the way the key writes them, such as letters "
              "or full text.")
    write_state(args.dir, {**state, "pairs": pairs})
    write_rows(path, ["n", "id", *state["show"], "answer_x", "answer_y", "right", "right_answer", "note"], rows)
    print(f"Wrote {path}. One of the two answers is the key's, and the file doesn't say which. For each question write "
          "under right: x or y for the right one, same if they mean the same thing, both if two different answers are "
          "right, neither, or unclear. After neither, give the right answer under right_answer.")
    if left < len(rows):
        print(f"{count(len(rows) - left, 'question')} already had a second look. {left:,} still "
              f"{'needs' if left == 1 else 'need'} one.")


def outcomes(state, folder, given):
    """What the check says about each question (ok, wrong, same, both or open), and its set of right answers."""
    differ, looks = differences(state, given), {}
    path = os.path.join(folder, "settle.csv")
    if differ and os.path.exists(path):
        for row in read_rows(path):
            pair = state["pairs"].get(clean(row.get("n", "")))
            number = int(clean(row["n"])) if pair else 0
            # A look counts only while the checklist still has the answer it was about
            if number in differ and clean(given[number]) in map(clean, pair):
                looks[number] = (row.get("right", ""), *pair, row.get("right_answer", ""))
    result, tally = {}, dict.fromkeys(["wrong", "ok", "same", "both", "open", "unsettled"], 0)
    for number, answer in given.items():
        key = clean(key_of(state, number))
        if is_unclear(state, answer):
            result[number] = ("open", set(), "")
            continue
        if number not in differ:
            result[number] = ("ok", {key}, "")
            continue
        verdict, x, y, third = looks.get(number, ("", "", "", ""))
        word = clean(verdict).removeprefix("answer ")
        if not word:
            kind, right = "unsettled", answer
        elif word in ("same", "both"):
            kind, right = word, ""
        elif word in UNCLEAR:
            kind, right = "open", ""
        else:                                 # x, y, neither, or the answer itself
            right = {"x": x, "y": y, "neither": third}.get(word, verdict)
            kind = "ok" if right and clean(right) == key else "wrong"
        tally[kind] += 1
        rights = {clean(x), clean(y)} if kind in ("same", "both") else {clean(right)} if right else set()
        result[number] = ("wrong" if kind == "unsettled" else kind, rights, right)
    return result, tally


# The sums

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


@lru_cache(maxsize=None)
def jeffreys(hits, n):
    """A 95% range for a share, from hits in n. It behaves well when hits are rare."""
    limits = []
    for tail, edge in ((0.025, hits <= 0), (0.975, hits >= n)):
        low, high = 0.0, 1.0
        for _ in range(0 if edge else 60):
            middle = (low + high) / 2
            if beta_share(hits + 0.5, n - hits + 0.5, middle) < tail:
                low = middle
            else:
                high = middle
        limits.append(float(tail > 0.5) if edge else (low + high) / 2)
    return tuple(limits)


def part_range(hits, n, size, least=0.0, most=1.0):
    """A share in a group of known size, with its range. The more of the group was checked, the narrower."""
    seen = hits / n
    low, high = jeffreys(round(hits, 6), n)
    shrink = math.sqrt(max(0.0, 1 - n / size))
    low, high = max(seen - shrink * (seen - low), least), min(seen + shrink * (high - seen), most)
    return seen, min(low, seen), max(high, seen)


def add_up(cells):
    """Adds up weighted shares. The distances to their limits combine as the root of the sum of squares."""
    middle = sum(weight * seen for weight, (seen, _, _) in cells)
    down = sum((weight * (seen - low if weight > 0 else high - seen)) ** 2 for weight, (seen, low, high) in cells)
    up = sum((weight * (high - seen if weight > 0 else seen - low)) ** 2 for weight, (seen, low, high) in cells)
    return middle, math.sqrt(down), math.sqrt(up)


def margin(sizes, rates, take):
    """Half the width of the range for the highest score, in points, when the groups' keys are wrong at these rates."""
    _, down, up = add_up([(size / sum(sizes), part_range(rate * n, n, size))
                          for size, rate, n in zip(sizes, rates, take) if size])
    return 100 * (down + up) / 2


def wilson(share, n):
    middle = (share + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z / (1 + Z * Z / n) * math.sqrt(share * (1 - share) / n + Z * Z / (4 * n * n))
    return max(0.0, middle - half), min(1.0, middle + half)


class Audit:
    """The checked questions, group by group, and what they say about the whole file."""

    def __init__(self, state, result):
        self.marks, self.total = state["marks"], len(state["ids"])
        self.names = GROUPS[min(len(state["models"]), 2)]
        self.members = [[] for _ in self.names]
        for i, part in enumerate(state["group"]):
            self.members[part].append(i)
        self.sizes = [len(members) for members in self.members]
        self.checked = [[] for _ in self.names]           # (question, what the check said, its right answers)
        for number, (kind, rights, _) in sorted(result.items()):
            i = state["list"][number - 1]
            self.checked[state["group"][i]].append((i, kind, rights))
        self.said = {model: [clean(answer) for answer in answers] for model, answers in state["answers"].items()}

    def share(self, kind="wrong"):
        """The share of the whole file that is of one kind: middle, distance down, distance up, and each group."""
        cells, groups = [], []
        for size, checked in zip(self.sizes, self.checked):
            n, hits = len(checked), sum(found == kind for _, found, _ in checked)
            groups.append((n, hits, 0, 0, 0))
            if size:
                seen, low, high = part_range(hits, n, size, hits / size, (size - n + hits) / size)
                groups[-1] = (n, hits, size * seen, size * low, size * high)
                cells.append((size / self.total, (seen, low, high)))
        return *add_up(cells), groups

    def shift(self, change, can_rise, can_fall):
        """The average over the whole file of a change that is zero wherever the key is right.

        can_rise and can_fall say for any question whether the change could be positive or negative there at all.
        """
        cells = []
        for size, members, checked in zip(self.sizes, self.members, self.checked):
            values = [change(*found) for found in checked]
            for sign, possible in ((1, can_rise), (-1, can_fall)):
                room = sum(map(possible, members)) / size if size else 0
                if not room:
                    continue
                part = [max(sign * value, 0) for value in values]
                step = sum(value * value for value in part) / sum(part) if any(part) else 1       # the size of one hit
                cells.append((sign * step * size / self.total,
                              part_range(sum(part) / step, len(part), size, most=room)))
        return add_up(cells)

    def change(self, model, i, kind, rights):
        """What a right key would do to a model's mark on one question: +1, 0 or -1."""
        mark, hit = self.marks[model][i], self.said[model][i] in rights
        if kind == "wrong":
            return hit - mark
        return max(hit, mark) - mark if kind in ("same", "both") else 0

    def score(self, model):
        """As marked, and on a right key with its range, which covers the small check and the number of questions."""
        marks = self.marks[model]
        marked = sum(marks) / self.total
        move, down, up = self.shift(lambda *found: self.change(model, *found),
                                    lambda i: not marks[i], lambda i: marks[i])
        true = min(max(marked + move, 0.0), 1.0)
        low, high = wilson(true, self.total)
        return marked, true, max(0.0, true - math.hypot(true - low, down)), min(1.0, true + math.hypot(high - true, up))

    def gap(self, a, b):
        """One model's lead over another as marked and on a right key, each with its range.

        The last number is the chance that it would still be too close to call with every key checked.
        """
        ours, theirs = self.marks[a], self.marks[b]
        gaps = [x - y for x, y in zip(ours, theirs)]
        marked = sum(gaps) / self.total
        spread = sum(gap * gap for gap in gaps) / self.total
        side = Z * math.sqrt(max(spread - marked ** 2, 0) / self.total)
        differ = [x != y or gap for x, y, gap in zip(self.said[a], self.said[b], gaps)]

        def change(*found):
            return self.change(a, *found) - self.change(b, *found)

        # A right key can lift a over b only where they answered differently and a wasn't the one marked right
        move, down, up = self.shift(change, lambda i: differ[i] and ours[i] <= theirs[i],
                                    lambda i: differ[i] and ours[i] >= theirs[i])
        true = marked + move
        # How much the true gap varies from question to question, estimated from the check like the gap itself
        for size, checked in zip(self.sizes, self.checked):
            if size:
                more = sum((gaps[found[0]] + change(*found)) ** 2 - gaps[found[0]] ** 2 for found in checked)
                spread += size / self.total * more / len(checked)
        wide = Z * math.sqrt(max(spread - true ** 2, 0) / self.total)      # all that is left when every key is checked
        blur = NormalDist(true, (down + up) / 2 / Z or 1e-9)               # where a full check could put the gap
        return ((marked, marked - side, marked + side),
                (true, true - math.hypot(wide, down), true + math.hypot(wide, up)), blur.cdf(wide) - blur.cdf(-wide))


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share):
    return f"{100 * share:.1f}%"


def points(share):
    text = f"{100 * share:+.1f}"
    return "0.0" if text in ("+0.0", "-0.0") else text


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def whole(middle, low, high):
    middle, low, high = round(middle), round(low), round(high)
    return f"{middle:,}" if low == high else f"{middle:,} ({low:,} to {high:,})"


def report(args):
    state = read_state(args.dir)
    given, blank = read_checklist(state, args.dir)
    parts, listed = state["group"], state["list"]
    for h in set(parts):
        have = sum(parts[listed[number - 1]] == h for number in given)
        if have < min(MIN_PER_GROUP, sum(parts[i] == h for i in listed)) or len(given) < min(MIN_CHECKS, len(listed)):
            fail(f"{len(given):,} of the {len(listed):,} questions on the checklist have an answer, which is too few "
                 "to say anything. Fill in more rows, from the top. They are in random order, so the first ones are a "
                 "fair sample.")
    result, tally = outcomes(state, args.dir, given)
    if tally["unsettled"] and not args.no_second_look:
        fail(f"{count(tally['unsettled'], 'question')} still {'needs' if tally['unsettled'] == 1 else 'need'} a second "
             f"look. Run settle, then fill in right in {os.path.join(args.dir, 'settle.csv')}. Without it every slip "
             "of whoever checked counts as a wrong key. --no-second-look skips this, for answers that can't be slips, "
             "such as ones worked out by code.")
    audit = Audit(state, result)
    share, down, up, groups = audit.share()
    found, n, total = sum(group[1] for group in groups), len(given), audit.total
    low, high = max(share - down, found / total), min(share + up, (total - n + found) / total)
    print("# Key ceiling\n")
    if n == total:
        print(f"**{count(found, 'key')} of the {total:,} {'is' if found == 1 else 'are'} wrong ({pct(share)}). A model "
              f"that gets every question right would be marked at {pct(1 - share)}.**\n")
    elif not found:
        print(f"**No wrong key turned up in {count(n, 'check')}. Up to {pct(high)} of the keys could still be wrong, "
              f"so a model that gets every question right would be marked at {pct(1 - high)} or higher.**\n")
    else:
        print(f"**About {pct(share)} of the keys are wrong ({pct(low)} to {pct(high)}). A model that gets every "
              f"question right would be marked at about {pct(1 - share)} ({pct(1 - high)} to {pct(1 - low)}), not "
              "100%.**\n")
    print_check(state, audit, given, blank, tally, result)
    if state["models"]:
        print_groups(audit, groups, share, low, high)
        if not state["answers"]:
            print("## The scores on a right key\n\nThe file has the models' marks but not their answers, so it can't "
                  "say who would gain from a right key.\n")
        elif found or tally["same"] or tally["both"]:
            print_scores(state, audit, 1 - low)
    print_next(state, audit, groups, share, given, result, args.dir)


def print_check(state, audit, given, blank, tally, result):
    differ = sum(tally.values())
    text = f"{len(given):,} of the {audit.total:,} questions in {state['file']} were rechecked. "
    text += f"The answer differed from the key on {differ:,}." if differ else "The answer was the key's every time."
    if differ > tally["unsettled"]:
        ends = [f"the key was wrong on {tally['wrong']:,}"]
        ends += [f"right on {tally['ok']:,}"] if tally["ok"] else []
        ends += [f"{tally['same']:,} said the same thing in other words"] if tally["same"] else []
        ends += [f"{tally['both']:,} had two right answers"] if tally["both"] else []
        ends += [f"{tally['open']:,} had no clear right answer"] if tally["open"] else []
        text += f" On the second look {listing(ends)}."
    print(text)
    if tally["ok"]:
        first = {**result, **{number: ("wrong", set(), "") for number in differences(state, given)}}
        print(f"Without the second look all {differ:,} would have counted as wrong keys, and the highest score would "
              f"have come out at {pct(1 - Audit(state, first).share()[0])}.")
    notes = list(state["notes"])
    if tally["unsettled"]:
        notes.append(f"{count(tally['unsettled'], 'difference')} had no second look and "
                     f"{'counts as a wrong key' if tally['unsettled'] == 1 else 'count as wrong keys'}. If any of them "
                     "is a slip of whoever checked, the key is better than this says.")
    opened = sum(kind == "open" for kind, _, _ in result.values())
    if opened:
        notes.append(f"About {pct(audit.share('open')[0])} of the questions have no clear right answer ({opened:,} "
                     "found). They don't count as wrong keys, but even a perfect model would lose some of them.")
    if tally["both"]:
        notes.append(f"About {pct(audit.share('both')[0])} have a second right answer that the key marks wrong "
                     f"({tally['both']:,} found).")
    if blank:
        notes.append(f"{count(blank, 'question')} on the checklist {'has' if blank == 1 else 'have'} no answer. If "
                     f"{'it was' if blank == 1 else 'they were'} skipped for being hard, the key is probably worse "
                     "than this.")
    print("".join(f"\n- {note}" for note in notes) + "\n" if notes else "")


def print_groups(audit, groups, share, low, high):
    print("## Where the wrong keys are\n")
    print("| Questions where | In the file | Checked | Wrong keys found | Wrong keys in the file, estimated |")
    print("| --- | --- | --- | --- | --- |")
    total = audit.total
    for (name, _), size, (n, hits, *estimate) in zip(audit.names, audit.sizes, groups):
        if size:
            print(f"| {name} | {size:,} | {n:,} | {hits:,} | {whole(*estimate)} |")
    print(f"| all | {total:,} | {sum(group[0] for group in groups):,} | {sum(group[1] for group in groups):,} | "
          f"{whole(share * total, low * total, high * total)} |\n")
    hidden = round(groups[-1][2])
    if hidden:
        who = "every model matches" if len(audit.names) > 2 else "the model matches"
        print(f"About {hidden:,} of the {round(share * total):,} are where {who} the key. Going through the questions "
              "that were marked wrong would never reach them.\n")


def print_scores(state, audit, top):
    scores = {model: audit.score(model) for model in state["models"]}
    ranked = sorted(scores, key=lambda model: -scores[model][1])
    wrong = [i for checked in audit.checked for i, kind, _ in checked if kind == "wrong"]
    print("## The scores on a right key\n")
    print("| Model | As marked | On a right key | Marked right on a wrong key |\n| --- | --- | --- | --- |")
    for model in ranked:
        marked, true, least, most = scores[model]
        print(f"| {model} | {pct(marked)} | {pct(true)} ({pct(least)} to {pct(most)}) | "
              f"{sum(state['marks'][model][i] for i in wrong):,} of {len(wrong):,} |")
    print("\nThe ranges allow for the small check and for the number of questions in the file.")
    keys = [clean(key) for key in state["keys"]]
    accepted = [said == key for model in ranked for said, key, mark
                in zip(audit.said[model], keys, state["marks"][model]) if mark]
    if accepted.count(False) > len(accepted) / 20:
        print("The marks accept answers that are worded differently from the key. The right answers were compared as "
              "text, so a model that found one in other words gets no credit for it here.")
    for model in ranked:
        if scores[model][0] > top:
            print(f"{model} is marked above the highest score this key allows. That takes giving the key's wrong "
                  "answers, so look into whether it has seen this test.")
    print()
    if len(ranked) < 2:
        return
    pairs = combinations(ranked, 2) if len(ranked) <= 4 else ((ranked[0], other) for other in ranked[1:])
    print("## Which gaps hold\n")
    if len(ranked) > 4:
        print(f"{ranked[0]} has the best score on a right key. This is its lead over each of the others.\n")
    print("| Models | Gap as marked | Gap on a right key | Reading |\n| --- | --- | --- | --- |")
    few, soon = [], []
    for a, b in pairs:
        (marked, marked_low, marked_high), (true, low, high), stuck = audit.gap(a, b)
        if low > 0 or high < 0:
            reading = f"{a if true > 0 else b} is ahead"
            reading += ", the other way round from the marks" if true * marked < 0 else ""
        else:
            reading = "too close to call"
            reading += ", though it looked clear as marked" if marked_low > 0 or marked_high < 0 else ""
            (few if stuck > 2 / 3 else soon).append(f"{a} against {b}")
        print(f"| {a} against {b} | {points(marked)} | {points(true)} ({points(low)} to {points(high)}) | {reading} |")
    print("\nGaps are in points. One is too close to call when its range on a right key includes zero.")
    if few:
        print(f"Even with every key checked, {audit.total:,} questions are probably too few to settle {listing(few)}.")
    if soon:
        print(f"More checks could settle {listing(soon)}.")
    print()


def print_next(state, audit, groups, share, given, result, folder):
    total, checks = audit.total, len(given)
    print("## Next\n")
    rows = [[state["ids"][state["list"][number - 1]], key_of(state, number), right]
            for number, (kind, _, right) in sorted(result.items()) if kind == "wrong"]
    if rows:
        path = os.path.join(folder, "wrong_keys.csv")
        write_rows(path, ["id", "key", "right_answer"], rows)
        after, about = 1 - max(share - len(rows) / total, 0), "" if checks == total else "about "
        print(f"- Fix the {count(len(rows), 'key')} listed in {path} and mark the models again. The highest score "
              f"would go from {about}{pct(1 - share)} to {about}{pct(after)}.")
    if checks == total:
        print("- Every question was checked, so there is nothing left to sample.")
        return
    left = [(middle - hits, size - n, name) for (n, hits, middle, _, _), size, (name, _)
            in zip(groups, audit.sizes, audit.names) if size > n and middle - hits >= 0.5]
    if left and state["models"]:
        most, unread, name = max(left, key=lambda part: part[0] / part[1])
        print(f"- About {round(sum(part[0] for part in left)):,} wrong keys are probably left. They are thickest where "
              f"{name}: about {round(most):,} in the {unread:,} questions of that kind nobody has checked.")
    rates = [(hits + 0.5) / (n + 1) for n, hits, *_ in groups]
    more = min(2 * checks, total)
    now = margin(audit.sizes, rates, [group[0] for group in groups])
    then = margin(audit.sizes, rates, share_out(audit.sizes, [rate for _, rate in audit.names], more))
    print(f"- The highest score is known to about {now:.1f} points either way. {more:,} checks instead of {checks:,} "
          f"would make that about {then:.1f}. To add them, run plan again on the same folder with --checks {more}. It "
          "keeps the answers already given.")


def main():
    parser = argparse.ArgumentParser(description="How wrong is an answer key, and what is the highest score it allows?")
    steps = parser.add_subparsers(dest="step", required=True)
    first = steps.add_parser("plan", help="pick the questions to recheck")
    first.add_argument("file", help="results, or just the questions with their key. CSV or JSON lines")
    first.add_argument("--items", help="a separate file with the question and its key for each id")
    first.add_argument("--checks", type=int, default=CHECKS, help=f"how many questions to recheck (default {CHECKS})")
    first.add_argument("--show", help="the columns that whoever checks may see, separated by commas")
    first.add_argument("--models", help="which models to use, or the columns with their answers, separated by commas")
    first.add_argument("--id", help="the column with the question's id")
    first.add_argument("--key", help="the column with the answer key")
    first.add_argument("--model", help="the column with the model's name, when each row is one model's answer")
    first.add_argument("--answer", help="the column with the model's answer, in the same layout")
    first.add_argument("--mark", help="the column with pass or fail, in the same layout")
    first.add_argument("--seed", type=int, default=7, help="another number picks another random sample (default 7)")
    second = steps.add_parser("settle", help="list the questions where the check and the key differ")
    third = steps.add_parser("report", help="print the highest score and what a right key does to the models' scores")
    third.add_argument("--no-second-look", action="store_true", help="take the checklist's answers as right")
    for step in (first, second, third):
        step.add_argument("--dir", default="check", help="the folder with the checklist (default check)")
    args = parser.parse_args()
    {"plan": plan, "settle": settle, "report": report}[args.step](args)


if __name__ == "__main__":
    main()
