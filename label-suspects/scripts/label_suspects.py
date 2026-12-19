#!/usr/bin/env python3
"""Label suspects: which eval items probably have a wrong answer key?

usage:
    python label_suspects.py --table results.csv --items items.csv
    python label_suspects.py model_a.csv model_b.csv model_c.csv --items items.csv

Give the graded results of several different models on the same eval items: one row per item per model,
with pass or fail (0/1, true/false, pass/fail) and, if you have it, the answer each model gave. The items
file is optional and holds the answer key and the question for each item. Files can be CSV or JSON lines.

The script looks for the marks a wrong key leaves in the results:
    most models agree on an answer that is not the key
    models that do better on the rest of the eval do worse on this item
    no model passes the item
    the same answer was graded pass for one model and fail for another
and lists the items to review, most suspicious first. It never decides that a key is wrong. That takes
reading the item.

Standard library only. The approach follows "Fantastic Bugs and Where to Find Them in AI Benchmarks"
(NeurIPS 2025, arXiv:2511.16842), which flags items from response patterns and then has an LLM review them.
"""
import argparse
import csv
import io
import json
import math
import os
import re
import statistics
import sys

TRUE_WORDS = {"true", "t", "pass", "passed", "yes", "y", "correct"}
FALSE_WORDS = {"false", "f", "fail", "failed", "no", "n", "incorrect"}
EMPTY = {"", "na", "n/a", "nan", "null", "none", "-"}
ID_NAMES = {"id", "item", "item_id", "question_id", "task_id", "case_id", "example_id", "sample_id"}
MODEL_NAMES = {"model", "model_name", "model_id", "system", "llm", "agent", "submission"}
SCORE_NAMES = {"correct", "is_correct", "score", "pass", "passed", "acc", "accuracy", "result"}
ANSWER_NAMES = {"answer", "prediction", "pred", "predicted", "response", "output", "choice",
                "extracted_answer", "model_answer", "parsed_answer"}
KEY_NAMES = {"key", "answer_key", "reference", "gold", "target", "correct_answer", "expected", "ground_truth"}
QUESTION_NAMES = {"question", "prompt", "problem", "text", "input"}
MAJORITY = 0.5          # share of all models giving the same other answer that counts as most models
STRONG_MAJORITY = 0.75
SOME_REVERSAL = -0.1    # an item-rest correlation at or below this: stronger models fail it more
CLEAR_REVERSAL = -0.5   # at or below this, clearly so
MIN_SIDE = 2            # the correlation is read only when at least this many models pass and fail
FEW_MODELS = 5
BANDS = ("Review first", "Review", "Worth a look")


def stop(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def parse_score(value):
    """(True, number) for a score, (True, None) for an empty cell, (False, None) for anything else."""
    if isinstance(value, bool):
        return True, float(value)
    if isinstance(value, (int, float)):
        return (True, None) if math.isnan(value) else (True, float(value))
    text = str(value if value is not None else "").strip().lower()
    if text in EMPTY:
        return True, None
    if text in TRUE_WORDS:
        return True, 1.0
    if text in FALSE_WORDS:
        return True, 0.0
    try:
        return True, float(text)
    except ValueError:
        return False, None


def read_rows(path):
    """The rows of a CSV, JSON lines or JSON array file, as a list of dicts."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as error:
        stop(f"Cannot read {path}: {error.strerror}.")
    if path.lower().endswith((".jsonl", ".json")):
        if text.lstrip().startswith("["):
            rows = json.loads(text)
        else:
            rows = []
            for number, line in enumerate(text.splitlines(), 1):
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        stop(f"{path}, line {number}: not valid JSON. Give one JSON object per line.")
        if not all(isinstance(row, dict) for row in rows):
            stop(f"{path}: every line must be a JSON object such as {{\"id\": \"q1\", \"correct\": 1}}.")
        return rows
    first_line = text.split("\n", 1)[0]
    delimiter = max(",;\t|", key=first_line.count)      # the separator used most in the header line
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def columns_of(rows):
    seen = []
    for row in rows:
        seen += [c for c in row if c not in seen]
    return seen


def text_of(value):
    return str(value if value is not None else "").strip()


def named(columns, names, taken=()):
    return next((c for c in columns if c.strip().lower() in names and c not in taken), None)


def check_columns(columns, path, *pairs):
    for name, flag in pairs:
        if name and name not in columns:
            stop(f"{path} has no column {name!r} (given with {flag}). Columns: {', '.join(columns)}")


def normalize(answer):
    """Compare answers without case, outer spaces, brackets, quotes or a final full stop."""
    text = re.sub(r"\s+", " ", text_of(answer).lower())
    return text.strip(" ()[]{}\"'").rstrip(".").strip()


class Results:
    """Pass or fail, and the answer if given, for every model on every item."""

    def __init__(self):
        self.graded = {}          # model -> {item id -> (passed, answer)}
        self.order = {}           # item ids in the order they were first seen
        self.skipped = 0          # rows with no id, model or score
        self.has_answers = False
        self.columns = {}         # what was read from where, for the report

    def add(self, model, item, raw_score, answer, where, threshold):
        ok, score = parse_score(raw_score)
        if not ok:
            stop(f"{where}: {raw_score!r} for item {item or '(no id)'} and model {model!r} is not a score. "
                 "Scores are 0/1, true/false, pass/fail or numbers with --threshold.")
        if not item or not model or score is None:
            self.skipped += 1
            return
        if threshold is not None:
            score = float(score >= threshold)
        elif score not in (0.0, 1.0):
            stop(f"{where}: item {item!r} has the score {raw_score!r}, which is not pass or fail. For graded "
                 "scores, say which count as a pass with --threshold (for example --threshold 0.5).")
        graded = self.graded.setdefault(model, {})
        if item in graded:
            stop(f"{where}: item {item!r} appears more than once for model {model!r}. Give one graded "
                 "result per item per model.")
        answer = text_of(answer) if answer is not None else None
        graded[item] = (score == 1.0, answer or None)
        self.has_answers |= bool(answer)
        self.order.setdefault(item, None)


def pick_columns(rows, columns, path, args, taken):
    """The id, score and answer columns of a results file."""
    ident = args.id or named(columns, ID_NAMES, taken) or next(c for c in columns if c not in taken)
    taken = taken + (ident,)
    answer = args.answer or named(columns, ANSWER_NAMES, taken)
    taken = taken + ((answer,) if answer else ())
    score = args.score or named(columns, SCORE_NAMES, taken)
    if not score:
        options = [c for c in columns if c not in taken and all(parse_score(r.get(c))[0] for r in rows)
                   and any(parse_score(r.get(c))[1] is not None for r in rows)]
        if len(options) != 1:
            found = f"several columns that could be scores ({', '.join(options)})" if options else "no column of scores"
            stop(f"{path} has {found}. Name the pass/fail column with --score. Columns: {', '.join(columns)}")
        score = options[0]
    return ident, score, answer


def read_results(args):
    results = Results()
    if args.table:
        rows = read_rows(args.table)
        if not rows:
            stop(f"{args.table} has no rows.")
        columns = columns_of(rows)
        check_columns(columns, args.table, (args.id, "--id"), (args.score, "--score"),
                      (args.answer, "--answer"), (args.model_col, "--model-col"))
        model_col = args.model_col or named(columns, MODEL_NAMES)
        if not model_col:
            stop(f"{args.table}: no column says which model a row belongs to. Name it with --model-col. "
                 f"Columns: {', '.join(columns)}")
        ident, score, answer = pick_columns(rows, columns, args.table, args, (model_col,))
        for row in rows:
            results.add(text_of(row.get(model_col)), text_of(row.get(ident)), row.get(score),
                        row.get(answer) if answer else None, args.table, args.threshold)
        results.columns = {"source": f"`{args.table}`", "id": ident, "model": model_col, "score": score,
                           "answer": answer}
        return results

    stems = [os.path.splitext(os.path.basename(p))[0] for p in args.files]
    names = stems if len(set(stems)) == len(stems) else list(args.files)
    if len(set(names)) < len(names):
        stop("The same file is given more than once.")
    for path, model in zip(args.files, names):
        rows = read_rows(path)
        if not rows:
            stop(f"{path} has no rows.")
        columns = columns_of(rows)
        check_columns(columns, path, (args.id, "--id"), (args.score, "--score"), (args.answer, "--answer"))
        ident, score, answer = pick_columns(rows, columns, path, args, ())
        results.graded.setdefault(model, {})
        for row in rows:
            results.add(model, text_of(row.get(ident)), row.get(score), row.get(answer) if answer else None,
                        path, args.threshold)
        results.columns = {"source": f"{len(args.files)} files, one per model", "id": ident, "model": None,
                           "score": score, "answer": answer}
    return results


def read_items(path, args):
    """The key and question for each item, plus any other columns (such as the text of options A to D)."""
    rows = read_rows(path)
    if not rows:
        stop(f"{path} has no rows.")
    columns = columns_of(rows)
    check_columns(columns, path, (args.key, "--key"), (args.question, "--question"))
    ident = named(columns, ID_NAMES) or columns[0]
    key = args.key or named(columns, KEY_NAMES, (ident,))
    question = args.question or named(columns, QUESTION_NAMES, (ident, key))
    items = {}
    for row in rows:
        item = text_of(row.get(ident))
        if item:
            items[item] = row
    return items, key, question


def correlation(xs, ys):
    """Pearson correlation, or None when either list does not vary."""
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    return sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else None


def analyse(results, models, items, key_of):
    totals = {m: sum(results.graded[m][i][0] for i in items) for m in models}
    out = []
    for item in items:
        passed = [results.graded[m][item][0] for m in models]
        passes, count = sum(passed), len(models)
        rest = [totals[m] - p for m, p in zip(models, passed)]
        r = correlation([float(p) for p in passed], rest) if min(passes, count - passes) >= MIN_SIDE else None

        groups = {}       # normalized answer -> shown form, passes, fails
        for m, p in zip(models, passed):
            answer = results.graded[m][item][1]
            if answer:
                g = groups.setdefault(normalize(answer), {"shown": answer, "pass": 0, "fail": 0})
                g["pass" if p else "fail"] += 1
        key = key_of(item)
        key_forms = {a for a, g in groups.items() if g["pass"]} | ({normalize(key)} if key else set())
        others = [(g["fail"], a) for a, g in groups.items() if a and a not in key_forms]
        top = max(others, key=lambda pair: pair[0], default=None)
        share = top[0] / count if top else 0.0
        mixed = [g["shown"] for a, g in groups.items() if g["fail"] and (g["pass"] or (key and a == normalize(key)))]

        why = []
        if share >= MAJORITY:
            why.append(f"{top[0]} of {count} models give another answer")
        reversed_ = r is not None and r <= SOME_REVERSAL
        majority, strong = share >= MAJORITY, share >= STRONG_MAJORITY
        if reversed_:
            why.append(f"stronger models fail it more (r = {r:.2f})")
        elif majority and r is not None and r > 0:
            why.append(f"but stronger models pass it more (r = {r:.2f})")
        if passes == 0:
            why.append("no model passes it")
        if mixed:
            why.append(f"the answer {mixed[0]} was graded both pass and fail" if groups[normalize(mixed[0])]["pass"]
                       else f"the answer {mixed[0]} matches the key but was graded fail")
        if mixed or (majority and reversed_) or (strong and (r is None or r <= 0)):
            band = BANDS[0]
        elif (majority and r is None) or strong or (r is not None and r <= CLEAR_REVERSAL):
            band = BANDS[1]
        elif reversed_ or passes == 0 or (majority and r is not None and r <= 0):
            band = BANDS[2]
        else:
            band = None
        out.append({"id": item, "band": band, "why": why, "passes": passes, "models": count, "r": r,
                    "key": key or " / ".join(groups[a]["shown"] for a in sorted(key_forms) if a in groups) or None,
                    "other": groups[top[1]]["shown"] if top else None, "other_count": top[0] if top else 0,
                    "share": share})
    order = {b: n for n, b in enumerate(BANDS)}
    flagged = sorted((x for x in out if x["band"]), key=lambda x: (order[x["band"]], -x["share"],
                     x["r"] if x["r"] is not None else 0.0))
    return totals, out, flagged


def report(results, models, items, dropped, totals, flagged, item_rows, key_col, question_col, items_path,
           fixes, rescored):
    n, count = len(items), len(models)

    def shown(answer, item):
        """An answer, with its option text from the items file when the answer is an option letter."""
        row = item_rows.get(item, {})
        text = next((text_of(v) for c, v in row.items() if c.strip().lower() == normalize(answer)
                     and len(normalize(answer)) <= 3), "") if answer else ""
        return f"{answer} ({text})" if text else (answer or "unknown")

    def ids(values, limit=10):
        return ", ".join(values[:limit]) + (f", and {len(values) - limit} more" if len(values) > limit else "")

    c = results.columns
    source = [f"Results: {count} models ({', '.join(models)}) on {n} items, from {c['source']}."]
    source.append(f"Answers: column `{c['answer']}`." if c["answer"] and results.has_answers
                  else "Answers: not given, so only the pass/fail pattern was used.")
    if items_path:
        source.append(f"Key{' and questions' if question_col else ''}: `{items_path}`.")
    out = ["# Label suspects report", "", " ".join(source), ""]

    first = [x["id"] for x in flagged if x["band"] == BANDS[0]]
    out += ["## Verdict", ""]
    if not flagged:
        out += ["**No item shows the marks of a wrong key.** That does not prove the keys are right: an error that "
                "fools every model the same way leaves no trace in the results.", ""]
    else:
        lead = f"**{len(flagged)} of {n} items are worth a second look.**"
        if first:
            lead += f" Review these {len(first)} first: {', '.join(first)}."
        out += [lead + " These are leads, not verdicts. Models can share a mistake, so each flag needs the item "
                "read before a key is changed.", ""]

    for band in BANDS:
        rows = [x for x in flagged if x["band"] == band]
        if not rows:
            continue
        out += [f"## {band}", "", "| Item | Key | Most common other answer | Models passing | Why |",
                "| --- | --- | --- | --- | --- |"]
        for x in rows:
            other = f"{shown(x['other'], x['id'])}, {x['other_count']} of {count}" if x["other"] else "none"
            out.append(f"| {x['id']} | {shown(x['key'], x['id'])} | {other} | {x['passes']} of {count} | "
                       f"{'; '.join(x['why'])} |")
        if question_col:
            out += [""] + [f"- {x['id']}: {text_of(item_rows.get(x['id'], {}).get(question_col))}" for x in rows
                           if text_of(item_rows.get(x["id"], {}).get(question_col))]
        out.append("")

    out += ["## Models", "", "| Model | Items passed | Pass rate |", "| --- | --- | --- |"]
    out += [f"| {m} | {totals[m]} of {n} | {totals[m] / n * 100:.1f}% |"
            for m in sorted(models, key=lambda m: -totals[m])]
    out.append("")

    if fixes:
        out += ["## With the proposed keys", "",
                f"Regraded {', '.join(f'{i} = {a}' for i, a in fixes.items())} by comparing each model's answer with "
                "the proposed key. Every other item keeps its grade.", "",
                "| Model | Items passed now | With the proposed keys | Change |", "| --- | --- | --- | --- |"]
        out += [f"| {m} | {totals[m]} of {n} | {rescored[m]} of {n} | {rescored[m] - totals[m]:+d} |"
                for m in sorted(models, key=lambda m: (-rescored[m], -totals[m]))]
        out.append("")

    care = []
    if count < FEW_MODELS:
        care.append(f"Only {count} models. With fewer than {FEW_MODELS}, a majority is two or three models and "
                    "the correlation is rough.")
    if not results.has_answers:
        care.append("Without the models' answers, the two strongest marks (most models agreeing on another answer, "
                    "and one answer graded both ways) can't be seen.")
    if dropped:
        care.append(f"{len(dropped)} items were not scored for every model and were left out: {ids(dropped)}.")
    if results.skipped:
        care.append(f"{results.skipped} rows had no id, model or score and were skipped.")
    no_key = [x["id"] for x in flagged if not x["key"]]
    if no_key:
        care.append(f"No key is known for {ids(no_key)}: no model passed and no items file gave one.")
    if care:
        out += ["## Read with care", ""] + [f"- {line}" for line in care] + [""]

    out += ["## How this was computed", "",
            f"- Items were lined up by id (`{c['id']}`). Only items scored for every model are used.",
            "- Answers were compared ignoring case, spaces, brackets, quotes and a final full stop. An answer that "
            "passed for any model counts as the key, as does the key in the items file.",
            "- \"Stronger models fail it more\" uses the correlation r between passing this item and the number of "
            "other items each model passed. Below zero, the models that do better elsewhere do worse here. It counts "
            f"at {SOME_REVERSAL} or lower, and only when at least {MIN_SIDE} models pass and {MIN_SIDE} fail.",
            "- Review first: an answer graded both ways; half or more of the models agreeing on another answer while "
            f"stronger models fail it more; or {STRONG_MAJORITY:.0%} or more agreeing on another answer while stronger "
            "models do no better on it. Review: half or more agreeing on another answer when r can't be read, "
            f"{STRONG_MAJORITY:.0%} or more agreeing on another answer, or r of {CLEAR_REVERSAL} or lower. Worth a "
            f"look: r of {SOME_REVERSAL} or lower, no model passing, or half or more agreeing on another answer while "
            "r is zero or below.",
            "- An item where half the models agree on another answer but the stronger models pass it is left out "
            f"unless {STRONG_MAJORITY:.0%} or more agree. That pattern usually means a hard item with a tempting wrong "
            "option, not a wrong key."]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="List eval items whose answer key is probably wrong.")
    ap.add_argument("files", nargs="*", help="one graded results file per model (CSV or JSON lines)")
    ap.add_argument("--table", help="one file with the results of every model, a row per item per model")
    ap.add_argument("--model-col", help="with --table: the column naming the model")
    ap.add_argument("--items", help="items file with the key, and the question if you have it")
    ap.add_argument("--id", help="id column of the results (default: a column named id, else the first column)")
    ap.add_argument("--score", help="pass/fail column (default: correct, score, passed and similar names)")
    ap.add_argument("--answer", help="column with each model's answer (default: answer, prediction and similar)")
    ap.add_argument("--key", help="key column of the items file (default: key, reference, gold and similar)")
    ap.add_argument("--question", help="question column of the items file (default: question, prompt and similar)")
    ap.add_argument("--threshold", type=float, help="count a numeric score as a pass when it is this or more")
    ap.add_argument("--rescore", action="append", default=[], metavar="ITEM=ANSWER",
                    help="regrade an item against a proposed key and show new model scores (repeat for several)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown report")
    args = ap.parse_args()

    if args.table and args.files:
        stop("Give either one file per model, or one table with --table, not both.")
    if not args.table and not args.files:
        stop("Give one graded results file per model, or one table with --table.")
    if args.model_col and not args.table:
        stop("--model-col goes with --table.")
    results = read_results(args)
    models = sorted(results.graded)
    if len(models) < 3:
        stop(f"Found {len(models)} model(s) ({', '.join(models) or 'none'}). Spotting a wrong key needs the "
             "results of at least 3 different models on the same items; 5 or more is better.")
    present = list(results.order)
    items = [i for i in present if all(i in results.graded[m] for m in models)]
    dropped = [i for i in present if i not in set(items)]
    if not items:
        stop("No item was scored for every model. Check that the models were run on the same items and that "
             "--id names the right column.")

    item_rows, key_col, question_col = ({}, None, None)
    if args.items:
        item_rows, key_col, question_col = read_items(args.items, args)

    def key_of(item):
        return text_of(item_rows.get(item, {}).get(key_col)) or None if key_col else None

    totals, details, flagged = analyse(results, models, items, key_of)

    fixes = {}            # item -> proposed key, from --rescore
    for pair in args.rescore:
        item, sep, answer = (part.strip() for part in pair.partition("="))
        if not sep or not item or not answer:
            stop(f"--rescore takes ITEM=ANSWER, such as q04=C. Got {pair!r}.")
        if item not in set(items):
            stop(f"--rescore: {item!r} is not one of the items every model was scored on.")
        fixes[item] = answer
    if fixes and not results.has_answers:
        stop("--rescore needs the models' answers, to grade them against the proposed key.")
    rescored = {}
    for m in models:
        rescored[m] = totals[m]
        for item, answer in fixes.items():
            passed, given = results.graded[m][item]
            rescored[m] += int(bool(given) and normalize(given) == normalize(answer)) - int(passed)

    if args.json:
        print(json.dumps({"models": models, "items": len(items), "totals": totals, "dropped": dropped,
                          "skipped": results.skipped, "flagged": flagged, "all_items": details,
                          "proposed_keys": fixes, "rescored": rescored if fixes else None}, indent=1))
    else:
        print(report(results, models, items, dropped, totals, flagged, item_rows, key_col, question_col,
                     args.items, fixes, rescored), end="")


if __name__ == "__main__":
    main()
