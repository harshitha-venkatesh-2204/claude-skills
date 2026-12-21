#!/usr/bin/env python3
"""Check an LLM judge for position bias, from pairwise verdicts given in both orders.

Each row of the input is one judgment: the item, the answer shown first, the
answer shown second and the judge's verdict. The script matches every
comparison with its swapped twin and reports:

- how often the winner stayed the same when the order was swapped
- whether the judge leans toward the answer shown first or second
- how much of the flipping plain reruns would give anyway, when some pairs
  were judged twice in the same order
- how far the order moves each win rate

Usage:
    python judge_swap.py verdicts.csv
    python judge_swap.py verdicts.csv --by topic --pairs-out pairs.csv

Python 3 standard library only.
"""

import argparse
import csv
import io
import json
import math
import random
import re
import sys
from operator import itemgetter

ITEM_NAMES = ["item", "item_id", "id", "question_id", "prompt_id", "example_id",
              "sample_id", "case_id", "qid", "uid", "question", "prompt", "instruction"]
FIRST_NAMES = ["first", "shown_first", "first_answer", "first_model", "model_first",
               "model_a", "system_a", "answer_a", "candidate_a", "a", "left",
               "position_1", "slot_1"]
SECOND_NAMES = ["second", "shown_second", "second_answer", "second_model", "model_second",
                "model_b", "system_b", "answer_b", "candidate_b", "b", "right",
                "position_2", "slot_2"]
VERDICT_NAMES = ["winner", "verdict", "choice", "judgment", "judgement", "preference",
                 "preferred", "decision", "result", "label"]
RUN_NAMES = ["run", "repeat", "repetition", "trial", "attempt", "replicate", "rep", "seed"]

FIRST_WORDS = {"a", "1", "1st", "first", "left", "the first", "first answer",
               "first response", "answer a", "response a", "output a", "assistant a",
               "model a", "candidate a", "system a", "position 1", "a is better"}
SECOND_WORDS = {"b", "2", "2nd", "second", "right", "the second", "second answer",
                "second response", "answer b", "response b", "output b", "assistant b",
                "model b", "candidate b", "system b", "position 2", "b is better"}
TIE_WORDS = {"tie", "draw", "equal", "same", "both", "neither", "none", "c", "even",
             "no preference", "both equal", "equally good", "equally bad"}

MIN_PAIRS = 10              # fewer pairs judged in both orders than this, and the check stops
DEFAULT_RESAMPLES = 2000
MIN_RESAMPLES = 500
WORK_BUDGET = 10_000_000    # most draws one bootstrap may make; very large files get fewer resamples

CATEGORIES = [
    ("same", "Same winner both times"),
    ("tie_both", "Tie both times"),
    ("first_both", "Answer shown first won both times"),
    ("second_both", "Answer shown second won both times"),
    ("tie_one", "Tie in one order only"),
]


def fail(message):
    print("judge_swap: " + message, file=sys.stderr)
    sys.exit(2)


def read_rows(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            text = f.read()
    except OSError as error:
        fail(f"Could not open {path}: {error.strerror}.")
    start = text.lstrip()[:1]
    if not start:
        fail("The file is empty.")
    try:
        if start == "[":
            records = json.loads(text)
        elif start == "{":
            records = [json.loads(line) for line in text.splitlines() if line.strip()]
        else:
            try:
                dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            records = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    except json.JSONDecodeError as error:
        fail(f"Could not read the JSON on line {error.lineno}: {error.msg}.")
    rows = []
    for record in records:
        if not isinstance(record, dict):
            fail("Each JSON record must be an object with named fields.")
        row = {}
        for key, value in record.items():
            if key is None:
                continue
            if isinstance(value, float) and value.is_integer():
                value = int(value)          # 1.0 from a JSON file reads as 1
            row[str(key).strip()] = "" if value is None else str(value).strip()
        rows.append(row)
    return rows


def find_column(columns, wanted, names, what, flag, required=True):
    if wanted:
        if wanted in columns:
            return wanted
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    lower = {column.lower(): column for column in columns}
    for name in names:
        if name in lower:
            return lower[name]
    if required:
        fail(f"Could not find the {what} column. Name it with {flag}. "
             f"The columns are: {', '.join(columns)}.")
    return None


def clean(value):
    text = str(value).strip().lower().replace("_", " ")
    text = re.sub(r"[\[\](){}\"'*`]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .:;!")
    return text


def verdict_slot(raw, first, second, zero_is_tie):
    """1 if the answer shown first won, 2 if the second one did, 0 for a tie, None if unreadable."""
    text = clean(raw)
    if text == clean(first):
        return 1
    if text == clean(second):
        return 2
    if text in FIRST_WORDS:
        return 1
    if text in SECOND_WORDS:
        return 2
    if text in TIE_WORDS or (text == "0" and zero_is_tie):
        return 0
    # Comparison styles such as A>B, A>>B, B<A, A=B
    match = re.fullmatch(r"([ab12])\s*(>+|<+|=+)\s*([ab12])", text)
    if match:
        left = 1 if match.group(1) in "a1" else 2
        right = 1 if match.group(3) in "a1" else 2
        if left != right:
            sign = match.group(2)[0]
            if sign == "=":
                return 0
            return left if sign == ">" else right
    return None


def run_key(value, position):
    """Sort key for repeated judgments: the run column when there is one, otherwise file order."""
    if value is None or value == "":
        return (1, 0.0, "", position)
    try:
        return (0, float(value), "", position)
    except ValueError:
        return (0, math.inf, value, position)


def build_groups(rows, cols, zero_is_tie):
    """Group judgments by item and pair of answers, split by which answer was shown first."""
    groups = {}
    skipped = {"no_verdict": 0, "incomplete": 0, "same_answer": 0}
    unreadable = []
    for position, row in enumerate(rows):
        item, first, second = row.get(cols["item"], ""), row.get(cols["first"], ""), row.get(cols["second"], "")
        raw = row.get(cols["verdict"], "")
        if raw == "":
            skipped["no_verdict"] += 1
            continue
        if not (item and first and second):
            skipped["incomplete"] += 1
            continue
        if first == second:
            skipped["same_answer"] += 1
            continue
        for name in (first, second):
            if clean(name) in FIRST_WORDS | SECOND_WORDS | TIE_WORDS:
                fail(f"The answer name {name!r} is also a verdict word, so the verdicts can't be read safely. "
                     "Rename the answers, for example to model-a and model-b.")
        slot = verdict_slot(raw, first, second, zero_is_tie)
        if slot is None:
            if raw not in unreadable:
                unreadable.append(raw)
            continue
        low, high = sorted([first, second])        # the pair's two answers, in a fixed order
        key = (item, low, high)
        group = groups.get(key)
        if group is None:
            group = {"item": item, "P": low, "Q": high, "PQ": [], "QP": [],
                     "by": row.get(cols["by"], "") if cols["by"] else ""}
            groups[key] = group
        winner = {1: first, 2: second, 0: None}[slot]
        outcome = "T" if winner is None else ("P" if winner == low else "Q")
        order = "PQ" if first == low else "QP"     # PQ: the answer named P was shown first
        run_value = row.get(cols["run"]) if cols["run"] else None
        group[order].append((run_key(run_value, position), outcome))
    if unreadable:
        shown = ", ".join(repr(value) for value in unreadable[:5])
        fail(f"Could not read these verdicts: {shown}. Use first, second or tie, "
             "A, B or tie, 1, 2 or tie, or the name of the winning answer.")
    for group in groups.values():
        group["PQ"] = [outcome for _, outcome in sorted(group["PQ"])]
        group["QP"] = [outcome for _, outcome in sorted(group["QP"])]
    return list(groups.values()), skipped


def classify(o_pq, o_qp):
    """What happened between the two orders. o_pq: verdict with P shown first, o_qp: with Q shown first."""
    if o_pq == o_qp:
        return "tie_both" if o_pq == "T" else "same"
    if "T" in (o_pq, o_qp):
        return "tie_one"
    return "first_both" if o_pq == "P" else "second_both"


def points(outcome):
    """P's share of the win in one verdict: a tie counts half."""
    return {"P": 1.0, "T": 0.5, "Q": 0.0}[outcome]


def binom_two_sided(k, n):
    """Exact two-sided p-value for k of n at even odds (sign test, exact McNemar)."""
    if n == 0:
        return 1.0
    tail = min(k, n - k)
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) - n * math.log(2)
            for i in range(tail + 1)]
    top = max(logs)
    return min(1.0, 2 * math.exp(top) * sum(math.exp(value - top) for value in logs))


def bootstrap(values, statistic, resamples, rng):
    """Percentile 95% interval of statistic(sample) over resamples of the list of values."""
    n = len(values)
    reps = max(MIN_RESAMPLES, min(resamples, WORK_BUDGET // max(n, 1)))
    results = []
    for _ in range(reps):
        result = statistic(rng.choices(values, k=n))
        if result is not None:
            results.append(result)
    if not results:
        return None, None, reps
    results.sort()
    low = results[int(0.025 * (len(results) - 1))]
    high = results[int(math.ceil(0.975 * (len(results) - 1)))]
    return low, high, reps


def ratio_of_sums(sample):
    total = sum(map(itemgetter(1), sample))
    return sum(map(itemgetter(0), sample)) / total if total else None


def mean_of(index):
    return lambda sample: sum(map(itemgetter(index), sample)) / len(sample)


def analyse(groups, skipped, resamples, seed):
    rng = random.Random(seed)
    paired = [g for g in groups if g["PQ"] and g["QP"]]
    one_order = len(groups) - len(paired)
    if not paired:
        fail("No pair was judged in both orders. This check needs each comparison judged twice, "
             "once with each answer shown first.")
    if len(paired) < MIN_PAIRS:
        fail(f"Only {len(paired)} pairs were judged in both orders. The check needs at least {MIN_PAIRS}.")

    counts = {key: 0 for key, _ in CATEGORIES}
    per_item = {}            # item -> [verdicts for the answer shown first, verdicts with a winner]
    for g in paired:
        o_pq, o_qp = g["PQ"][0], g["QP"][0]
        g["outcome"] = classify(o_pq, o_qp)
        counts[g["outcome"]] += 1
        first_wins = (o_pq == "P") + (o_qp == "Q")
        decisive = (o_pq != "T") + (o_qp != "T")
        tally = per_item.setdefault(g["item"], [0, 0])
        tally[0] += first_wins
        tally[1] += decisive
    n = len(paired)
    first_total = sum(t[0] for t in per_item.values())
    decisive_total = sum(t[1] for t in per_item.values())
    item_values = [tuple(t) for t in per_item.values()]
    first_share = first_total / decisive_total if decisive_total else None
    share_low, share_high, share_reps = (bootstrap(item_values, ratio_of_sums, resamples, rng)
                                         if decisive_total else (None, None, 0))
    n1, n2 = counts["first_both"], counts["second_both"]
    lean_p = binom_two_sided(n1, n1 + n2)

    # Reruns: the first two judgments of one order, when an order was judged more than once
    reruns = []
    for g in groups:
        for order in ("PQ", "QP"):
            if len(g[order]) >= 2:
                g["rerun_changed"] = g[order][0] != g[order][1]
                g["rerun_order"] = order
                reruns.append(g)
                break
    rerun = None
    if reruns:
        both = [g for g in reruns if g["QP"] and g["PQ"]]
        changed = sum(g["rerun_changed"] for g in reruns)
        # With a lean, rerun noise differs between the two orders, so note when only one order was rerun
        orders = {}
        for g in reruns:
            orders.setdefault((g["P"], g["Q"]), set()).add(g["rerun_order"])
        rerun = {"pairs": len(reruns), "changed": changed, "share": changed / len(reruns),
                 "compared": len(both), "one_order_only": all(len(o) == 1 for o in orders.values())}
        if both:
            swap_only = sum((g["outcome"] != "same" and g["outcome"] != "tie_both") and not g["rerun_changed"]
                            for g in both)
            rerun_only = sum(g["rerun_changed"] and g["outcome"] in ("same", "tie_both") for g in both)
            swap_changed = sum(g["outcome"] not in ("same", "tie_both") for g in both)
            rerun_changed = sum(g["rerun_changed"] for g in both)
            values = [((g["outcome"] not in ("same", "tie_both")) - g["rerun_changed"],) for g in both]
            low, high, reps = bootstrap(values, mean_of(0), resamples, rng)
            rerun.update({
                "swap_changed": swap_changed, "rerun_changed": rerun_changed,
                "swap_share": swap_changed / len(both), "rerun_share": rerun_changed / len(both),
                "gap": (swap_changed - rerun_changed) / len(both), "gap_low": low, "gap_high": high,
                "swap_only": swap_only, "rerun_only": rerun_only,
                "p": binom_two_sided(swap_only, swap_only + rerun_only), "resamples": reps})

    # Effect on each comparison between two answers
    by_pair = {}
    for g in paired:
        by_pair.setdefault((g["P"], g["Q"]), []).append(g)
    comparisons = []
    for (p_name, q_name), members in sorted(by_pair.items()):
        k = len(members)
        p_first = sum(points(g["PQ"][0]) for g in members) / k       # P's win rate when P was shown first
        p_second = sum(points(g["QP"][0]) for g in members) / k      # P's win rate when Q was shown first
        both_rate = (p_first + p_second) / 2
        values = [((points(g["PQ"][0]) + points(g["QP"][0])) / 2,) for g in members]
        low, high, reps = bootstrap(values, mean_of(0), resamples, rng)
        steady = [g for g in members if g["outcome"] in ("same", "tie_both")]
        steady_rate = sum(points(g["PQ"][0]) for g in steady) / len(steady) if steady else None
        # Report the answer that leads over both orders, so the numbers read as its win rate
        if both_rate >= 0.5:
            entry = {"leader": p_name, "other": q_name, "both_orders": both_rate, "low": low, "high": high,
                     "shown_first": p_first, "shown_second": p_second, "steady": steady_rate}
        else:
            entry = {"leader": q_name, "other": p_name, "both_orders": 1 - both_rate,
                     "low": None if high is None else 1 - high, "high": None if low is None else 1 - low,
                     "shown_first": 1 - p_second, "shown_second": 1 - p_first,
                     "steady": None if steady_rate is None else 1 - steady_rate}
        entry.update({"pairs": k, "steady_pairs": len(steady), "resamples": reps})
        comparisons.append(entry)
    for c in comparisons:
        c["order_decides"] = (c["shown_first"] - 0.5) * (c["shown_second"] - 0.5) < 0

    groups_by = None
    if any(g["by"] for g in paired):
        groups_by = {}
        for g in paired:
            entry = groups_by.setdefault(g["by"] or "(blank)", {"pairs": 0, "followed": 0, "first": 0})
            entry["pairs"] += 1
            entry["followed"] += g["outcome"] in ("first_both", "second_both")
            entry["first"] += g["outcome"] == "first_both"

    verdict_count = sum(len(g["PQ"]) + len(g["QP"]) for g in groups)
    tie_count = sum((g["PQ"][0] == "T") + (g["QP"][0] == "T") for g in paired)
    # Judgments of a pair beyond the first of each order and one rerun are not used
    unused = sum(len(g["PQ"]) + len(g["QP"]) - 2 - ("rerun_changed" in g) for g in paired)
    return {
        "judgments": verdict_count, "pairs": n, "one_order": one_order, "skipped": skipped,
        "counts": counts, "first_share": first_share, "share_low": share_low,
        "share_high": share_high, "decisive": decisive_total, "first_verdicts": first_total,
        "lean_first": n1, "lean_second": n2, "lean_p": lean_p, "share_resamples": share_reps,
        "rerun": rerun, "comparisons": comparisons, "by": groups_by,
        "tie_share": tie_count / (2 * n), "unused": unused, "items": len(per_item),
        "requested_resamples": resamples, "seed": seed,
    }


def pct(x, digits=1):
    return "n/a" if x is None else f"{100 * x:.{digits}f}%"


def pts(x):
    return f"{100 * x:.1f}"


def p_text(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def cap(text):
    return text[:1].upper() + text[1:]


def label(text, width=28):
    return text if len(text) <= width else text[:width - 3] + "..."


def report(result, path, cols, by_name):
    lines = []
    add = lines.append
    n, counts = result["pairs"], result["counts"]
    same = counts["same"] + counts["tie_both"]
    n1, n2 = result["lean_first"], result["lean_second"]
    followed = n1 + n2

    add("# Judge swap check")
    add("")
    add(f"Input: {path}. {result['judgments']} judgments read. Columns: item = {cols['item']}, "
        f"shown first = {cols['first']}, shown second = {cols['second']}, verdict = {cols['verdict']}"
        + (f", run = {cols['run']}" if cols["run"] else "") + ".")
    add(f"Pairs judged in both orders: {n}, across {result['items']} items.")
    add("")

    add("## Verdict")
    add("")
    text = (f"The judge picked the same winner in both orders for {pct(same / n)} of pairs ({same} of {n}). ")
    if followed == 0:
        text += "The winner never followed the order."
    else:
        if n1 == followed or n2 == followed:
            went = f"all of them went to the answer shown {'first' if n1 == followed else 'second'}"
        else:
            went = f"{n1} of those {followed} went to the answer shown first"
        text += (f"In {pct(followed / n)} the winner followed the order instead ({followed} pairs), "
                 f"and {went} ({p_text(result['lean_p'])}). ")
        if result["lean_p"] < 0.05:
            side = "first" if n1 > n2 else "second"
            text += f"The judge leans toward the answer shown {side}."
        else:
            text += "The flips go both ways about equally, so they show no clear lean toward either position."
    rerun = result["rerun"]
    if rerun and rerun["share"] >= 0.10:
        text += (f" A plain rerun in the same order also changed {pct(rerun['share'])} of verdicts, so the judge "
                 "is noisy even without a swap.")
    add(text)
    add("")
    decided = [c for c in result["comparisons"] if c["order_decides"]]
    if len(result["comparisons"]) == 1:
        c = result["comparisons"][0]
        if c["order_decides"]:
            add(f"Which answer wins depends on the order: {c['leader']} wins {pct(c['shown_first'])} of the time "
                f"when shown first, but {pct(c['shown_second'])} when {c['other']} is shown first. "
                f"Counting both orders, {c['leader']} wins {pct(c['both_orders'])} "
                f"(95% interval {pct(c['low'])} to {pct(c['high'])}).")
        else:
            add(f"The order moves the result but doesn't decide it: {c['leader']} wins {pct(c['shown_first'])} "
                f"when shown first and {pct(c['shown_second'])} when shown second, "
                f"{pct(c['both_orders'])} counting both orders (95% interval {pct(c['low'])} to {pct(c['high'])}).")
    elif decided:
        names = "; ".join(f"{c['leader']} against {c['other']}" for c in decided[:3])
        more = "" if len(decided) <= 3 else f" and {len(decided) - 3} more"
        add(f"For {len(decided)} of {len(result['comparisons'])} comparisons, which answer wins depends on the "
            f"order ({names}{more}). Report win rates over both orders.")
    else:
        add(f"In all {len(result['comparisons'])} comparisons the same answer leads whichever is shown first.")
    add("")

    add("## What happened when the order was swapped")
    add("")
    add("| Outcome | Pairs | Share |")
    add("| --- | ---: | ---: |")
    for key, name in CATEGORIES:
        add(f"| {name} | {counts[key]} | {pct(counts[key] / n)} |")
    add("")

    add("## Lean toward one position")
    add("")
    if result["first_share"] is None:
        add("- Every verdict was a tie, so there is no lean to measure.")
    else:
        add(f"- Of the {result['decisive']} verdicts that picked a winner, {pct(result['first_share'])} went to the "
            f"answer shown first (95% interval {pct(result['share_low'])} to {pct(result['share_high'])}). Every "
            "answer was shown first as often as second, so a judge with no lean sits near 50%.")
        add(f"- Of the {followed} pairs where the winner followed the order, {n1} went to the answer shown first "
            f"and {n2} to the answer shown second (exact sign test, {p_text(result['lean_p'])}).")
        if followed and result["lean_p"] < 0.05 and min(n1, n2) == 0:
            add(f"- All {followed} flips went the same way. Plain noise sends flips both ways, so these come "
                "from the lean.")
        elif followed and result["lean_p"] < 0.05:
            add(f"- If flips from plain noise go both ways equally, about {abs(n1 - n2)} of the {followed} flips "
                f"come from the lean and about {2 * min(n1, n2)} from noise.")
        elif followed:
            add("- Flips that go both ways equally are what plain noise gives, so these could all be noise.")
    add("")

    add("## Reruns against swaps")
    add("")
    if rerun is None:
        add("The file has no pair judged twice in the same order, so the check can't tell how many of the "
            "changes a plain rerun would give anyway. Rejudging a sample of pairs in the same order, at the "
            "same settings, would answer that.")
    else:
        add(f"- {rerun['pairs']} pairs were judged twice in the same order. The two verdicts differed on "
            f"{rerun['changed']} of them ({pct(rerun['share'])}). That is how much the judge changes its mind "
            "without any swap.")
        if rerun["compared"]:
            m = rerun["compared"]
            where = (f"On the same {m} pairs" if m == rerun["pairs"]
                     else f"On the {m} of those that were also judged in the swapped order")
            add(f"- {where}, swapping changed the verdict "
                f"on {rerun['swap_changed']} ({pct(rerun['swap_share'])}), against {rerun['rerun_changed']} "
                f"({pct(rerun['rerun_share'])}) for the rerun: a difference of {pts(rerun['gap'])} points (95% "
                f"interval {pts(rerun['gap_low'])} to {pts(rerun['gap_high'])}, exact McNemar {p_text(rerun['p'])}).")
            if rerun["gap"] > 0 and rerun["p"] < 0.05:
                add("- Swapping changes clearly more verdicts than a plain rerun does. That extra is the order at work.")
            elif result["lean_p"] < 0.05:
                add("- Swapping doesn't change clearly more verdicts than a rerun here, but the swaps that changed "
                    "went mostly one way (see the lean above), and reruns don't do that.")
            else:
                add("- Swapping doesn't change clearly more verdicts than a rerun here, so the flips may be "
                    "mostly rerun noise.")
        else:
            add("- None of them was also judged in the swapped order, so reruns and swaps can't be "
                "compared on the same pairs.")
        if rerun["share"] >= 0.10:
            add(f"- With {pct(rerun['share'])} of verdicts changing on a plain rerun, one verdict per order doesn't "
                "settle close calls. More judgments per order, or a lower temperature, would steady them.")
    add("")

    add("## Effect on each comparison")
    add("")
    add("Win rate of the answer that leads over both orders, with a tie counting as half a win. Shown first "
        "and shown second are its win rates in each order.")
    add("")
    add("| Answer | Against | Pairs | Both orders (95% interval) | Shown first | Shown second | Same winner pairs only |")
    add("| --- | --- | ---: | --- | ---: | ---: | --- |")
    for c in result["comparisons"]:
        steady = "n/a" if c["steady"] is None else f"{pct(c['steady'])} of {c['steady_pairs']}"
        add(f"| {label(c['leader'])} | {label(c['other'])} | {c['pairs']} | {pct(c['both_orders'])} "
            f"({pct(c['low'])} to {pct(c['high'])}) | {pct(c['shown_first'])} | {pct(c['shown_second'])} | {steady} |")
    add("")

    if result["by"]:
        add(f"## By {by_name}")
        add("")
        add("Descriptive only. Small groups vary by chance.")
        add("")
        add(f"| {by_name} | Pairs | Winner followed the order | Of those, shown first won |")
        add("| --- | ---: | ---: | ---: |")
        for value, e in sorted(result["by"].items(), key=lambda kv: (-kv[1]["followed"] / kv[1]["pairs"], kv[0])):
            add(f"| {label(value)} | {e['pairs']} | {pct(e['followed'] / e['pairs'])} | {e['first']} of {e['followed']} |")
        add("")

    notes = []
    if result["one_order"]:
        notes.append(f"{result['one_order']} pairs were judged in one order only and are left out.")
    s = result["skipped"]
    if s["no_verdict"]:
        notes.append(f"{s['no_verdict']} judgments had no verdict and are left out.")
    if s["incomplete"]:
        notes.append(f"{s['incomplete']} judgments had no item or no answer name and are left out.")
    if s["same_answer"]:
        notes.append(f"{s['same_answer']} judgments compared an answer with itself and are left out.")
    if n < 100:
        notes.append(f"With {n} pairs, the intervals are wide.")
    if 0 < followed < 10:
        notes.append(f"Only {followed} pairs flipped, so the lean test has little to go on.")
    if rerun and rerun["one_order_only"] and result["lean_p"] < 0.05:
        notes.append("Every rerun repeats one of the two orders. When the judge leans, rerun noise differs "
                     "between the orders, so the rerun numbers are rough.")
    if rerun and rerun["compared"] and rerun["compared"] < 30:
        notes.append(f"Only {rerun['compared']} pairs were both rerun and swapped, so that comparison is rough.")
    if result["tie_share"] >= 0.3:
        notes.append(f"{pct(result['tie_share'])} of the verdicts are ties. A tie can't follow the order, "
                     "so many ties make the lean look smaller.")
    if result["unused"]:
        notes.append(f"{result['unused']} repeated judgments are not used. The check takes the first judgment of "
                     "each order, plus one rerun per pair.")
    reps = [c["resamples"] for c in result["comparisons"]]
    if result["decisive"]:
        reps.append(result["share_resamples"])
    if rerun and rerun.get("resamples"):
        reps.append(rerun["resamples"])
    if min(reps) < result["requested_resamples"]:
        notes.append(f"The file is large, so the intervals use {min(reps)} resamples instead of "
                     f"{result['requested_resamples']}.")
    add("## Read with care")
    add("")
    for note in notes or ["Nothing to flag."]:
        add(f"- {note}")
    add("")

    add("## How this was computed")
    add("")
    add("- Each judgment was matched with the judgment of the same item and the same two answers in the "
        "swapped order. When an order was judged more than once, the first judgment (lowest run, or first "
        "in the file) is used for the swap and the first two for the rerun comparison.")
    add("- The lean test is an exact sign test on the pairs whose winner followed the order. Without a lean, "
        "those flips go to the first and second positions equally often.")
    add(f"- Intervals are 95% percentile bootstrap intervals over items (seed {result['seed']}). The share of "
        "verdicts for the answer shown first resamples whole items, so several comparisons on one item stay together.")
    add("- Reruns against swaps uses an exact McNemar test on the pairs judged both ways.")
    add("- Win rates count a tie as half a win. Both orders uses one verdict from each order of every pair, so the "
        "position cancels out. Same winner pairs only drops every pair that changed, which also drops the close calls.")
    return "\n".join(lines) + "\n"


def write_pairs(path, groups, by_name):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        header = ["item", "answer_1", "answer_2", "verdict_answer_1_first", "verdict_answer_2_first",
                  "outcome", "winner_followed_order"]
        if by_name:
            header.append(by_name)
        writer.writerow(header)
        names = dict(CATEGORIES)
        for g in groups:
            if not (g["PQ"] and g["QP"]):
                continue
            show = {"P": g["P"], "Q": g["Q"], "T": "tie"}
            row = [g["item"], g["P"], g["Q"], show[g["PQ"][0]], show[g["QP"][0]], names[g["outcome"]],
                   int(g["outcome"] in ("first_both", "second_both"))]
            if by_name:
                row.append(g["by"])
            writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="Check an LLM judge for position bias from verdicts given in both orders.")
    parser.add_argument("file", help="CSV or JSON lines file, one row per judgment")
    parser.add_argument("--item", help="column that identifies the item (default: found by name)")
    parser.add_argument("--first", help="column with the name of the answer shown first")
    parser.add_argument("--second", help="column with the name of the answer shown second")
    parser.add_argument("--verdict", help="column with the judge's verdict")
    parser.add_argument("--run", help="column that numbers repeated judgments of the same order")
    parser.add_argument("--by", help="column that describes the item, for flip rates by group")
    parser.add_argument("--pairs-out", help="write one row per pair, with what happened, to this CSV")
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES, help="bootstrap resamples (default 2000)")
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default 2026)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()

    rows = read_rows(args.file)
    if not rows:
        fail("The file has no rows.")
    columns = list(rows[0].keys())
    cols = {
        "item": find_column(columns, args.item, ITEM_NAMES, "item", "--item"),
        "first": find_column(columns, args.first, FIRST_NAMES, "shown first", "--first"),
        "second": find_column(columns, args.second, SECOND_NAMES, "shown second", "--second"),
        "verdict": find_column(columns, args.verdict, VERDICT_NAMES, "verdict", "--verdict"),
        "run": find_column(columns, args.run, RUN_NAMES, "run", "--run", required=False),
        "by": find_column(columns, args.by, [], "by", "--by", required=False) if args.by else None,
    }
    if len({cols["item"], cols["first"], cols["second"], cols["verdict"]}) < 4:
        fail("The item, shown first, shown second and verdict columns must be four different columns.")

    # 0 means a tie only when 1 and 2 also appear; 0 and 1 alone could mean first and second
    seen = {clean(row.get(cols["verdict"], "")) for row in rows}
    zero_is_tie = "0" in seen and "2" in seen
    if "0" in seen and not zero_is_tie:
        fail("The verdict column holds 0 and 1 but no 2, so it could mean first and second or tie and first. "
             "Recode it as first, second and tie.")

    groups, skipped = build_groups(rows, cols, zero_is_tie)
    result = analyse(groups, skipped, max(MIN_RESAMPLES, args.resamples), args.seed)
    if args.pairs_out:
        write_pairs(args.pairs_out, groups, cols["by"])
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(report(result, args.file, cols, cols["by"]))


if __name__ == "__main__":
    main()
