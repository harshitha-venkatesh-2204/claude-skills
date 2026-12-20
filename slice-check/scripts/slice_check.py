#!/usr/bin/env python3
"""Slice check: which groups of eval items really fail more often, and which only look that way?

usage:
    python slice_check.py results.csv
    python slice_check.py results.csv --outcome passed --columns topic,language,length

Give one row per eval item, with a pass/fail column and columns that describe the item, such as
topic, language, length or source. The script splits the items by every value of every column and
compares each group's error rate with the rest. Then it shuffles the pass/fail column many times to
see how big the biggest gap gets by chance alone when this many groups are compared at once.

A group holds up when its gap is bigger than the biggest gap chance produced in 95% of the shuffles.
That is a max-statistic permutation test (Westfall and Young, 1993). It answers the problem set out in
"Measurement Under Selection: Decoy-Calibrated Failure Audits for Language Models" (arXiv:2606.09046):
when many groups are compared, the largest gap is partly luck. Standard library only.
"""
import argparse
import bisect
import csv
import io
import json
import math
import os
import random
import statistics
import sys

TRUE_WORDS = {"true", "t", "pass", "passed", "yes", "y", "correct"}
FALSE_WORDS = {"false", "f", "fail", "failed", "no", "n", "incorrect"}
EMPTY = {"", "na", "n/a", "nan", "null", "none", "-"}
ID_NAMES = {"id", "item", "item_id", "question_id", "task_id", "case_id", "example_id", "sample_id"}
PASS_NAMES = {"correct", "is_correct", "passed", "pass", "score", "result", "success", "acc", "accuracy"}
ERROR_NAMES = {"error", "is_error", "errors", "failed", "fail", "failure", "wrong", "incorrect",
               "unsupported", "hallucination", "hallucinated"}
MIN_SIZE = 10           # a group needs at least this many items inside and outside it
MAX_VALUES = 30         # a text column with more distinct values than this is skipped as free text
NUMERIC_BINS = 4        # a numeric column with more than 8 distinct values is split into quarters
WORK_BUDGET = 40_000_000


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
            stop(f"{path}: every line must be a JSON object such as {{\"id\": \"q1\", \"passed\": 1}}.")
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


def number(text):
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def show(x):
    return str(int(x)) if float(x).is_integer() else f"{x:.3g}"


def build_groups(rows, columns, skipped):
    """Every group to test: (column, label, member indexes). Numeric columns are split into quarters."""
    n = len(rows)
    groups = []
    for column in columns:
        values = [text_of(row.get(column)) for row in rows]
        filled = [v for v in values if v.lower() not in EMPTY]
        numbers = [number(v) for v in filled]
        if filled and all(x is not None for x in numbers) and len(set(numbers)) > 2 * NUMERIC_BINS:
            cuts = statistics.quantiles(numbers, n=NUMERIC_BINS, method="inclusive")      # three cut points
            names = [f"lowest quarter (up to {show(cuts[0])})", f"second quarter ({show(cuts[0])} to {show(cuts[1])})",
                     f"third quarter ({show(cuts[1])} to {show(cuts[2])})", f"top quarter (over {show(cuts[2])})"]
            binned = True
            labels = []
            for v in values:
                x = number(v) if v.lower() not in EMPTY else None
                labels.append("(blank)" if x is None else names[sum(x > c for c in cuts)])
        else:
            binned = False
            labels = [v if v.lower() not in EMPTY else "(blank)" for v in values]
            distinct = set(labels)
            if len(distinct) > MAX_VALUES:
                skipped.append(f"`{column}` has {len(distinct)} different values, too many to be groups (free text "
                               "or an id?)")
                continue
        members = {}
        for i, label in enumerate(labels):
            members.setdefault(label, []).append(i)
        if len(members) < 2:
            skipped.append(f"`{column}` has the same value on every item")
            continue
        found = sorted(members.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        if len(found) == 2:              # the two groups mirror each other, so test the smaller one only
            found = [found[1]]
        for label, idx in found:
            if len(idx) < MIN_SIZE or n - len(idx) < MIN_SIZE:
                skipped.append(f"`{column} = {label}` has {len(idx)} items, fewer than {MIN_SIZE} inside or outside")
                continue
            groups.append({"column": column, "value": label, "members": idx, "binned": binned})
    return groups


def check(errors, groups, resamples, seed):
    """Gaps for every group, and how often shuffled outcomes produce a gap as big (alone and as the biggest)."""
    n, total = len(errors), sum(errors)
    p = total / n
    for g in groups:
        k = len(g["members"])
        e_in = sum(errors[i] for i in g["members"])
        g.update({"size": k, "errors": e_in, "rate_in": e_in / k, "rate_out": (total - e_in) / (n - k)})
        g["lift"] = g["rate_in"] - g["rate_out"]
        g["se"] = math.sqrt(p * (1 - p) * (1 / k + 1 / (n - k)))
        g["z"] = g["lift"] / g["se"]

    # each item lists the groups it belongs to; a shuffle picks which items carry the errors
    belongs = [[] for _ in range(n)]
    for j, g in enumerate(groups):
        for i in g["members"]:
            belongs[i].append(j)
    marked, count_errors = (total, True) if total <= n - total else (n - total, False)
    per_shuffle = marked * max(1, len(groups))
    resamples = min(resamples, max(1000, WORK_BUDGET // max(1, per_shuffle)))
    rng = random.Random(seed)
    observed = [abs(g["z"]) - 1e-12 for g in groups]
    alone = [0] * len(groups)
    biggest = []
    for _ in range(resamples):
        counts = [0] * len(groups)
        for i in rng.sample(range(n), marked):
            for j in belongs[i]:
                counts[j] += 1
        top = 0.0
        for j, g in enumerate(groups):
            e_in = counts[j] if count_errors else g["size"] - counts[j]
            z = abs(e_in / g["size"] - (total - e_in) / (n - g["size"])) / g["se"]
            alone[j] += z >= observed[j]
            top = max(top, z)
        biggest.append(top)
    biggest.sort()
    for j, g in enumerate(groups):
        g["p_alone"] = (alone[j] + 1) / (resamples + 1)
        g["p_checked"] = (len(biggest) - bisect.bisect_left(biggest, observed[j]) + 1) / (resamples + 1)
    line = biggest[min(len(biggest) - 1, int(0.95 * len(biggest)))]
    return resamples, line


def report(path, n, total, outcome, ones_are_errors, columns, groups, skipped, resamples, line, seed, requested):
    def pct(x):
        return f"{x * 100:.1f}%"

    def pts(x):
        return f"{x * 100:+.1f} points"

    def pv(x):
        return "<0.001" if x < 0.001 else f"{x:.3f}"

    def name(g):
        return f"{g['column']}: {g['value']}" if g["binned"] else f"{g['column']} = {g['value']}"

    def table(rows):
        out = ["| Group | Items | Errors inside | Errors outside | Gap | p alone | p after the check |",
               "| --- | --- | --- | --- | --- | --- | --- |"]
        out += [f"| {name(g)} | {g['size']} | {pct(g['rate_in'])} | {pct(g['rate_out'])} | {pts(g['lift'])} | "
                f"{pv(g['p_alone'])} | {pv(g['p_checked'])} |" for g in rows]
        return out

    held = sorted((g for g in groups if g["p_checked"] < 0.05), key=lambda g: -abs(g["z"]))
    lucky = sorted((g for g in groups if g["p_checked"] >= 0.05 and g["p_alone"] < 0.05), key=lambda g: -abs(g["z"]))
    rest = sorted((g for g in groups if g["p_alone"] >= 0.05), key=lambda g: -abs(g["lift"]))[:5]
    meaning = "1 means an error" if ones_are_errors else "1 means a pass, so errors are the 0s"
    out = ["# Slice check report", "",
           f"`{path}`: {n} items, {total} errors ({pct(total / n)}). Outcome: column `{outcome}`, where {meaning}. "
           f"Tested {len(groups)} groups from {len(columns)} columns: {', '.join(columns)}.", ""]

    out += ["## Verdict", ""]
    if held:
        parts = [f"the error rate for {name(g)} is {abs(g['lift']) * 100:.1f} points {'higher' if g['lift'] > 0 else 'lower'} "
                 f"than for the rest (p {'= ' + pv(g['p_checked']) if g['p_checked'] >= 0.001 else pv(g['p_checked'])})"
                 for g in held]
        text = "; ".join(parts)
        lead = (f"**{len(held)} of {len(groups)} groups {'holds' if len(held) == 1 else 'hold'} up.** "
                + text[0].upper() + text[1:] + ".")
    else:
        lead = (f"**No group holds up.** None of the {len(groups)} gaps is bigger than the biggest gap chance produced "
                "in 95% of the shuffles.")
    if lucky:
        lead += (f" {len(lucky)} more {'group passes' if len(lucky) == 1 else 'groups pass'} a test on "
                 f"{'its' if len(lucky) == 1 else 'their'} own but not once {len(groups)} groups are compared, so "
                 f"{'it is' if len(lucky) == 1 else 'they are'} not enough to report.")
    out += [lead, ""]

    if held:
        out += ["## Groups that hold up", ""] + table(held) + [""]
    if lucky:
        out += ["## Would pass alone, not after the check", ""] + table(lucky) + [""]
    if rest:
        out += ["## Biggest gaps that chance explains", ""] + table(rest) + [""]

    sizes = sorted(g["size"] for g in groups)
    typical = sizes[len(sizes) // 2] if sizes else 0
    if typical:
        need = line * math.sqrt(total / n * (1 - total / n) * (1 / typical + 1 / (n - typical)))
        out += ["## The chance line", "",
                f"In 95% of {resamples:,} shuffles, the biggest gap among these {len(groups)} groups stayed below "
                f"{line:.2f} standard errors. For a group of {typical} items, the middle size here, that is a gap of "
                f"about {need * 100:.1f} points. Smaller groups need bigger gaps.", ""]

    care = []
    for a in range(len(held)):
        for b in range(a + 1, len(held)):
            x, y = held[a], held[b]
            if x["column"] == y["column"]:
                continue
            shared = len(set(x["members"]) & set(y["members"])) / min(x["size"], y["size"])
            if shared >= 0.5:
                care.append(f"{name(x)} and {name(y)} share {shared:.0%} of the smaller group's items, so one may be "
                            "standing in for the other.")
    if n < 100:
        care.append(f"Only {n} items. With fewer than 100, only large gaps can hold up.")
    care += [line_ + "." for line_ in skipped[:12]]
    if len(skipped) > 12:
        care.append(f"{len(skipped) - 12} more groups or columns were skipped for the same reasons.")
    if resamples < requested:
        care.append(f"The check used {resamples:,} shuffles to keep the run time short, so its p-values are less "
                    "precise in the third decimal.")
    if care:
        out += ["## Read with care", ""] + [f"- {c}" for c in care] + [""]

    out += ["## How this was computed", "",
            "- Each group is one value of one column, compared with all other items. A numeric column with many "
            f"values is split into quarters. A column with two values is tested once, on its smaller group. Groups "
            f"with fewer than {MIN_SIZE} items inside or outside are skipped.",
            "- The gap is the error rate inside the group minus the error rate outside it. To compare groups of "
            "different sizes fairly, each gap is also measured in standard errors.",
            f"- The pass/fail column was shuffled {resamples:,} times (seed {seed}), keeping the groups fixed. \"p alone\" "
            "is how often a shuffle gave this group a gap at least as big. \"p after the check\" is how often the "
            "biggest gap among all groups was at least as big, which allows for comparing many groups at once. A group "
            "holds up when that is below 0.05.",
            "- Holding up means the gap is unlikely to be luck in these results. It doesn't show why, and a new set "
            "of items is the real test."]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Check which groups of eval items really fail more often.")
    ap.add_argument("file", help="results, one row per item (CSV or JSON lines)")
    ap.add_argument("--outcome", help="pass/fail column (default: passed, correct, error and similar names)")
    ap.add_argument("--ones-are-errors", action="store_true", help="1 or true in the outcome column marks an error")
    ap.add_argument("--threshold", type=float, help="count a numeric score as a pass when it is this or more")
    ap.add_argument("--columns", help="columns to group by, separated by commas (default: all others)")
    ap.add_argument("--resamples", type=int, default=5000, help="shuffles (default 5000)")
    ap.add_argument("--seed", type=int, default=2026, help="random seed, so the same file gives the same report")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown report")
    args = ap.parse_args()

    if args.resamples < 1000:
        stop("Use at least 1000 resamples.")
    rows = read_rows(args.file)
    if not rows:
        stop(f"{args.file} has no rows.")
    columns = columns_of(rows)
    outcome = args.outcome
    if outcome and outcome not in columns:
        stop(f"{args.file} has no column {outcome!r}. Columns: {', '.join(columns)}")
    if not outcome:
        named = [c for c in columns if c.strip().lower() in PASS_NAMES | ERROR_NAMES]
        if len(named) != 1:
            found = f"several possible outcome columns ({', '.join(named)})" if named else "no column named like an outcome"
            stop(f"{args.file} has {found}. Name the pass/fail column with --outcome. Columns: {', '.join(columns)}")
        outcome = named[0]
    ones_are_errors = args.ones_are_errors or outcome.strip().lower() in ERROR_NAMES

    errors, kept, blank = [], [], 0
    for number_, row in enumerate(rows, 2):
        ok, value = parse_score(row.get(outcome))
        if not ok:
            stop(f"{args.file}, row {number_}: {row.get(outcome)!r} in `{outcome}` is not pass or fail.")
        if value is None:
            blank += 1
            continue
        if args.threshold is not None:
            value = float(value >= args.threshold)
        elif value not in (0.0, 1.0):
            stop(f"{args.file}, row {number_}: `{outcome}` holds {row.get(outcome)!r}, which is not pass or fail. For "
                 "graded scores, say which count as a pass with --threshold.")
        errors.append(int(value == 1.0) if ones_are_errors else int(value == 0.0))
        kept.append(row)
    n, total = len(errors), sum(errors)
    if n < 2 * MIN_SIZE:
        stop(f"Only {n} items have an outcome. Comparing groups needs at least {2 * MIN_SIZE}.")
    if total in (0, n):
        stop(f"All {n} items {'failed' if total else 'passed'}, so no group can differ from the rest.")

    if args.columns:
        wanted = [c.strip() for c in args.columns.split(",") if c.strip()]
        missing = [c for c in wanted if c not in columns]
        if missing:
            stop(f"No column {', '.join(repr(c) for c in missing)} in {args.file}. Columns: {', '.join(columns)}")
    else:
        wanted = [c for c in columns if c != outcome and c.strip().lower() not in ID_NAMES]
    skipped = [f"{blank} items had no outcome and were left out"] if blank else []
    groups = build_groups(kept, wanted, skipped)
    if not groups:
        stop("No column gave a group to test. " + " ".join(s + "." for s in skipped))
    used = list(dict.fromkeys(g["column"] for g in groups))
    resamples, line = check(errors, groups, args.resamples, args.seed)

    if args.json:
        print(json.dumps({"items": n, "errors": total, "outcome": outcome, "ones_are_errors": ones_are_errors,
                          "resamples": resamples, "chance_line_z": line, "skipped": skipped,
                          "groups": [{k: v for k, v in g.items() if k != "members"} for g in groups]}, indent=1))
    else:
        print(report(args.file, n, total, outcome, ones_are_errors, used, groups, skipped, resamples, line,
                     args.seed, args.resamples), end="")


if __name__ == "__main__":
    main()
