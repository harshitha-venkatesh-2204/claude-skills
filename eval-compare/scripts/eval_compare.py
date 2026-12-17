#!/usr/bin/env python3
"""Eval compare: is the gap between two eval runs real, or within the noise?

usage:
    python eval_compare.py --baseline run_a.csv --candidate run_b.csv
    python eval_compare.py --table results.csv --baseline-col prompt_v1 --candidate-col prompt_v2

Both runs must have scored the same items. Each file has one row per item, or several rows per item
for repeated runs (they are averaged), with an id and a score: 0/1, true/false, pass/fail, or any number.
Files can be CSV or JSON lines.

The script pairs the items by id and reports:
    the two means and the difference
    a 95% paired bootstrap interval for the difference
    a p-value: exact McNemar test for pass/fail scores, sign-flip permutation test otherwise
    which items went from fail to pass and which went the other way
    the smallest gap this eval can reliably detect, and how many items would settle the gap it saw

Standard library only. The approach follows Miller (2024), "Adding Error Bars to Evals", arXiv:2411.00640.
"""
import argparse
import csv
import io
import json
import math
import random
import statistics
import sys

TRUE_WORDS = {"true", "t", "pass", "passed", "yes", "y", "correct"}
FALSE_WORDS = {"false", "f", "fail", "failed", "no", "n", "incorrect"}
EMPTY = {"", "na", "n/a", "nan", "null", "none", "-"}
POWER_Z = 1.96 + 0.84          # a two-sided 5% test that catches a real gap 8 times in 10
FEW = 30                       # below this many items (or groups) every number is rough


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


def is_score_column(rows, column):
    """True when every filled cell of the column reads as a score and at least one cell is filled."""
    filled = 0
    for row in rows:
        ok, value = parse_score(row.get(column))
        if not ok:
            return False
        filled += value is not None
    return filled > 0


def collect(rows, path, id_col, score_col, cluster_col):
    """Mean score per item, the group of each item, the most repeats of any item, and rows skipped."""
    totals, counts, groups, skipped = {}, {}, {}, 0
    for row in rows:
        item = str(row.get(id_col) if row.get(id_col) is not None else "").strip()
        ok, score = parse_score(row.get(score_col))
        if not ok:
            stop(f"{path}: column {score_col!r} holds {row.get(score_col)!r} for item {item or '(no id)'}, "
                 "which is not a score. Scores are numbers, 0/1, true/false or pass/fail.")
        if not item or score is None:
            skipped += 1
            continue
        totals[item] = totals.get(item, 0.0) + score
        counts[item] = counts.get(item, 0) + 1
        if cluster_col:
            groups.setdefault(item, str(row.get(cluster_col) or "").strip() or item)
    if not totals:
        stop(f"{path}: no row has both an id and a score in column {score_col!r}.")
    means = {item: totals[item] / counts[item] for item in totals}
    return {"means": means, "groups": groups, "repeats": max(counts.values()), "skipped": skipped}


def load(path, id_col, score_col, cluster_col):
    """One run from one file: which columns were used, and the per-item means."""
    rows = read_rows(path)
    if not rows:
        stop(f"{path} has no rows.")
    columns = columns_of(rows)
    id_col = id_col or next((c for c in columns if c.strip().lower() == "id"), columns[0])
    for name, flag in ((id_col, "--id"), (score_col, "--score"), (cluster_col, "--cluster")):
        if name and name not in columns:
            stop(f"{path} has no column {name!r} (given with {flag}). Columns: {', '.join(columns)}")
    if not score_col:
        rest = [c for c in columns if c not in (id_col, cluster_col)]
        named = [c for c in rest if c.strip().lower() == "score"]
        # a column called score wins; so does the only column left; otherwise the only column that reads as scores
        options = named or (rest if len(rest) == 1 else [c for c in rest if is_score_column(rows, c)])
        if len(options) != 1:
            found = f"several columns that could be scores ({', '.join(options)})" if options else "no column of scores"
            stop(f"{path} has {found}. Name the score column with --score. Columns: {', '.join(columns)}")
        score_col = options[0]
    return {"path": path, "id": id_col, "score": score_col, **collect(rows, path, id_col, score_col, cluster_col)}


def quantile(sorted_values, q):
    position = q * (len(sorted_values) - 1)
    low, high = math.floor(position), math.ceil(position)
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (position - low)


def bootstrap(units, resamples, rng):
    """95% percentile interval and standard error of the mean difference, resampling whole units."""
    sums = [s for s, _ in units]          # the summed difference of each unit (an item, or a group of items)
    sizes = [c for _, c in units]         # how many items each unit holds
    k = len(units)
    if all(c == 1 for c in sizes):
        stats = [sum(rng.choices(sums, k=k)) / k for _ in range(resamples)]
    else:
        stats = []
        for _ in range(resamples):
            picked = rng.choices(range(k), k=k)
            stats.append(sum(sums[i] for i in picked) / sum(sizes[i] for i in picked))
    stats.sort()
    return quantile(stats, 0.025), quantile(stats, 0.975), statistics.stdev(stats)


def sign_flip_p(units, resamples, rng):
    """Two-sided permutation p-value: how often random swaps of baseline and candidate give a gap this big."""
    sums = [s for s, _ in units]
    observed = abs(sum(sums))
    if observed == 0:
        return 1.0
    hits = sum(abs(sum(s if rng.random() < 0.5 else -s for s in sums)) >= observed - 1e-9
               for _ in range(resamples))
    return (hits + 1) / (resamples + 1)


def mcnemar_exact(fixed, broken):
    """Two-sided exact McNemar p-value from the items that changed in each direction."""
    changed = fixed + broken
    if changed == 0:
        return 1.0
    tail = sum(math.comb(changed, i) for i in range(min(fixed, broken) + 1))
    return min(1.0, 2 * tail / 2 ** changed)


def compare(base, cand, cluster_col, resamples, seed):
    shared = [item for item in base["means"] if item in cand["means"]]
    if not shared:
        stop("The two runs share no item ids, so there is nothing to compare. "
             "Check that both runs use the same ids and that --id names the right column.")
    a = [base["means"][item] for item in shared]
    b = [cand["means"][item] for item in shared]
    diffs = [y - x for x, y in zip(a, b)]
    binary = all(v in (0.0, 1.0) for v in a + b)

    groups = {}
    for item, d in zip(shared, diffs):
        key = base["groups"].get(item, item) if cluster_col else item
        total, size = groups.get(key, (0.0, 0))
        groups[key] = (total + d, size + 1)
    units = list(groups.values())

    rng = random.Random(seed)
    low, high, se = bootstrap(units, resamples, rng)
    fixed = [item for item, x, y in zip(shared, a, b) if x == 0.0 and y == 1.0] if binary else []
    broken = [item for item, x, y in zip(shared, a, b) if x == 1.0 and y == 0.0] if binary else []
    if binary and not cluster_col:
        p, test = mcnemar_exact(len(fixed), len(broken)), "exact McNemar test"
    else:
        p, test = sign_flip_p(units, resamples, rng), "sign-flip permutation test"

    diff = statistics.fmean(diffs)
    if low > 0 and p < 0.05:
        verdict = "ahead"
    elif high < 0 and p < 0.05:
        verdict = "behind"
    elif low <= 0 <= high and p >= 0.05:
        verdict = "no clear difference"
    else:
        verdict = "borderline"
    detectable = POWER_Z * se
    needed = None
    if diff != 0 and se > 0:
        # the standard error shrinks with the square root of the number of units
        needed = math.ceil(len(units) * (POWER_Z * se / abs(diff)) ** 2)
    return {
        "items": len(shared), "units": len(units), "clustered": bool(cluster_col), "binary": binary,
        "baseline_mean": statistics.fmean(a), "candidate_mean": statistics.fmean(b), "difference": diff,
        "interval": [low, high], "standard_error": se, "p_value": p, "test": test, "verdict": verdict,
        "detectable_gap": detectable, "units_needed": needed,
        "fixed": fixed, "broken": broken, "unchanged": len(shared) - len(fixed) - len(broken) if binary else None,
        "only_in_baseline": [i for i in base["means"] if i not in cand["means"]],
        "only_in_candidate": [i for i in cand["means"] if i not in base["means"]],
        "resamples": resamples, "seed": seed,
    }


def report(r, base, cand, cluster_col):
    binary = r["binary"]

    def level(x):
        return f"{x * 100:.1f}%" if binary else f"{x:.3f}"

    def gap(x, sign=True):
        text = f"{x * 100:+.1f} points" if binary else f"{x:+.3f}"
        return text if sign else text.lstrip("+-")

    def span(low, high):
        return f"{low * 100:+.1f} to {high * 100:+.1f} points" if binary else f"{low:+.3f} to {high:+.3f}"

    def ids(items, limit=20):
        shown = ", ".join(items[:limit])
        return shown + (f", and {len(items) - limit} more" if len(items) > limit else "")

    unit = "groups" if r["clustered"] else "items"
    low, high = r["interval"]
    p = f"p = {r['p_value']:.3f}, {r['test']}"
    if base["path"] == cand["path"]:
        source = f"`{base['path']}`, columns `{base['score']}` (baseline) and `{cand['score']}` (candidate)."
    else:
        source = f"baseline `{base['path']}` (column `{base['score']}`), candidate `{cand['path']}` (column `{cand['score']}`)."
    out = ["# Eval comparison", "", f"Runs: {source}", "",
           f"{r['items']} items were scored in both runs. Scores are "
           + ("pass/fail." if binary else "numbers; the difference is in the same units."), "",
           "| | Baseline | Candidate | Difference |", "| --- | --- | --- | --- |",
           f"| {'Pass rate' if binary else 'Mean score'} | {level(r['baseline_mean'])} | {level(r['candidate_mean'])} | {gap(r['difference'])} |",
           f"| 95% interval for the difference | | | {span(low, high)} |", ""]
    if r["verdict"] == "ahead":
        out.append(f"**Verdict: the candidate is ahead.** It scores {gap(r['difference'], False)} higher, "
                   f"and the whole interval is above zero ({p}).")
    elif r["verdict"] == "behind":
        out.append(f"**Verdict: the candidate is behind.** It scores {gap(r['difference'], False)} lower, "
                   f"and the whole interval is below zero ({p}).")
    elif r["verdict"] == "no clear difference":
        out.append("**Verdict: no clear difference.** The interval includes zero, so this eval cannot tell "
                   f"the two runs apart ({p}).")
    else:
        out.append(f"**Verdict: borderline.** The interval runs from {span(low, high)} and the test gives "
                   f"{p}; they do not agree. Treat it as no clear difference until more items are scored.")

    if binary:
        out += ["", "## What changed", "",
                f"- {len(r['fixed'])} items went from fail to pass and {len(r['broken'])} from pass to fail. "
                f"The other {r['unchanged']} gave the same result in both runs."]

    out += ["", "## How big a gap this eval can see", ""]
    if r["standard_error"] == 0:
        out.append("- The two runs gave the same score on every item, so there is no noise to measure.")
    else:
        out.append(f"- On these {r['units']} {unit}, the smallest gap it would catch 8 times in 10 is about "
                   f"{gap(r['detectable_gap'], False)}.")
        if r["units_needed"] and r["verdict"] not in ("ahead", "behind"):
            rounded = math.ceil(r["units_needed"] / 10) * 10
            out.append(f"- To settle a gap of {gap(abs(r['difference']), False)}, it would need about {rounded:,} {unit}"
                       + (" of the same size." if r["clustered"] else "."))

    if binary and (r["fixed"] or r["broken"]):
        out += ["", "## Items that changed", "",
                f"- Fail to pass ({len(r['fixed'])}): {ids(r['fixed']) or 'none'}",
                f"- Pass to fail ({len(r['broken'])}): {ids(r['broken']) or 'none'}"]

    care = []
    if r["only_in_baseline"] or r["only_in_candidate"]:
        care.append(f"{len(r['only_in_baseline'])} items appear only in the baseline and "
                    f"{len(r['only_in_candidate'])} only in the candidate. They were left out: "
                    f"{ids(r['only_in_baseline'] + r['only_in_candidate'], 10)}.")
    skipped = base["skipped"] + (cand["skipped"] if cand is not base else 0)
    if skipped:
        care.append(f"{skipped} rows had no id or no score and were skipped.")
    repeats = max(base["repeats"], cand["repeats"])
    if repeats > 1:
        care.append(f"Some items were scored up to {repeats} times in one run. Repeats were averaged per item "
                    "before comparing, so the scores are treated as numbers, not pass/fail.")
    if r["clustered"]:
        care.append(f"Items were grouped by `{cluster_col}` ({r['units']} groups). The interval and the test "
                    "resample whole groups, which is wider and more honest when items in a group share material.")
    if r["units"] < FEW:
        care.append(f"Only {r['units']} {unit}. With fewer than {FEW}, treat the interval and the p-value as rough.")
    if care:
        out += ["", "## Read with care", ""] + [f"- {line}" for line in care]

    out += ["", "## How this was computed", "",
            f"- Items were paired by id (`{base['id']}`)."
            + (f" Groups came from `{cluster_col}` in the baseline." if r["clustered"] else ""),
            f"- The interval is a paired bootstrap: {r['resamples']:,} resamples of the {unit}, seed {r['seed']}, "
            "2.5th and 97.5th percentiles.",
            (f"- The p-value is an exact McNemar test on the {len(r['fixed']) + len(r['broken'])} items that changed."
             if r["test"].startswith("exact") else
             f"- The p-value is a sign-flip permutation test: {r['resamples']:,} random swaps of baseline and "
             f"candidate within each {'group' if r['clustered'] else 'item'}."),
            "- \"Catch 8 times in 10\" is 2.8 bootstrap standard errors: a two-sided 5% test with 80% power."]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Tell whether the gap between two eval runs on the same items is real.")
    ap.add_argument("--baseline", help="results of the baseline run (CSV or JSON lines)")
    ap.add_argument("--candidate", help="results of the candidate run (CSV or JSON lines)")
    ap.add_argument("--table", help="one file holding both runs, one column each")
    ap.add_argument("--baseline-col", help="with --table: the baseline's score column")
    ap.add_argument("--candidate-col", help="with --table: the candidate's score column")
    ap.add_argument("--id", help="column with the item id (default: a column named id, else the first column)")
    ap.add_argument("--score", help="score column in each file (default: the only column of scores)")
    ap.add_argument("--cluster", help="column that groups related items (several questions on one passage)")
    ap.add_argument("--resamples", type=int, default=10000, help="bootstrap and permutation resamples (default 10000)")
    ap.add_argument("--seed", type=int, default=2026, help="random seed, so the same files give the same report")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown report")
    args = ap.parse_args()

    if args.table:
        if not (args.baseline_col and args.candidate_col) or args.baseline or args.candidate:
            stop("With --table, name the two score columns with --baseline-col and --candidate-col, and leave out "
                 "--baseline and --candidate.")
        base = load(args.table, args.id, args.baseline_col, args.cluster)
        cand = load(args.table, args.id, args.candidate_col, None)
    elif args.baseline and args.candidate:
        base = load(args.baseline, args.id, args.score, args.cluster)
        cand = load(args.candidate, args.id, args.score, None)
    else:
        stop("Give two files with --baseline and --candidate, or one file with --table, --baseline-col and "
             "--candidate-col.")
    if args.resamples < 1000:
        stop("Use at least 1000 resamples.")

    result = compare(base, cand, args.cluster, args.resamples, args.seed)
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print(report(result, base, cand, args.cluster), end="")


if __name__ == "__main__":
    main()
