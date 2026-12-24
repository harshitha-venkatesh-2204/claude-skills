"""Checks a panel of LLM judges against human labels: which judges to keep, how many independent votes the panel
is worth, and whether wrong human labels could be what makes the judges look alike.

Usage:
    python judge_panel.py verdicts.csv
    python judge_panel.py verdicts.csv --relabel-out relabel.csv
    python judge_panel.py verdicts.csv --relabeled relabel.csv
    python judge_panel.py verdicts.csv --truth gold --judges gpt,claude,gemini --margin 1

Two layouts work. Long: one row per judgment (item, judge, verdict), with the human labels as rows whose judge is
human. Wide: one row per item, with one column per judge and one for the human label. CSV or JSON lines.
Needs Python 3 and nothing else.
"""

import argparse
import csv
import io
import json
import math
import operator
import random
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from statistics import NormalDist

ITEM_NAMES = ["item", "item_id", "id", "question_id", "prompt_id", "example_id", "sample_id", "case_id",
              "question", "prompt"]
JUDGE_NAMES = ["judge", "judge_model", "judge_name", "judge_id", "grader", "evaluator", "rater"]
VERDICT_NAMES = ["verdict", "label", "judgment", "judgement", "decision", "vote", "winner", "choice",
                 "rating", "result"]
TRUTH_NAMES = ["human", "human_label", "human_verdict", "gold", "gold_label", "truth", "ground_truth", "reference",
               "expert", "expert_label", "label", "expected", "correct_label"]

YES = {"1", "true", "yes", "y", "pass", "passed", "correct"}
NO = {"0", "false", "no", "n", "fail", "failed", "incorrect"}

MIN_ITEMS = 50            # fewer labeled items than this can't separate one panel from another
MIN_GROUPS = 20           # intervals come from the spread between groups of rows
MIN_JUDGES, MAX_JUDGES = 3, 10
ROUNDS = 100              # how often the items are split in half, to pick judges on one and score them on the other
MAX_BLOCKS = 100          # items are left out in at most this many blocks to get the intervals
MAX_LABELS = 6            # wrong labels past the most common few are counted as one in the independence sums
COPIES = 0.1              # how much more alike two judges must clearly be than the others make them look

NORMAL = NormalDist()


def fail(message):
    print(f"judge_panel: {message}", file=sys.stderr)
    sys.exit(2)


# Reading the file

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
    if not rows:
        fail("The file has no rows under its header.")
    return rows


def find_column(columns, wanted, names):
    """The column asked for, or the first known name in the file, or None."""
    if wanted:
        if wanted in columns:
            return wanted
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return next((lower[name] for name in names if name in lower), None)


def clean(value):
    text = re.sub(r"[\[\](){}\"'*`]", " ", str(value).lower().replace("_", " "))
    text = re.sub(r"\s+", " ", text).strip(" .:;!")
    return text[:-2] if re.fullmatch(r"\d+\.0", text) else text


def load(rows, args):
    """Items with a human label and a verdict from every judge, and notes on what was left out."""
    columns = list(dict.fromkeys(key for row in rows for key in row))
    item_col = find_column(columns, args.item, ITEM_NAMES)
    judge_col = find_column(columns, args.judge, JUDGE_NAMES)
    verdict_col = find_column(columns, args.verdict, VERDICT_NAMES)
    if args.group and args.group not in columns:
        fail(f"No column named {args.group!r}. The columns are: {', '.join(columns)}.")
    if judge_col and verdict_col:
        votes, truth, group, notes = load_long(rows, args, columns, item_col, judge_col, verdict_col)
    elif judge_col and not find_column(columns, None, TRUTH_NAMES):
        fail(f"Could not find the verdict column. Name it with --verdict. The columns are: {', '.join(columns)}.")
    else:
        votes, truth, group, notes = load_wide(rows, args, columns, item_col)
    if args.relabeled:
        notes.append(second_look(args.relabeled, truth))
    judges = list(votes)
    if args.judges:
        wanted = [name.strip() for name in args.judges.split(",") if name.strip()]
        unknown = [name for name in wanted if name not in votes]
        if unknown:
            fail(f"No judge named {unknown[0]!r}. The judges are: {', '.join(judges)}.")
        judges = list(dict.fromkeys(wanted))
    if len(judges) < MIN_JUDGES:
        fail(f"Found {len(judges)} judge{'' if len(judges) == 1 else 's'} besides the human labels"
             f"{' (' + ', '.join(judges) + ')' if judges else ''}. A majority vote needs at least {MIN_JUDGES}.")
    if len(judges) > MAX_JUDGES:
        fail(f"Found {len(judges)} judges. This script compares every possible panel, so it takes {MAX_JUDGES} "
             "at most. Name the ones to compare with --judges.")
    labels_match(judges, votes, truth)
    items = [item for item in truth if all(item in votes[judge] for judge in judges)]
    if len(truth) > len(items):
        left = len(truth) - len(items)
        notes.append(f"{count(left, 'item')} with a human label had no verdict from at least one judge and "
                     f"{'was' if left == 1 else 'were'} left out.")
    if len(items) < MIN_ITEMS:
        fail(f"Only {count(len(items), 'item')} with a human label and a verdict from every judge. This needs at least "
             f"{MIN_ITEMS}, and 200 or more to choose between panels.")
    data = {"judges": judges, "items": items, "truth": [truth[item] for item in items],
            "votes": [tuple(votes[judge][item] for judge in judges) for item in items],
            "unit": [group.get(item, item) for item in items], "notes": notes, "grouped": bool(args.group)}
    if len(set(data["unit"])) < MIN_GROUPS:
        fail(f"The {args.group} column puts the items in only {count(len(set(data['unit'])), 'group')}. "
             f"The intervals need at least {MIN_GROUPS}.")
    return data


def load_long(rows, args, columns, item_col, judge_col, verdict_col):
    if not item_col:
        fail(f"Could not find the item column. Name it with --item. The columns are: {', '.join(columns)}.")
    names = [name for name in dict.fromkeys(row.get(judge_col, "") for row in rows) if name]
    human = truth_col = None
    if args.truth in names:
        human = args.truth
    elif args.truth:
        truth_col = find_column(columns, args.truth, [])
    else:
        human = next((name for known in TRUTH_NAMES for name in names if name.lower().replace(" ", "_") == known), None)
        if human is None:
            truth_col = find_column([column for column in columns if column != verdict_col], None, TRUTH_NAMES)
    if human is None and truth_col is None:
        fail(f"Found no human labels. They go in as rows with {judge_col} = human, or in a column of their own. "
             f"--truth names either one. The judges are: {', '.join(names)}. Without human labels nothing here can tell "
             "judges that are right together from judges that are wrong together.")
    votes, truth, group = {name: {} for name in names if name != human}, {}, {}
    repeats = blank = clash = 0
    for row in rows:
        item, judge, verdict = row.get(item_col, ""), row.get(judge_col, ""), clean(row.get(verdict_col, ""))
        if not item or not judge or not verdict:
            blank += 1
            continue
        if args.group:
            group.setdefault(item, row.get(args.group, "") or item)
        if truth_col and clean(row.get(truth_col, "")):
            clash += truth.setdefault(item, clean(row[truth_col])) != clean(row[truth_col])
        store = truth if judge == human else votes[judge]
        if item in store:
            repeats += 1
            continue
        store[item] = verdict
    if repeats > len(rows) / 10:
        fail(f"{repeats:,} of the {len(rows):,} rows repeat an item for the same judge. The item has to be different for "
             "every answer that was judged. If another column tells them apart, name it with --item.")
    notes = leftovers(blank)
    if repeats:
        notes.append(f"{count(repeats, 'row')} repeated an item that was already read for the same judge. "
                     "Only the first one counts.")
    if clash:
        notes.append(f"{count(clash, 'row')} gave an item another human label than an earlier row did. "
                     "The first one counts.")
    return votes, truth, group, notes


def load_wide(rows, args, columns, item_col):
    truth_col = find_column(columns, args.truth, TRUTH_NAMES)
    if not truth_col:
        fail(f"Could not find the human labels. Name their column with --truth. The columns are: {', '.join(columns)}.")
    given = [name.strip() for name in (args.judges or "").split(",") if name.strip()]
    others = given or [c for c in columns if c not in (truth_col, item_col, args.group)]
    missing = [name for name in others if name not in columns]
    if missing:
        fail(f"No column named {missing[0]!r}. The columns are: {', '.join(columns)}.")
    known = {plain(clean(row.get(truth_col, ""))) for row in rows} - {""}
    votes = {}
    for column in others:
        values = [plain(clean(row.get(column, ""))) for row in rows]
        filled = [value for value in values if value]
        # A judge's column mostly repeats the labels people used. A topic or a word count doesn't
        if given or (filled and sum(value in known for value in filled) >= len(filled) / 2):
            votes[column] = {}
    truth, group = {}, {}
    blank = 0
    ids = Counter(row.get(item_col, "") for row in rows) if item_col else {}
    repeated = any(times > 1 for name, times in ids.items() if name)
    for number, row in enumerate(rows, 1):
        item = row.get(item_col, "") if item_col else f"row {number}"
        label = clean(row.get(truth_col, ""))
        if not item or not label:
            blank += 1
            continue
        if repeated:
            item = f"{item} (row {number})"
        truth[item] = label
        if args.group:
            group[item] = row.get(args.group, "") or item
        for column in votes:
            if clean(row.get(column, "")):
                votes[column][item] = clean(row[column])
    notes = leftovers(blank)
    if repeated and args.group != item_col:
        notes.append(f"The {item_col} column has the same value on several rows, so every row counts as an item of its own. "
                     f"If those rows belong together, run it again with --group {item_col}.")
    return votes, truth, group, notes


def second_look(path, truth):
    """Puts the labels a person gave on a second look in place of the first ones."""
    given = changed = 0
    for row in read_rows(path):
        if "item" not in row or "label" not in row:
            fail(f"{path} needs the columns item and label, as --relabel-out writes them.")
        item, label = row["item"], clean(row["label"])
        if not label:
            continue
        if item not in truth:
            fail(f"{path} has a label for {item!r}, which has no human label in the first file.")
        given += 1
        changed += label != truth[item]
        truth[item] = label
    if not given:
        fail(f"{path} has no labels yet. Its label column has to be filled in first.")
    return (f"{count(given, 'human label')} {'comes' if given == 1 else 'come'} from the second look in {path}, and {changed} "
            "of them changed. Items that the judges object to get a second look more often than others, so the judges come out "
            "a little better than they are.")


def leftovers(blank):
    if not blank:
        return []
    return [f"{count(blank, 'row')} had no item, judge or label and {'was' if blank == 1 else 'were'} left out."]


def plain(label):
    return "yes" if label in YES else "no" if label in NO else label


def labels_match(judges, votes, truth):
    """Puts yes/no style labels in the same words, and stops when judges and people use different ones."""
    used = Counter(label for judge in judges for label in votes[judge].values())
    human = Counter(truth.values())
    if all(label in YES | NO for label in [*used, *human]):
        words = {side: max((label for label in human if label in side), key=human.get, default=None)
                 for side in map(frozenset, (YES, NO))}
        same = {label: words[side] or min(side) for side in words for label in side}
        for store in [truth, *(votes[judge] for judge in judges)]:
            for item, label in store.items():
                store[item] = same[label]
        return
    numbers = [label for label in {*used, *human} if re.fullmatch(r"-?\d+(\.\d+)?", label)]
    if len(numbers) >= 4:
        fail("The verdicts look like scores on a scale. This script compares labels, so turn the scores into pass "
             "and fail first, for judges and people alike.")
    strangers = [judge for judge in judges if votes[judge] and
                 sum(label in human for label in votes[judge].values()) < len(votes[judge]) / 2]
    if strangers:
        fail(f"{strangers[0]} and the human labels don't use the same words. {strangers[0]}: "
             f"{', '.join(sorted(set(votes[strangers[0]].values()))[:6])}. Human: {', '.join(sorted(human)[:6])}. "
             "Make them match first.")


# The sums

def credit(votes, truth):
    """1 if the most common vote is the human label. A tie counts as a coin flip between the tied labels."""
    counts = Counter(votes)
    top = max(counts.values())
    return (counts[truth] == top) / sum(c == top for c in counts.values())


def quantile(df):
    """The 97.5% point of Student's t, from its expansion around the normal."""
    z = NORMAL.inv_cdf(0.975)
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2)


def average(values, weights):
    return sum(map(operator.mul, values, weights)) / sum(weights)


def with_interval(values, data, also=None):
    """A weighted mean with its interval, which treats each group of rows as one unit.

    `also` holds a second set of values. The interval is then at least as wide as theirs.
    """
    weights, unit = data["weight"], data["unit"]
    center = average(values, weights)
    middle = dict.fromkeys(data["labels"], center)
    if data["balanced"]:
        for label in data["labels"]:
            own = [value for value, true in zip(values, data["truth"]) if true == label]
            middle[label] = sum(own) / len(own)
    total = defaultdict(float)
    for value, weight, u, true in zip(values, weights, unit, data["truth"]):
        total[u] += weight * (value - middle[true])
    g = len(total)
    error = math.sqrt(g / (g - 1) * sum(x * x for x in total.values())) / sum(weights)
    if also:
        error = max(error, with_interval(also, data)["error"])
    # With no disagreement at all the spread is 0, but a difference on up to 3.7 in g items could still hide
    reach = max(quantile(g - 1) * error, 3.7 / g)
    return {"mean": center, "low": center - reach, "high": center + reach, "error": error}


def wilson(share, data, error):
    """An interval for one judge's accuracy that stays between 0 and 1."""
    n = data["groups"]
    if 0 < share < 1 and error > 0:
        n = share * (1 - share) / error ** 2
    z = quantile(data["groups"] - 1)
    middle = (share + z * z / (2 * n)) / (1 + z * z / n)
    reach = z / (1 + z * z / n) * math.sqrt(share * (1 - share) / n + z * z / (4 * n * n))
    return middle - reach, middle + reach


def panels(data):
    """What every possible panel would score on each item, as {panel: [credit per item]}."""
    k = len(data["judges"])
    known = {}
    result = {}
    for size in range(1, k + 1):
        for panel in combinations(range(k), size):
            row = []
            for votes, truth in zip(data["votes"], data["truth"]):
                key = (tuple([votes[j] for j in panel]), truth)
                if key not in known:
                    known[key] = credit(*key)
                row.append(known[key])
            result[panel] = row
    return result


def held_out(data, scores):
    """For each panel size: pick the best panel on a random half of the items, score it on the other half, many times.

    Picking on nine tenths instead gives intervals that are too narrow when several panels are nearly as good.
    Returns {size: [credit per item]} and {panel: share of the rounds in which it was picked}.
    """
    n, k = len(data["items"]), len(data["judges"])
    units = list(dict.fromkeys(data["unit"]))
    members = defaultdict(list)
    for i, u in enumerate(data["unit"]):
        members[u].append(i)
    weighted = scores
    if data["balanced"]:
        weighted = {panel: list(map(operator.mul, row, data["weight"])) for panel, row in scores.items()}
    totals = {panel: sum(row) for panel, row in weighted.items()}
    rounds = max(10, min(ROUNDS, 100_000_000 // (n * len(scores))))
    rng = random.Random(0)          # a fixed seed: the same file always gives the same halves
    result = {size: [0.0] * n for size in range(1, k + 1)}
    picked = Counter()
    for _ in range(rounds):
        rng.shuffle(units)
        for start in (0, 1):
            half = [i for u in units[start::2] for i in members[u]]
            take = operator.itemgetter(*half)
            for size in range(1, k + 1):
                best, winners = -1.0, []
                for panel in combinations(range(k), size):
                    rest = totals[panel] - sum(take(weighted[panel]))
                    if rest > best + 1e-9:
                        best, winners = rest, [panel]
                    elif rest > best - 1e-9:
                        winners.append(panel)
                for panel in winners:
                    picked[panel] += 1 / (len(winners) * 2 * rounds)
                    row = scores[panel]
                    for i in half:
                        result[size][i] += row[i] / (len(winners) * rounds)
    return result, picked


def alike(n, wrong, both, labels, copies=()):
    """How far the judges' mistakes go together, from counts of mistakes and of shared mistakes.

    A wrong human label turns every judge that was right into one that looks wrong, all on the same item. If a
    share h of the labels is wrong and the judges share no mistakes, two judges' mistakes still have the covariance
    h (1 - h) / (1 - s h)^2 * room(a) * room(b), where s = labels / (labels - 1) and room = 1 - s * (share marked
    wrong). So one number, r, fits all the pairs, and h follows from it. Pairs in `copies` are kept out of that fit.
    """
    s = labels / (labels - 1)
    share = [w / n for w in wrong]
    room = [1 - s * x for x in share]
    usable = [pair for pair in both if all(0 < wrong[j] < n for j in pair)]
    if not usable:
        return None
    cov = {(a, b): both[a, b] / n - share[a] * share[b] for a, b in usable}
    spread = {(a, b): math.sqrt(share[a] * (1 - share[a]) * share[b] * (1 - share[b])) for a, b in usable}
    pull = {(a, b): room[a] * room[b] for a, b in usable}

    def common(pairs):
        size = sum(pull[pair] ** 2 for pair in pairs)
        return max(0.0, sum(cov[pair] * pull[pair] for pair in pairs) / size) if size > 1e-9 else 0.0

    phi = {pair: cov[pair] / spread[pair] for pair in usable}
    extra = {pair: (cov[pair] - common([other for other in usable if other != pair]) * pull[pair]) / spread[pair]
             for pair in usable if len(usable) > 1}
    r = common([pair for pair in usable if pair not in copies])
    bad = (2 * r * s + 1 - math.sqrt(max(0.0, 1 + 4 * r * s - 4 * r))) / (2 * (r * s * s + 1))
    # Take the wrong labels' part out again, to see how alike the judges would be without them
    rate = [min(max((1 - x / (1 - s * bad)) / s, 1e-6), 1 - 1e-6) for x in room]
    left = [(cov[a, b] - r * pull[a, b]) / math.sqrt(rate[a] * (1 - rate[a]) * rate[b] * (1 - rate[b]))
            for a, b in usable]
    # How many items would have every judge agree against the human if wrong labels were the only tie between them
    against = n * (bad * math.prod(1 - x for x in rate) + (1 - bad) * math.prod(rate))
    return {"phi": phi, "mean": sum(phi.values()) / len(phi), "extra": extra, "bad": bad, "left": sum(left) / len(left),
            "against": against}


def overlap(data, errors):
    """The mean error correlation, the judges that are close to copies and the wrong labels it would take."""
    n, k = len(data["items"]), len(data["judges"])
    units = list(dict.fromkeys(data["unit"]))
    blocks = min(MAX_BLOCKS, len(units))
    block_of = {u: i % blocks for i, u in enumerate(units)}
    pairs = list(combinations(range(k), 2))
    size, wrong, both = [0] * blocks, [[0] * k for _ in range(blocks)], [dict.fromkeys(pairs, 0) for _ in range(blocks)]
    for u, row in zip(data["unit"], errors):
        b = block_of[u]
        size[b] += 1
        hit = [j for j in range(k) if row[j]]
        for j in hit:
            wrong[b][j] += 1
        for pair in combinations(hit, 2):
            both[b][pair] += 1
    all_wrong = [sum(w[j] for w in wrong) for j in range(k)]
    all_both = {pair: sum(b[pair] for b in both) for pair in pairs}
    labels = len(data["labels"])

    def without(b, copies=()):
        """The same measures with one block of items left out."""
        return alike(n - size[b], [x - y for x, y in zip(all_wrong, wrong[b])],
                     {pair: all_both[pair] - both[b][pair] for pair in pairs}, labels, copies)

    def error_of(values):
        values = [value for value in values if value is not None]
        if len(values) < 2:
            return None
        middle = sum(values) / len(values)
        return math.sqrt((len(values) - 1) / len(values) * sum((v - middle) ** 2 for v in values))

    full = alike(n, all_wrong, all_both, labels)
    if full is None:
        return {"mean": None, "pairs": [], "wrong": all_wrong}
    parts = [part for part in map(without, range(blocks)) if part]
    found = []
    for a, b in full["phi"]:
        error = error_of([part["extra"].get((a, b)) for part in parts])
        p = 1 - NORMAL.cdf((full["extra"][a, b] - COPIES) / error) if error else 1.0
        found.append({"judges": (a, b), "correlation": full["phi"][a, b], "p": p,
                      "extra": full["extra"].get((a, b), 0.0),
                      "both_wrong": all_both[a, b], "second_when_first": all_both[a, b] / all_wrong[a],
                      "first_when_second": all_both[a, b] / all_wrong[b]})
    floor = 0.0
    for rank, pair in enumerate(sorted(found, key=lambda pair: pair["p"])):          # Holm's correction
        floor = pair["p"] = max(floor, min(1.0, pair["p"] * (len(found) - rank)))
        pair["copies"] = pair["p"] < 0.05
    found.sort(key=lambda pair: -pair["correlation"])
    copies = {pair["judges"] for pair in found if pair["copies"]}
    if copies:
        full = alike(n, all_wrong, all_both, labels, copies)
        parts = [part for part in (without(b, copies) for b in range(blocks)) if part]
    reach = quantile(blocks - 1)
    error, bad_error = (error_of([part[key] for part in parts]) for key in ("mean", "bad"))
    # The interval is set on the log of 1 + (k - 1) r, the number that the votes are divided by, where it is about even
    size = 1 + (k - 1) * max(full["mean"], 0.0)
    factor = math.exp(reach * (k - 1) * error / size)
    return {"mean": full["mean"], "low": (size / factor - 1) / (k - 1), "high": (size * factor - 1) / (k - 1),
            "left": full["left"], "bad": full["bad"], "bad_low": max(0.0, full["bad"] - reach * bad_error),
            "bad_high": full["bad"] + reach * bad_error, "against": full["against"], "pairs": found, "wrong": all_wrong}


def at_most(seen, expected):
    """The chance of seeing this many or fewer when `expected` is the average (a Poisson count)."""
    if expected <= 0:
        return 1.0
    return sum(math.exp(m * math.log(expected) - expected - math.lgamma(m + 1)) for m in range(seen + 1))


def worth(correlation, k):
    """How many independent votes k judges with this mean error correlation are worth (Kish's design effect)."""
    return min(k, k / (1 + (k - 1) * max(correlation, 0.0)))


def independent(data):
    """The majority vote's accuracy and the spread of mistakes if no judge's mistakes had anything to do with another's.

    Each judge keeps its own mix of verdicts for every human label.
    """
    k, n = len(data["judges"]), len(data["items"])
    weight = defaultdict(float)
    for true, w in zip(data["truth"], data["weight"]):
        weight[true] += w / n
    right, spread, together = 0.0, [0.0] * (k + 1), 0.0
    for label in data["labels"]:
        rows = [votes for votes, true in zip(data["votes"], data["truth"]) if true == label]
        usual = Counter(vote for votes in rows for vote in votes if vote != label)
        slots = {label: 0, **{vote: i for i, (vote, _) in enumerate(usual.most_common(MAX_LABELS - 1), 1)}}
        width = max(slots.values()) + (len(usual) > MAX_LABELS - 1) + 1
        states = {(0,) * width: 1.0}
        for j in range(k):
            mix = Counter(slots.get(votes[j], width - 1) for votes in rows)
            step = defaultdict(float)
            for state, chance in states.items():
                for slot, times in mix.items():
                    step[state[:slot] + (state[slot] + 1,) + state[slot + 1:]] += chance * times / len(rows)
            states = step
        for state, chance in states.items():
            top = max(state)
            right += weight[label] * chance * (state[0] == top) / state.count(top)
            spread[k - state[0]] += len(rows) * chance
            together += len(rows) * chance * (k in state[1:])
    return {"right": right, "spread": spread, "together": together}


def analyse(data, margin, balanced):
    judges, n, k = data["judges"], len(data["items"]), len(data["judges"])
    human = Counter(data["truth"])
    if len(human) < 2:
        fail(f"Every human label is {data['truth'][0]!r}, so there is nothing to compare the judges on.")
    every = data["labels"] = sorted(human, key=lambda label: (-human[label], label))
    data["balanced"] = balanced
    data["groups"] = len(set(data["unit"]))
    data["weight"] = [n / (len(human) * human[true]) if balanced else 1.0 for true in data["truth"]]
    scores = panels(data)
    everyone = tuple(range(k))
    errors = [[int(vote != true) for vote in votes] for votes, true in zip(data["votes"], data["truth"])]

    single = []
    for j in range(k):
        stats = with_interval(scores[(j,)], data)
        low, high = wilson(stats["mean"], data, stats["error"])
        single.append({"judge": judges[j], "right": stats["mean"], "low": low, "high": high,
                       "mistakes": sum(row[j] for row in errors)})

    tested, picked = held_out(data, scores)
    full = scores[everyone]
    sizes = []
    for size in range(1, k + 1):
        best = max(combinations(range(k), size), key=lambda panel: (
            round(average(scores[panel], data["weight"]), 9), sum(single[j]["right"] for j in panel)))
        gap = None
        if size < k:
            gap = with_interval([a - b for a, b in zip(tested[size], full)], data,
                                [a - b for a, b in zip(scores[best], full)])
        sizes.append({"size": size, "panel": best, "right": average(tested[size], data["weight"]), "gap": gap,
                      "picked": picked[best]})

    # The smallest panel shown to stay within the margin, unless a larger one is clearly ahead of it by more than that
    fit = [row for row in sizes[:-1] if row["gap"]["low"] > -margin]
    choice = fit[0] if fit else sizes[-1]
    if fit:
        for row in sizes[choice["size"]:]:
            better = with_interval([a - b for a, b in zip(tested[row["size"]], tested[choice["size"]])], data,
                                   [a - b for a, b in zip(scores[row["panel"]], scores[choice["panel"]])])
            if better["low"] > 0 and better["mean"] > margin:
                choice = row

    against = [i for i, (votes, true) in enumerate(zip(data["votes"], data["truth"]))
               if len(set(votes)) == 1 and votes[0] != true]
    shared = overlap(data, errors)
    alone = independent(data)
    whole = with_interval(full, data)
    panel_low, panel_high = wilson(whole["mean"], data, whole["error"])
    seen = Counter(sum(row) for row in errors)
    usual = human[every[0]] / n
    result = {
        "items": n, "groups": data["groups"], "judges": single,
        "panel_right": whole["mean"], "panel_low": panel_low, "panel_high": panel_high,
        "sizes": sizes, "choice": choice, "margin": margin, "balanced": balanced, "overlap": shared, "votes": None,
        "independent": alone, "spread": [seen[m] for m in range(k + 1)], "against": against,
        "usual": {"label": every[0], "right": 1 / len(every) if balanced else usual, "share": usual},
    }
    if shared["mean"] is not None:
        result["votes"] = {"votes": worth(shared["mean"], k), "low": worth(shared["high"], k),
                           "high": worth(shared["low"], k), "if_labels": worth(min(shared["left"], shared["mean"]), k)}
    return result


# The report

WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(x):
    return f"{100 * x:.1f}%"


def pts(x):
    text = f"{100 * x:+.1f}"
    return "0.0" if text in ("+0.0", "-0.0") else text


def listing(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def gap_text(gap):
    return f"{pts(gap['mean'])} points, 95% interval {pts(gap['low'])} to {pts(gap['high'])}"


def verdict_lines(result, data):
    names, k, n = data["judges"], len(data["judges"]), result["items"]
    return keep_lines(result, names, k, n) + overlap_lines(result, names, k, n)


def keep_lines(result, names, k, n):
    """Which judges to keep."""
    sizes, choice, full = result["sizes"], result["choice"], pct(result["panel_right"])

    def score(row):
        one = row["size"] == 1
        return (f"{'is' if one else 'are'} right on {pct(row['right'])} of the items {'it' if one else 'they'} "
                f"{'was' if one else 'were'}n't picked on")

    if choice["size"] < k:
        size = choice["size"]
        text = (f"**{WORDS[size].capitalize()} judge{' is' if size == 1 else 's are'} enough: "
                f"{listing(names[j] for j in choice['panel'])}.** The best {'single judge' if size == 1 else WORDS[size]} "
                f"{score(choice)}, against {full} for the majority vote of all {WORDS[k]} ({gap_text(choice['gap'])}). ")
        if choice["gap"]["low"] > 0:
            text += "That's clearly better than the full panel. "
        lines = [text + f"It saves {WORDS[k - size]} of every {WORDS[k]} judge calls."]
        single = size > 1
    elif all(row["gap"]["high"] < 0 for row in sizes[:-1]):
        lines = [f"**Keep all {WORDS[k]} judges.** Their majority vote is right on {full} of the items, and every smaller "
                 "panel does clearly worse."]
        single = True
    else:
        near = max(sizes[:-1], key=lambda row: row["gap"]["low"])
        single = near["size"] > 1
        text = (f"**Keep all {WORDS[k]} judges for now.** Their majority vote is right on {full} of the items, and no smaller "
                f"panel was shown to stay within {100 * result['margin']:g} points of that. The best "
                f"{WORDS[near['size']] if single else 'single judge'} ({listing(names[j] for j in near['panel'])}) "
                f"{'come' if single else 'comes'} closest and {score(near)} ({gap_text(near['gap'])}).")
        need = needed(near["gap"], result["margin"], n)
        if need:
            text += f" About {need:,} labeled items would settle it if the gap stays the same."
        lines = [text]
    if single:
        gap = sizes[0]["gap"]
        how = "isn't clearly different from"
        if gap["high"] < 0 or gap["low"] > 0:
            how = "is clearly behind" if gap["high"] < 0 else "is clearly ahead of"
        lines.append(f"The best single judge {how} the full panel: {pct(sizes[0]['right'])} against {full} "
                     f"({gap_text(gap)}).")
    return lines


def overlap_lines(result, names, k, n):
    """How much the judges' mistakes have in common, and what could be behind it."""
    shared, votes = result["overlap"], result["votes"]
    if votes is None:
        return ["**The judges made too few mistakes to compare.** Nothing can be said about mistakes they share."]
    if shared["low"] <= 0:
        return [f"**No clear sign that the judges share mistakes.** The {WORDS[k]} of them are worth between "
                f"{votes['low']:.1f} and {votes['high']:.1f} independent votes."]
    lines = [f"**The {WORDS[k]} judges are worth about {votes['votes']:.1f} independent votes** (95% interval "
             f"{votes['low']:.1f} to {votes['high']:.1f}), because they are marked wrong on the same items. With mistakes "
             f"that had nothing in common, the majority vote would be right on {pct(result['independent']['right'])}."]
    copies = [pair for pair in shared["pairs"] if pair["copies"]]
    for pair in copies[:3]:
        a, b = pair["judges"]
        lines.append(f"**{names[a]} and {names[b]} are close to copies.** When {names[a]} is wrong, {names[b]} is wrong too "
                     f"{pct(pair['second_when_first'])} of the time, against {pct(shared['wrong'][b] / n)} overall. Wrong "
                     "human labels can't explain that, because they would tie all the judges together and not just these "
                     "two.")

    # Wrong human labels, hard items or a blind spot they all share
    against, chance = len(result["against"]), result["independent"]["together"]
    these = "this item" if against == 1 else f"these {against} items"
    each = "it" if against == 1 else "each"
    if at_most(against, shared["against"]) < 0.05:
        text = (f"**Wrong human labels can't explain the overlap on their own.** They would make all {WORDS[k]} judges "
                f"agree against the human on about {shared['against']:.0f} items, and that happened on {against}. Some of it "
                "comes from items that several judges find hard.")
        if against:
            text += (f" Have {these} checked by a person all the same: on {each}, either every judge is wrong or the "
                     "human label is.")
        return lines + [text]
    text = ""
    if against:
        text = (f"**Have {these} checked by a person.** On {each}, all {WORDS[k]} judges agree on a label the human "
                f"didn't give. With unrelated mistakes that would happen on "
                f"{'less than one item' if chance < 0.95 else f'about {chance:.0f}'}. Either the judges share a blind spot "
                "or the human label is wrong, and this file can't tell which. ")
    wrong = round(shared["bad"] * n)
    if wrong and (against or votes["if_labels"] > votes["votes"] + 0.5):
        text += (f"{'Wrong' if text else '**The human labels matter here.** Wrong'} labels alone would explain "
                 f"{'the rest' if copies else 'all'} of the overlap if about {wrong} of the {n:,} human labels "
                 f"({pct(shared['bad'])}) {'was' if wrong == 1 else 'were'} wrong, and the panel would then be worth about "
                 f"{votes['if_labels']:.1f} votes.")
    return lines + ([text] if text else [])


def needed(gap, margin, n):
    """Items it would take to show that the gap stays within the margin, if its size and spread stay the same."""
    room = margin + gap["mean"]
    if room <= 0:
        return None
    size = n * ((gap["mean"] - gap["low"]) / room) ** 2
    return int(math.ceil(size / 50) * 50) if size < 20 * n else None


def report(result, data, path):
    names, k, n = data["judges"], len(data["judges"]), result["items"]
    out = []
    add = out.append
    add("# Judge panel")
    add("")
    grouped = f" in {count(result['groups'], 'group')}" if data["grouped"] else ""
    add(f"`{path}`: {count(n, 'item')}{grouped} with a human label and a verdict from each of {k} judges.")
    if result["balanced"]:
        add("")
        add("Every human label counts the same here, however common it is (--balanced).")
    add("")
    add("## Verdict")
    for line in verdict_lines(result, data):
        add("")
        add(line)
    add("")
    add("## Each judge")
    add("")
    add("| Judge | Right | 95% interval | Mistakes |")
    add("| --- | ---: | --- | ---: |")
    for row in sorted(result["judges"], key=lambda row: -row["right"]):
        add(f"| {row['judge']} | {pct(row['right'])} | {pct(row['low'])} to {pct(row['high'])} | {row['mistakes']} |")
    add(f"| All {WORDS[k]}, majority vote | {pct(result['panel_right'])} | {pct(result['panel_low'])} to "
        f"{pct(result['panel_high'])} | |")
    add("")
    add(f"Always answering \"{result['usual']['label']}\" would be right on {pct(result['usual']['right'])}.")
    add("")
    add("## Smaller panels")
    add("")
    add("| Judges | Best panel of that size | Right on held out items | Against the full panel (95% interval) | Reading "
        "| Picked in |")
    add("| ---: | --- | ---: | --- | --- | ---: |")
    for row in result["sizes"]:
        who = ", ".join(names[j] for j in row["panel"])
        gap = row["gap"]
        if gap is None:
            add(f"| {row['size']} | everyone | {pct(row['right'])} | | | |")
            continue
        add(f"| {row['size']} | {who} | {pct(row['right'])} | {pts(gap['mean'])} ({pts(gap['low'])} to "
            f"{pts(gap['high'])}) | {reading(gap, result['margin'])} | {100 * row['picked']:.0f}% |")
    add("")
    add("The panel shown is the best one on all the items. The score comes from picking the best panel on a random half "
        "of the items and scoring it on the other half, over and over, so luck in the picking doesn't count. Picked in "
        "says how often this exact panel won the picking. A low number means that others do about as well.")
    add("")
    add("## Shared mistakes")
    add("")
    shared = result["overlap"]
    if shared["mean"] is not None:
        add("| Judges wrong on the same item | Items | With mistakes that had nothing in common |")
        add("| ---: | ---: | ---: |")
        for m in range(k + 1):
            add(f"| {m} | {result['spread'][m]} | {result['independent']['spread'][m]:.1f} |")
        add("")
        add("| Judge | Judge | Error correlation | Second wrong when the first is | First wrong when the second is |")
        add("| --- | --- | ---: | ---: | ---: |")
        for pair in shared["pairs"][:15]:
            a, b = pair["judges"]
            add(f"| {names[a]} | {names[b]} | {pair['correlation']:.2f}{' *' if pair['copies'] else ''} | "
                f"{pct(pair['second_when_first'])} | {pct(pair['first_when_second'])} |")
        add("")
        if any(pair["copies"] for pair in shared["pairs"]):
            add("\\* clearly more alike than the other pairs, given how accurate the two judges are.")
        if len(shared["pairs"]) > 15:
            add(f"The {len(shared['pairs']) - 15} pairs with the lowest correlation are not shown.")
        while out[-1] == "":
            out.pop()
    else:
        add("Too few mistakes to compare.")
    notes = data["notes"] + care(result, data)
    add("")
    add("## Read with care")
    add("")
    for note in notes:
        add(f"- {note}")
    add("")
    add("## How this was computed")
    add("")
    add("- Right means that the verdict is the human label. A tied vote counts as a coin flip between the tied labels.")
    add(f"- A panel counts as good enough when the low end of its interval is less than {100 * result['margin']:g} "
        "points behind the full panel. The smallest one that passes is chosen, unless a larger one is clearly ahead of it "
        "by more than that. Picking on half the items is a little harder than picking on all of them, so the scores lean "
        "low.")
    add("- Independent votes are k / (1 + (k - 1) * r), where k is the number of judges and r the mean correlation between "
        "two judges' mistakes.")
    add("- A wrong human label makes every judge that was right look wrong on the same item, which ties the most accurate "
        "judges together the most. Two judges count as close to copies only when their correlation is clearly more than "
        "0.1 above what the other pairs lead one to expect, with p values corrected for the number of pairs (Holm).")
    add(f"- Intervals come from the spread between {'groups of rows' if data['grouped'] else 'items'}.")
    return "\n".join(out) + "\n"


def reading(gap, margin):
    if gap["low"] > 0:
        return "better"
    if gap["low"] > -margin:
        return "good enough"
    if gap["high"] < 0:
        return "worse"
    return "can't tell yet"


def care(result, data):
    notes = []
    n = result["items"]
    if result["usual"]["share"] >= 0.8 and not result["balanced"]:
        notes.append(f"{pct(result['usual']['share'])} of the human labels are \"{result['usual']['label']}\", so a judge "
                     "that never says anything else looks good here. Run it again with --balanced to give every label the "
                     "same weight.")
    weak = [row["judge"] for row in result["judges"] if row["low"] < result["usual"]["right"]]
    if weak:
        notes.append(f"{listing(weak)} {'is' if len(weak) == 1 else 'are'} not clearly better than always answering "
                     f"\"{result['usual']['label']}\".")
    few = [row["judge"] for row in result["judges"] if row["mistakes"] < 10]
    if few:
        notes.append(f"{listing(few)} made fewer than 10 mistakes, so {'its' if len(few) == 1 else 'their'} correlations "
                     "are rough.")
    if n < 200:
        notes.append(f"{n} labeled items is a small file for this. Differences of a few points between panels need "
                     "several hundred.")
    notes.append("The human labels are taken as right. Every wrong one makes the judges look worse and more alike than "
                 "they are.")
    return notes


def write_cases(path, data):
    """Items where most judges agree on a label the human didn't give, the most lopsided first."""
    rows = []
    for item, votes, true in zip(data["items"], data["votes"], data["truth"]):
        label, times = Counter(votes).most_common(1)[0]
        if label != true and times > len(votes) / 2:
            rows.append([item, true, label, times, *votes])
    rows.sort(key=lambda row: -row[3])
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["item", "human_label", "judges_say", "judges_agreeing", *data["judges"]])
        writer.writerows(rows)


def write_relabel(path, data, against):
    """A list for a person to label again without knowing why: these items, mixed with at least as many others."""
    rng = random.Random(1)
    others = sorted(set(range(len(data["items"]))) - set(against))
    mixed = against + rng.sample(others, min(len(others), max(10, len(against))))
    rng.shuffle(mixed)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["item", "label"])
        writer.writerows([data["items"][i], ""] for i in mixed)


def main():
    parser = argparse.ArgumentParser(
        description="Which LLM judges to keep, and how much their mistakes have in common.")
    parser.add_argument("file")
    parser.add_argument("--item", help="column that names the item")
    parser.add_argument("--judge", help="column that names the judge, when each row is one judgment")
    parser.add_argument("--verdict", help="column with the verdict, when each row is one judgment")
    parser.add_argument("--truth", help="the judge name or the column that holds the human labels")
    parser.add_argument("--judges", help="judges to compare, separated by commas (all of them by default)")
    parser.add_argument("--group", help="column that says which rows belong together, such as one chat or question")
    parser.add_argument("--margin", type=float, default=2.0, help="points a smaller panel may be behind (2 by default)")
    parser.add_argument("--balanced", action="store_true", help="give every human label the same weight, however rare")
    parser.add_argument("--cases-out", metavar="FILE",
                        help="write the items where most judges disagree with the human label")
    parser.add_argument("--relabel-out", metavar="FILE",
                        help="write a blind list for a person: the items every judge objects to, mixed with others")
    parser.add_argument("--relabeled", metavar="FILE", help="that list with its label column filled in, to use its labels")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()
    if not 0 < args.margin < 50:
        fail("--margin is in points, so it must be above 0 and below 50.")
    data = load(read_rows(args.file), args)
    result = analyse(data, args.margin / 100, args.balanced)
    if args.cases_out:
        write_cases(args.cases_out, data)
    if args.relabel_out:
        write_relabel(args.relabel_out, data, result["against"])
    if args.json:
        names = data["judges"]
        for row in result["sizes"]:
            row["panel"] = [names[j] for j in row["panel"]]
        for pair in result["overlap"]["pairs"]:
            pair["judges"] = [names[j] for j in pair["judges"]]
        result["against"] = [data["items"][i] for i in result["against"]]
        print(json.dumps(result, indent=2))
    else:
        print(report(result, data, args.file), end="")


if __name__ == "__main__":
    main()
