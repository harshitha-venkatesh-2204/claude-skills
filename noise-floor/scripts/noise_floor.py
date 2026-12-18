#!/usr/bin/env python3
"""Noise floor: how much does an eval score move when nothing changes?

usage:
    python noise_floor.py run1.csv run2.csv run3.csv
    python noise_floor.py --table results.csv --run-col run
    python noise_floor.py --table results.csv --run-cols run_1,run_2,run_3

Give two or more reruns of the same eval: same items, same model, prompt and grader. Each run scores
each item once: 0/1, true/false, pass/fail, or any number. Files can be CSV or JSON lines.

The script lines the runs up by item id and reports:
    the score of each run and how far apart the runs are
    the gap that reruns alone can open between two runs, with 1 to 10 runs averaged per side
    the items that changed, and how often two runs disagree on an item
    pass@k and pass^k for pass/fail scores
    whether one run is unlike the others, from a test that shuffles each item's scores across runs
    how much of the spread between items is stable (ICC), and the most that extra runs per item
    can narrow the interval around the overall score

Standard library only. The variance ceiling follows Zhou et al. (2026), "How Much Can Repeated Running
Buy?", arXiv:2606.00920. pass^k comes from tau-bench (Yao et al., 2024), arXiv:2406.12045.
"""
import argparse
import collections
import csv
import io
import itertools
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
RUN_NAMES = {"run", "run_id", "run_name", "trial", "repeat", "repetition", "rep", "epoch", "seed",
             "attempt", "rerun", "replicate", "iteration"}
Z = 1.96                        # two-sided 95%
FEW = 30                        # below this many items every number is rough
SIDES = (1, 2, 3, 5, 10)        # runs averaged per side in the gap table
SHUFFLE_BUDGET = 5_000_000      # item shuffles the run test may spend on scores that are not pass/fail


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
            stop(f"{path}: every line must be a JSON object such as {{\"id\": \"q1\", \"score\": 1}}.")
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


def is_score_column(rows, column):
    """True when every filled cell of the column reads as a score and at least one cell is filled."""
    filled = 0
    for row in rows:
        ok, value = parse_score(row.get(column))
        if not ok:
            return False
        filled += value is not None
    return filled > 0


def check_columns(columns, path, *named):
    for name, flag in named:
        if name and name not in columns:
            stop(f"{path} has no column {name!r} (given with {flag}). Columns: {', '.join(columns)}")


def pick_id(columns, given, taken=()):
    """The id column: the one given, else one with a usual id name, else the first column left."""
    if given:
        return given
    rest = [c for c in columns if c not in taken]
    return next((c for c in rest if c.strip().lower() in ID_NAMES), rest[0] if rest else None)


def pick_score(rows, columns, path, given, taken):
    """The score column: the one given, else one called score, else the only column left,
    else the only column that reads as scores."""
    if given:
        return given
    rest = [c for c in columns if c not in taken]
    named = [c for c in rest if c.strip().lower() == "score"]
    options = named or (rest if len(rest) == 1 else [c for c in rest if is_score_column(rows, c)])
    if len(options) != 1:
        found = f"several columns that could be scores ({', '.join(options)})" if options else "no column of scores"
        stop(f"{path} has {found}. Name the score column with --score. Columns: {', '.join(columns)}")
    return options[0]


class Runs:
    """The scores of every run, item by item, as they are read in."""

    def __init__(self):
        self.scores = {}          # run name -> {item id -> score}
        self.order = {}           # item ids in the order they were first seen
        self.skipped = 0          # rows or cells with no id or no score
        self.id_col = None
        self.source = ""

    def add(self, run, item, raw, where):
        ok, score = parse_score(raw)
        if not ok:
            stop(f"{where}: {raw!r} for item {item or '(no id)'} in run {run!r} is not a score. "
                 "Scores are numbers, 0/1, true/false or pass/fail.")
        if not item or score is None:
            self.skipped += 1
            return
        scores = self.scores.setdefault(run, {})
        if item in scores:
            stop(f"{where}: item {item!r} appears more than once in run {run!r}. Each run should score each "
                 "item once. If the rows are separate attempts, give each attempt its own run.")
        scores[item] = score
        self.order.setdefault(item, None)


def from_files(paths, id_col, score_col):
    """One run per file. The run is named after the file."""
    runs = Runs()
    stems = [os.path.splitext(os.path.basename(p))[0] for p in paths]
    names = stems if len(set(stems)) == len(stems) else list(paths)
    if len(set(names)) < len(names):
        stop("The same file is given more than once.")
    used = []
    for path, name in zip(paths, names):
        rows = read_rows(path)
        if not rows:
            stop(f"{path} has no rows.")
        columns = columns_of(rows)
        check_columns(columns, path, (id_col, "--id"), (score_col, "--score"))
        runs.id_col = pick_id(columns, id_col)
        score = pick_score(rows, columns, path, score_col, (runs.id_col,))
        runs.scores.setdefault(name, {})
        for row in rows:
            runs.add(name, text_of(row.get(runs.id_col)), row.get(score), path)
        if not runs.scores[name]:
            stop(f"{path}: no row has both an id and a score in column {score!r}.")
        used.append(f"`{path}` (column `{score}`)")
    runs.source = f"{len(paths)} files: " + ", ".join(used) + "."
    return runs


def from_table(path, id_col, score_col, run_col, run_cols):
    """One table: a row per item per run with a run column (long), or a column per run (wide)."""
    rows = read_rows(path)
    if not rows:
        stop(f"{path} has no rows.")
    columns = columns_of(rows)
    check_columns(columns, path, (id_col, "--id"), (score_col, "--score"), (run_col, "--run-col"),
                  *((c, "--run-cols") for c in run_cols or []))
    if not run_cols and not run_col:
        run_col = next((c for c in columns if c.strip().lower() in RUN_NAMES and c != id_col), None)
    runs = Runs()

    if run_col:
        runs.id_col = pick_id(columns, id_col, (run_col,))
        score = pick_score(rows, columns, path, score_col, (runs.id_col, run_col))
        for row in rows:
            run = text_of(row.get(run_col))
            if run:
                runs.add(run, text_of(row.get(runs.id_col)), row.get(score), path)
            else:
                runs.skipped += 1
        runs.source = f"`{path}`, one row per item per run: runs from `{run_col}`, scores from `{score}`."
        return runs

    runs.id_col = pick_id(columns, id_col)
    if not run_cols:
        ids = [text_of(row.get(runs.id_col)) for row in rows]
        filled = [i for i in ids if i]
        if len(set(filled)) < len(filled):
            stop(f"{path}: item ids repeat across rows, so this looks like one row per item per run. "
                 f"Name the column that says which run a row belongs to with --run-col. Columns: {', '.join(columns)}")
        run_cols = [c for c in columns if c != runs.id_col and is_score_column(rows, c)]
        if len(run_cols) < 2:
            stop(f"{path}: found {len(run_cols)} column of scores, and a table with one column per run needs at "
                 "least two. Name the run columns with --run-cols, or the run column of a long table with --run-col. "
                 f"Columns: {', '.join(columns)}")
    for column in run_cols:
        runs.scores.setdefault(column, {})
        for row in rows:
            runs.add(column, text_of(row.get(runs.id_col)), row.get(column), path)
    runs.source = f"`{path}`, one column per run: {', '.join(f'`{c}`' for c in run_cols)}."
    return runs


def run_test(matrix, binary, resamples, rng):
    """p-value for "some run is unlike the others": how often shuffling each item's scores across the runs
    spreads the run totals at least as far apart as they are. Returns the p-value and the shuffles used."""
    k = len(matrix[0])
    moving = [row for row in matrix if max(row) != min(row)]
    if not moving:
        return 1.0, 0
    totals = [sum(row[j] for row in moving) for j in range(k)]
    observed = sum(t * t for t in totals) - 1e-9 * max(1.0, sum(t * t for t in totals))
    hits = 0
    if binary:
        # an item that passed c of the k runs puts its c passes on a random set of c runs
        by_count = collections.Counter(int(sum(row)) for row in moving)
        subsets = {c: list(itertools.combinations(range(k), c)) for c in by_count if math.comb(k, c) <= 5000}
        for _ in range(resamples):
            shuffled = [0] * k
            for c, m in by_count.items():
                if c in subsets:
                    for subset, times in collections.Counter(rng.choices(subsets[c], k=m)).items():
                        for j in subset:
                            shuffled[j] += times
                else:
                    for _ in range(m):
                        for j in rng.sample(range(k), c):
                            shuffled[j] += 1
            hits += sum(t * t for t in shuffled) >= observed
    else:
        resamples = min(resamples, max(1000, SHUFFLE_BUDGET // len(moving)))
        rows = [list(row) for row in moving]
        for _ in range(resamples):
            shuffled = [0.0] * k
            for row in rows:
                rng.shuffle(row)
                for j, value in enumerate(row):
                    shuffled[j] += value
            hits += sum(t * t for t in shuffled) >= observed
    return (hits + 1) / (resamples + 1), resamples


def analyse(runs, names, items, binary, resamples, seed):
    k, n = len(names), len(items)
    matrix = [[runs.scores[r][i] for r in names] for i in items]     # a row per item, a value per run
    run_scores = [sum(row[j] for row in matrix) / n for j in range(k)]
    item_means = [sum(row) / k for row in matrix]
    within = [sum((v - m) ** 2 for v in row) / (k - 1) for row, m in zip(matrix, item_means)]
    rerun_var = statistics.fmean(within)            # how much one item's score varies from run to run
    gaps = [run_scores[j] - statistics.fmean(run_scores[:j] + run_scores[j + 1:]) for j in range(k)]
    p, shuffles = run_test(matrix, binary, resamples, random.Random(seed))
    odd = max(range(k), key=lambda j: abs(gaps[j]))

    # one-way intraclass correlation, ICC(1): stable item differences against rerun noise
    grand = statistics.fmean(item_means)
    between = k * sum((m - grand) ** 2 for m in item_means) / (n - 1) if n > 1 else 0.0
    icc = (between - rerun_var) / (between + (k - 1) * rerun_var) if between + (k - 1) * rerun_var > 0 else None

    changed = [i for i, row in zip(items, matrix) if max(row) != min(row)]
    result = {
        "runs": names, "items": n, "binary": binary, "run_scores": dict(zip(names, run_scores)),
        "gaps_to_other_runs": dict(zip(names, gaps)), "mean_score": statistics.fmean(run_scores),
        "spread": max(run_scores) - min(run_scores), "run_sd_observed": statistics.stdev(run_scores),
        "rerun_variance": rerun_var, "run_sd_expected": math.sqrt(rerun_var / n),
        "rerun_gap_95": {r: Z * math.sqrt(2 * rerun_var / (n * r)) for r in SIDES},
        "run_test_p": p, "run_test_shuffles": shuffles, "run_test_requested": resamples,
        "odd_run": names[odd] if p < 0.05 else None,
        "icc": icc, "narrowing_limit": 1 - math.sqrt(icc) if icc is not None and icc > 0 else None,
        "changed": changed, "seed": seed,
    }
    if binary:
        passes = [int(round(sum(row))) for row in matrix]
        groups = collections.defaultdict(list)
        for item, c in zip(items, passes):
            if 0 < c < k:
                groups[c].append(item)
        result.update({
            "pass_counts": {c: groups[c] for c in sorted(groups, reverse=True)},
            "always_pass": passes.count(k), "always_fail": passes.count(0),
            "pair_disagreement": statistics.fmean(c * (k - c) / math.comb(k, 2) for c in passes),
            "pass_at_k": {j: statistics.fmean(1 - math.comb(k - c, j) / math.comb(k, j) for c in passes)
                          for j in range(1, k + 1)},
            "pass_hat_k": {j: statistics.fmean(math.comb(c, j) / math.comb(k, j) for c in passes)
                           for j in range(1, k + 1)},
        })
    else:
        moves = [statistics.fmean(abs(a - b) for a, b in itertools.combinations(row, 2)) for row in matrix]
        widest = sorted((i for i in range(n) if max(matrix[i]) != min(matrix[i])),
                        key=lambda i: (min(matrix[i]) - max(matrix[i]), -moves[i]))
        result.update({
            "pair_move": statistics.fmean(moves),
            "widest": [{"id": items[i], "scores": matrix[i]} for i in widest[:20]],
        })
    return result


def show(value):
    return str(int(value)) if float(value).is_integer() else f"{value:.3g}"


def report(r, runs, dropped, threshold):
    binary, k, n = r["binary"], len(r["runs"]), r["items"]

    def level(x):
        return f"{x * 100:.1f}%" if binary else f"{x:.3f}"

    def gap(x, sign=False):
        text = f"{x * 100:+.1f} points" if binary else f"{x:+.3f}"
        return text if sign else text.lstrip("+-")

    def ids(items, limit=40):
        shown = ", ".join(items[:limit])
        return shown + (f", and {len(items) - limit} more" if len(items) > limit else "")

    noun = "pass rate" if binary else "mean score"
    p = f"p = {r['run_test_p']:.3f}"
    out = ["# Noise floor report", "", f"Runs: {runs.source}", "",
           f"{n} items were scored in {'both runs' if k == 2 else f'all {k} runs'}. Scores are "
           + (f"counted as pass when {show(threshold)} or more." if threshold is not None
              else "pass/fail." if binary else "numbers; gaps are in the same units."), ""]

    warning, lead = [], []
    if r["odd_run"]:
        name, g = r["odd_run"], r["gaps_to_other_runs"][r["odd_run"]]
        if k == 2:
            warning.append(f"**The two runs differ more than item flips alone would produce** ({p}): `{name}` is "
                        f"{gap(g)} {'higher' if g > 0 else 'lower'}. Check what changed between them before trusting "
                        "the numbers below.")
        else:
            warning.append(f"**`{name}` is unlike the other runs.** It sits {gap(g)} {'above' if g > 0 else 'below'} "
                        f"them ({p}), more than reruns of one setup should produce. Check it (errors, timeouts, a "
                        "changed setting) before trusting the numbers below. If it had a fault, run again with "
                        f"`--drop-run {name}`.")
    if r["rerun_variance"] == 0:
        lead.append(f"**No item changed across the {k} runs**, so reruns did not move the {noun} here. Rare flips "
                    f"can still hide: an item that fails 1 run in 10 passes all {k} runs "
                    f"{0.9 ** k * 100:.0f}% of the time.")
    else:
        lead.append(f"**Reruns alone move the {noun} by up to {gap(r['rerun_gap_95'][1])} between two single "
                    "runs** (95% of the time, on these items).")
        changed = len(r["changed"])
        what = "result" if binary else "score"
        if k == 2:
            lead.append(f"{changed} of {n} items ({changed / n * 100:.1f}%) changed {what} between the two runs"
                        + ("." if binary else f", and an item's score moved by {r['pair_move']:.3f} on average."))
        elif binary:
            lead.append(f"{changed} of {n} items changed result at least once across the {k} runs, and two runs "
                        f"disagree on {r['pair_disagreement'] * 100:.1f}% of items on average.")
        else:
            lead.append(f"{changed} of {n} items changed score at least once across the {k} runs, and an item's "
                        f"score moves by {r['pair_move']:.3f} between two runs on average.")
        if not r["odd_run"]:
            lead.append("The two runs differ no more than item flips would produce" if k == 2
                        else "No run stands out from the others")
            lead[-1] += f" ({p})."
    out += ["## Verdict", ""] + [w + "\n" for w in warning] + [" ".join(lead), ""]

    out += ["## Run scores", "", f"| Run | {noun.capitalize()} | Gap to the other runs |", "| --- | --- | --- |"]
    out += [f"| {name} | {level(r['run_scores'][name])} | {gap(r['gaps_to_other_runs'][name], True)} |"
            for name in r["runs"]]
    low, high = min(r["run_scores"].values()), max(r["run_scores"].values())
    out += ["", f"The runs range from {level(low)} to {level(high)} ({gap(r['spread'])}), with a standard deviation "
            f"of {gap(r['run_sd_observed'])}. Item flips alone would give about {gap(r['run_sd_expected'])}."]
    if k > 2 and not r["odd_run"] and r["rerun_variance"] > 0 and r["spread"] > r["rerun_gap_95"][1]:
        out[-1] += (f" That range is wider than the 95% gap of {gap(r['rerun_gap_95'][1])} in the next table. With "
                    f"{math.comb(k, 2)} pairs of runs this can happen by chance, and the run test finds nothing unusual.")
    out.append("")

    if r["rerun_variance"] > 0:
        out += ["## How far reruns alone move the score", "",
                "| Runs averaged per side | Gap reruns alone can open (95%) |", "| --- | --- |"]
        out += [f"| {sides} | {gap(width)} |" for sides, width in r["rerun_gap_95"].items()]
        out += ["", "A difference between two setups smaller than this, with this many runs on each side, can come "
                "from reruns alone, even on the same items. This assumes the other setup is about as noisy as this one.",
                ""]

    if r["changed"]:
        out += ["## Items that changed", ""]
        if binary:
            out += [f"- Passed {c} of {k} runs ({len(group)}): {ids(group)}" for c, group in r["pass_counts"].items()]
            out += ["", f"The other {n - len(r['changed'])} gave the same result in every run: {r['always_pass']} "
                    f"always passed and {r['always_fail']} always failed.", ""]
        else:
            out += ["The items that changed, widest range first:" if len(r["changed"]) <= 20 else
                    f"The 20 that moved most, of the {len(r['changed'])} that changed:", ""]
            out += [f"- {w['id']}: {', '.join(show(v) for v in w['scores'])} "
                    f"(range {show(max(w['scores']) - min(w['scores']))})" for w in r["widest"]]
            out += ["", f"The other {n - len(r['changed'])} gave the same score in every run.", ""]

    if binary:
        out += ["## Consistency across runs", "",
                "| k | pass@k: at least one of k runs passes | pass^k: all k runs pass |", "| --- | --- | --- |"]
        shown = sorted({j for j in (1, 2, 3, 5, 10, k) if j <= k}) if k > 10 else range(1, k + 1)
        out += [f"| {j} | {level(r['pass_at_k'][j])} | {level(r['pass_hat_k'][j])} |" for j in shown]
        out += ["", "pass^k counts an item only when every one of k runs passes it. The gap between the two columns "
                "is the share of items the setup gets right only some of the time.", ""]

    icc = r["icc"]
    if icc is not None and r["rerun_variance"] > 0:
        out += ["## Where the spread comes from", ""]
        if icc > 0:
            out += [f"- Reliability of a single run (ICC): {icc:.2f}. Of the spread between item scores in one run, "
                    f"{icc * 100:.0f}% is a stable difference between items and {(1 - icc) * 100:.0f}% is rerun noise.",
                    f"- Averaging more runs per item can make the interval around the overall score at most "
                    f"{r['narrowing_limit'] * 100:.0f}% narrower than one run does. To narrow it further, add items.", ""]
        else:
            out += ["- Reliability of a single run (ICC): 0. Items differ from each other no more than reruns move them, "
                    "so one run says little about which items are hard. Here, more runs per item do help.", ""]

    care = []
    if dropped:
        care.append(f"{len(dropped)} items were not scored in every run and were left out: {ids(dropped, 10)}.")
    if runs.skipped:
        care.append(f"{runs.skipped} rows or cells had no id, run or score and were skipped.")
    if k == 2:
        care.append("Only 2 runs. Every number rests on one comparison per item; 3 to 5 runs give steadier numbers.")
    if n < FEW:
        care.append(f"Only {n} items. With fewer than {FEW}, treat every number here as rough.")
    if r["run_test_shuffles"] and r["run_test_shuffles"] < r["run_test_requested"]:
        care.append(f"The run test used {r['run_test_shuffles']:,} shuffles to keep the run time short, so its "
                    "p-value is less precise in the third decimal.")
    if care:
        out += ["## Read with care", ""] + [f"- {line}" for line in care] + [""]

    out += ["## How this was computed", "",
            f"- Items were lined up by id (`{runs.id_col}`). Only items scored in every run are used.",
            "- Rerun noise is the variance of each item's scores across the runs, averaged over items. From reruns "
            "alone, one run's score has a standard deviation of the square root of (that variance / items).",
            "- The gap table is 1.96 x the square root of (2 x rerun noise / (items x runs per side)): 95% of the "
            "differences between two equally noisy setups fall inside it when nothing but the reruns differ.",
            f"- The run test shuffled each item's scores across the runs {r['run_test_shuffles']:,} times (seed "
            f"{r['seed']}) and counted how often the run scores spread as far apart as they did."
            if r["run_test_shuffles"] else "- The run test was skipped: no item changed, so there was nothing to shuffle."]
    if binary:
        out.append(f"- pass@k and pass^k use all {k} runs: for an item that passed c times, pass^k is "
                   f"C(c, k) / C({k}, k) and pass@k is 1 - C({k} - c, k) / C({k}, k).")
    out.append("- ICC is the one-way intraclass correlation, ICC(1). The narrowing limit is 1 - the square root of "
               "ICC, from the variance ceiling in Zhou et al. (2026), arXiv:2606.00920.")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Measure how much an eval score moves between reruns of one setup.")
    ap.add_argument("files", nargs="*", help="one results file per run (CSV or JSON lines)")
    ap.add_argument("--table", help="one file holding every run")
    ap.add_argument("--run-col", help="with --table: the column that names the run of each row")
    ap.add_argument("--run-cols", help="with --table: the score columns, one per run, separated by commas")
    ap.add_argument("--id", help="column with the item id (default: a column named id, else the first column)")
    ap.add_argument("--score", help="score column (default: the only column of scores)")
    ap.add_argument("--threshold", type=float, help="count a score as a pass when it is this or more")
    ap.add_argument("--drop-run", action="append", default=[], help="leave a run out (repeat for several)")
    ap.add_argument("--resamples", type=int, default=10000, help="shuffles for the run test (default 10000)")
    ap.add_argument("--seed", type=int, default=2026, help="random seed, so the same files give the same report")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown report")
    args = ap.parse_args()

    if args.table and args.files:
        stop("Give either one file per run, or one table with --table, not both.")
    if args.resamples < 1000:
        stop("Use at least 1000 resamples.")
    run_cols = [c.strip() for c in args.run_cols.split(",") if c.strip()] if args.run_cols else None
    if args.table:
        if args.run_col and run_cols:
            stop("Use --run-col for one row per item per run, or --run-cols for one column per run, not both.")
        runs = from_table(args.table, args.id, args.score, args.run_col, run_cols)
    elif args.files:
        if args.run_col or run_cols:
            stop("--run-col and --run-cols go with --table.")
        runs = from_files(args.files, args.id, args.score)
    else:
        stop("Give one results file per run, or one table with --table.")

    for name in args.drop_run:
        if name not in runs.scores:
            stop(f"No run is called {name!r}. Runs: {', '.join(runs.scores)}")
        del runs.scores[name]
    names = list(runs.scores)
    if len(names) < 2:
        stop(f"Found {len(names)} run ({', '.join(names) or 'none'}). Measuring noise needs at least two runs of the "
             "same setup; three to five give steadier numbers.")
    present = [i for i in runs.order if any(i in runs.scores[r] for r in names)]
    items = [i for i in present if all(i in runs.scores[r] for r in names)]
    dropped = [i for i in present if i not in set(items)]
    if not items:
        stop("No item was scored in every run. Check that the runs use the same ids and that --id names the right "
             "column.")
    if args.threshold is not None:
        for r in names:
            runs.scores[r] = {i: float(v >= args.threshold) for i, v in runs.scores[r].items()}
    binary = all(runs.scores[r][i] in (0.0, 1.0) for r in names for i in items)

    result = analyse(runs, names, items, binary, args.resamples, args.seed)
    result.update({"dropped": dropped, "skipped": runs.skipped, "threshold": args.threshold})
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print(report(result, runs, dropped, args.threshold), end="")


if __name__ == "__main__":
    main()
