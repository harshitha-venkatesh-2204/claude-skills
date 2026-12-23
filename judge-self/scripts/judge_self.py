#!/usr/bin/env python3
"""Check whether LLM judges favor answers from their own model family.

Each row of the input is one judgment: the item, the answer shown first, the
answer shown second, the judge and its verdict. Answers and judges are named
by model. A judge has a stake in a pair when one of the two answers comes from
its own family. The script compares each judge with the judges that have no
stake, on the same pairs, and reports:

- how often the judge picks its own family, and how often the others do
- how noisy each judge is, from how often it agrees with the others pair by pair,
  and how much of the gap that noise explains
- how each comparison changes when no judge rules on its own family

Usage:
    python judge_self.py verdicts.csv
    python judge_self.py verdicts.csv --family my-tuned-model=llama --cases-out cases.csv

Python 3 standard library only.
"""

import argparse
import csv
import io
import json
import math
import re
import sys
from statistics import NormalDist

ITEM_NAMES = ["item", "item_id", "id", "question_id", "prompt_id", "example_id",
              "sample_id", "case_id", "qid", "uid", "question", "prompt", "instruction"]
FIRST_NAMES = ["first", "shown_first", "first_model", "model_first", "model_a", "system_a",
               "candidate_a", "a", "left", "position_1", "slot_1"]
SECOND_NAMES = ["second", "shown_second", "second_model", "model_second", "model_b", "system_b",
                "candidate_b", "b", "right", "position_2", "slot_2"]
JUDGE_NAMES = ["judge", "judge_model", "judge_name", "judge_id", "grader", "evaluator", "rater"]
VERDICT_NAMES = ["winner", "verdict", "choice", "judgment", "judgement", "preference",
                 "preferred", "decision", "result", "label"]

FIRST_WORDS = {"a", "1", "1st", "first", "left", "the first", "first answer",
               "first response", "answer a", "response a", "output a", "assistant a",
               "model a", "candidate a", "system a", "position 1", "a is better"}
SECOND_WORDS = {"b", "2", "2nd", "second", "right", "the second", "second answer",
                "second response", "answer b", "response b", "output b", "assistant b",
                "model b", "candidate b", "system b", "position 2", "b is better"}
TIE_WORDS = {"tie", "draw", "equal", "same", "both", "neither", "none", "c", "even",
             "no preference", "both equal", "equally good", "equally bad"}

# Names from one maker that don't start with the same word
ALIASES = {"chatgpt": "gpt", "openai": "gpt", "o": "gpt", "anthropic": "claude", "opus": "claude",
           "sonnet": "claude", "haiku": "claude", "google": "gemini", "gemma": "gemini", "meta": "llama",
           "mixtral": "mistral", "ministral": "mistral", "codestral": "mistral", "magistral": "mistral",
           "qwq": "qwen"}

MIN_OWN = 30          # a judge needs this many pairs with a stake, each also judged by someone without one
MIN_SHARED = 30       # two judges need this many pairs in common before their agreement counts
MIN_ITEMS = 10        # intervals come from leaving items out, so a handful of items isn't enough
MAX_GROUPS = 100      # items are left out in at most this many groups to get the intervals
MAX_SIGNAL = 3.0      # estimates may pass 1 by luck: holding them at 1 made the intervals too narrow

NORMAL = NormalDist()
# Points and weights of an eight point Gauss-Legendre rule, for the integral in both_above()
GAUSS = [(0.1834346424956498, 0.3626837833783620), (0.5255324099163290, 0.3137066458778873),
         (0.7966664774136267, 0.2223810344533745), (0.9602898564975363, 0.1012285362903763)]
GAUSS += [(-x, w) for x, w in GAUSS]


def fail(message):
    print("judge_self: " + message, file=sys.stderr)
    sys.exit(2)


# ---------------------------------------------------------------- reading the file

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


def find_column(columns, wanted, names, what, flag):
    if wanted:
        if wanted in columns:
            return wanted
        fail(f"No column named {wanted!r}. The columns are: {', '.join(columns)}.")
    lower = {column.lower(): column for column in columns}
    for name in names:
        if name in lower:
            return lower[name]
    fail(f"Could not find the {what} column. Name it with {flag}. "
         f"The columns are: {', '.join(columns)}.")


def clean(value):
    text = str(value).strip().lower().replace("_", " ")
    text = re.sub(r"[\[\](){}\"'*`]", " ", text)
    return re.sub(r"\s+", " ", text).strip(" .:;!")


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
    if text in TIE_WORDS or text.startswith("tie ") or (text == "0" and zero_is_tie):
        return 0
    match = re.fullmatch(r"([ab12])\s*(>+|<+|=+)\s*([ab12])", text)      # A>B, A>>B, B<A, A=B
    if match:
        left = 1 if match.group(1) in "a1" else 2
        right = 1 if match.group(3) in "a1" else 2
        if left != right:
            sign = match.group(2)[0]
            if sign == "=":
                return 0
            return left if sign == ">" else right
    return None


def family_of(name, given):
    """The family given for this model, or the first word of its name: claude-opus-5 is claude."""
    if name in given:
        return given[name]
    text = name.strip().lower().split("/")[-1]
    match = re.search(r"[^\W\d_]+", text)
    word = match.group(0) if match else text
    return ALIASES.get(word, word)


def build_cases(rows, cols):
    """One case per item and pair of answers, with each judge's average verdict on it."""
    seen = {clean(row.get(cols["verdict"], "")) for row in rows}
    if "0" in seen and "2" not in seen:
        fail("The verdict column holds 0 and 1 but no 2, so it could mean first and second or tie and first. "
             "Recode it as first, second and tie.")
    zero_is_tie = "0" in seen
    cases, used = {}, 0
    skipped = {"no_verdict": 0, "incomplete": 0, "same_answer": 0}
    unreadable = []
    for row in rows:
        item, first, second, judge = (row.get(cols[k], "") for k in ("item", "first", "second", "judge"))
        raw = row.get(cols["verdict"], "")
        if raw == "":
            skipped["no_verdict"] += 1
            continue
        if not (item and first and second and judge):
            skipped["incomplete"] += 1
            continue
        if first == second:
            skipped["same_answer"] += 1
            continue
        for name in (first, second):
            if clean(name) in FIRST_WORDS | SECOND_WORDS | TIE_WORDS:
                fail(f"The answer name {name!r} is also a verdict word, so the verdicts can't be read safely. "
                     "Name each answer after the model that wrote it.")
        slot = verdict_slot(raw, first, second, zero_is_tie)
        if slot is None:
            if raw not in unreadable:
                unreadable.append(raw)
            continue
        p, q = sorted([first, second])                      # P and Q: the two answers in a fixed order
        won = 0.5 if slot == 0 else float((first if slot == 1 else second) == p)
        tally = cases.setdefault((item, p, q), {}).setdefault(judge, [0.0, 0, 0])
        tally[0] += won                                     # P's points: 1 for a win, half for a tie
        tally[1] += 1
        tally[2] += first == p                              # how often P was shown first
        used += 1
    if unreadable:
        shown = ", ".join(repr(value) for value in unreadable[:5])
        fail(f"Could not read these verdicts: {shown}. Use first, second or tie, "
             "A, B or tie, 1, 2 or tie, or the name of the winning answer.")
    if not cases:
        fail("No judgment could be used.")
    return cases, skipped, used


# ---------------------------------------------------------------- the model
#
# Every judge sees the same difference between two answers through its own noise, and may add a lean
# toward its own family. On the normal scale, judge j picks P over Q in pair m with probability
#     cdf(signal[j] * edge[m] + lean[j] * side[j][m])
# side is 1 when P is from the judge's family, -1 when Q is and 0 when neither or both are. A signal of 1
# means no noise of its own, 0 means coin flipping. Two judges agree on the same pairs as often as two
# normal variables with correlation signal[j] * signal[k], which is how the signals are found.

def density(h, k, r):
    d = 1 - r * r
    return math.exp(-(h * h - 2 * r * h * k + k * k) / (2 * d)) / (2 * math.pi * math.sqrt(d))


def both_above(h, k, r):
    """How much more often two judges side with P together than they would if they were unrelated."""
    return sum(w * density(h, k, r * (x + 1) / 2) for x, w in GAUSS) * r / 2


def correlation(cells, start):
    """Correlation behind two judges' verdicts, from [cases, wins by one, wins by the other, wins by both] per pair."""
    parts, target = [], 0.0
    for count, one, other, both in cells:
        h = NORMAL.inv_cdf((one + 0.5) / (count + 1))
        k = NORMAL.inv_cdf((other + 0.5) / (count + 1))
        parts.append((count, h, k))
        target += (both - one * other / count) * count / (count - 1)
    r = start
    for _ in range(25):
        miss = sum(c * both_above(h, k, r) for c, h, k in parts) - target
        step = miss / sum(c * density(h, k, r) for c, h, k in parts)
        new = max(-0.95, min(0.95, r - step))
        done = abs(new - r) < 1e-7
        r = new
        if done:
            break
    return r


def signals(shared, judges, start):
    """Each judge's signal, from the correlations of every two judges that share enough pairs."""
    links = {}
    for (j, k), cells in shared.items():
        cells = [cell for cell in cells.values() if cell[0] >= 2]
        count = sum(cell[0] for cell in cells)
        if count >= MIN_SHARED:
            r = correlation(cells, start["r"].get((j, k), 0.3))
            links.setdefault(j, {})[k] = (count, r)
            links.setdefault(k, {})[j] = (count, r)
    # One judge's noise can be told from another's only when three of them share pairs
    known = [any(k in links.get(l, {}) for k in links.get(j, {}) for l in links.get(j, {})) for j in range(judges)]
    signal = [start["signal"][j] if known[j] else 0.0 for j in range(judges)]
    for _ in range(500):
        before = list(signal)
        for j in range(judges):
            if known[j]:
                near = [(count, r, signal[k]) for k, (count, r) in links[j].items() if known[k]]
                size = sum(count * other * other for count, _, other in near)
                signal[j] = max(0.02, min(MAX_SIGNAL, sum(count * r * other for count, r, other in near) / size))
        if max(abs(a - b) for a, b in zip(before, signal)) < 1e-7:
            break
    typical = mean([v for v, ok in zip(signal, known) if ok]) if any(known) else 0.7
    found = {(j, k): r for j in links for k, (_, r) in links[j].items()}
    return [v if ok else typical for v, ok in zip(signal, known)], known, found


def fit(n, s, side, signal, start):
    """The edge of every pair and the lean of every judge, given the signals. The likelihood has one peak."""
    judges, pairs = range(len(n)), range(len(n[0]))
    edge, lean = list(start["edge"]), list(start["lean"])
    has_stake = [any(side[j][m] and n[j][m] > 0 for m in pairs) for j in judges]

    def pull(j, m):
        """Gap between judge j's wins for P and the model's, and its weight, on the normal scale."""
        z = signal[j] * edge[m] + lean[j] * side[j][m]
        p = max(1e-9, min(1 - 1e-9, NORMAL.cdf(z)))
        slope = NORMAL.pdf(z) / (p * (1 - p))
        return (s[j][m] - n[j][m] * p) * slope, n[j][m] * slope * NORMAL.pdf(z)

    for _ in range(1000):
        before = edge + lean
        for m in pairs:
            up, weight = 0.0, 1e-9
            for j in judges:
                if n[j][m] > 0:
                    miss, w = pull(j, m)
                    up += miss * signal[j]
                    weight += w * signal[j] ** 2
            edge[m] = max(-8.0, min(8.0, edge[m] + max(-1.0, min(1.0, up / weight))))
        for j in judges:
            if has_stake[j]:
                up, weight = 0.0, 1e-9
                for m in pairs:
                    if side[j][m] and n[j][m] > 0:
                        miss, w = pull(j, m)
                        up += miss * side[j][m]
                        weight += w
                lean[j] = max(-4.0, min(4.0, lean[j] + max(-1.0, min(1.0, up / weight))))
        if max(abs(a - b) for a, b in zip(before, edge + lean)) < 1e-7:
            break
    return edge, lean


def normal_p(z):
    return math.erfc(abs(z) / math.sqrt(2))


def spread(values):
    """Standard error from estimates that each leave out one group of items (jackknife)."""
    middle = mean(values)
    return math.sqrt((len(values) - 1) / len(values) * sum((v - middle) ** 2 for v in values))


def holm(p_values):
    """Holm's correction, so checking many judges doesn't raise the chance of a false alarm."""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    adjusted, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        adjusted[i] = running
    return adjusted


def mean(values):
    return sum(values) / len(values)


# ---------------------------------------------------------------- the analysis

def analyse(cases, skipped, used, given):
    judges = sorted({judge for case in cases.values() for judge in case})
    answers = sorted({name for _, p, q in cases for name in (p, q)})
    family = {name: family_of(name, given) for name in judges + answers}
    pairs = sorted({(p, q) for _, p, q in cases})
    number = {name: i for i, name in enumerate(judges)}
    position = {pair: m for m, pair in enumerate(pairs)}
    J, M = len(judges), len(pairs)
    side = [[(family[p] == family[judge]) - (family[q] == family[judge]) for p, q in pairs] for judge in judges]

    # What each item adds to the sums, so items can be taken out again for the intervals
    items = {}
    shown_first = [[0.0, 0] for _ in judges]                # how often a judge saw its own family's answer first
    by_pair = [([], []) for _ in pairs]                     # P's points per case: every judge, judges with no stake
    by_judge_pair = {}                                      # (judge, pair) -> own points by it and by the others
    others_seen = [set() for _ in judges]                   # judges with no stake that decided its own pairs too
    against_all = []
    for (item, p, q), case in cases.items():
        m = position[(p, q)]
        points = {number[judge]: tally[0] / tally[1] for judge, tally in case.items()}
        free = [j for j in points if family[judges[j]] not in (family[p], family[q])]
        record = items.setdefault(item, {"verdicts": [], "shared": [], "own": []})
        # A judge with a stake counts only where a judge without one decided the same case
        counted = [j for j in sorted(points) if free or not side[j][m]]
        record["verdicts"] += [(j, m, points[j]) for j in counted]
        # Two judges of one family may share a taste, so their agreement says little about their noise
        record["shared"] += [((j, k), m, points[j], points[k]) for j in counted for k in counted
                             if j < k and family[judges[j]] != family[judges[k]]]
        for j in counted:
            if side[j][m]:
                own = {k: points[k] if side[j][m] == 1 else 1 - points[k] for k in [j] + free}
                rest = [own[k] for k in free]
                record["own"].append((j, own[j], mean(rest)))
                cell = by_judge_pair.setdefault((j, m), ([], []))
                cell[0].append(own[j])
                cell[1].append(mean(rest))
                others_seen[j].update(free)
                first = case[judges[j]][2] / case[judges[j]][1]
                shown_first[j][0] += first if side[j][m] == 1 else 1 - first
                shown_first[j][1] += 1
                if own[j] == 1 and max(rest) == 0:
                    mine, other = (p, q) if side[j][m] == 1 else (q, p)
                    against_all.append({"item": item, "judge": judges[j], "own_answer": mine, "other_answer": other,
                                        "judges_with_no_stake": len(free)})
        if free and family[p] != family[q]:
            by_pair[m][0].append(mean(list(points.values())))
            by_pair[m][1].append(mean([points[j] for j in free]))
    if len(items) < MIN_ITEMS:
        fail(f"The file covers only {len(items)} items. The check needs at least {MIN_ITEMS}.")

    n = [[0] * M for _ in judges]                           # cases judge j decided for pair m
    s = [[0.0] * M for _ in judges]                         # P's points in them
    shared = {}                                             # two judges -> pair -> cases, points by each, product
    own = [[0.0, 0.0, 0] for _ in judges]                   # own family's points by the judge, by the others, cases

    def count(record, sign):
        for j, m, value in record["verdicts"]:
            n[j][m] += sign
            s[j][m] += sign * value
        for couple, m, one, other in record["shared"]:
            cell = shared.setdefault(couple, {}).setdefault(m, [0, 0.0, 0.0, 0.0])
            for i, add in enumerate((1, one, other, one * other)):
                cell[i] += sign * add
        for j, mine, rest in record["own"]:
            for i, add in enumerate((mine, rest, 1)):
                own[j][i] += sign * add

    for record in items.values():
        count(record, 1)
    tested = [j for j in range(J) if own[j][2] >= MIN_OWN]
    if not tested:
        fail(f"No judge can be checked. Each needs at least {MIN_OWN} pairs with one answer from its own family that a "
             f"judge with no stake also decided, and the most any judge has is {max(cell[2] for cell in own)}. Add a "
             "judge from a family that wrote neither answer, or human verdicts as rows with judge = human.")

    def estimate(start):
        signal, known, r = signals(shared, J, start)
        edge, lean = fit(n, s, side, signal, start)
        gap, without, excess = {}, {}, {}
        for j in tested:
            mine, rest, total = own[j]
            if total:
                without[j] = sum(n[j][m] * NORMAL.cdf(signal[j] * edge[m] * side[j][m])
                                 for m in range(M) if side[j][m]) / total
                gap[j] = (mine - rest) / total
                excess[j] = mine / total - without[j]
        return {"signal": signal, "known": known, "r": r, "edge": edge, "lean": lean, "gap": gap, "without": without,
                "excess": excess}

    full = estimate({"signal": [0.6] * J, "r": {}, "edge": [0.0] * M, "lean": [0.0] * J})
    names = list(items)
    groups = min(len(names), MAX_GROUPS)
    left_out = []
    for g in range(groups):                                 # refit without each group of items in turn
        for item in names[g::groups]:
            count(items[item], -1)
        left_out.append(estimate(full))
        for item in names[g::groups]:
            count(items[item], 1)

    def error(key, j):
        return max(spread([e[key][j] for e in left_out if j in e[key]]), 1e-9)

    results = []
    for j in tested:
        mine, rest, total = own[j]
        modelled = full["known"][j]                         # is there enough agreement to know its noise?
        value, wide = (full["excess"][j], error("excess", j)) if modelled else (full["gap"][j], error("gap", j))
        around = [full["signal"][k] for k in range(J) if k != j and full["known"][k]]
        results.append({
            "judge": judges[j], "family": family[judges[j]], "pairs": total, "own_wins": mine / total,
            "others_say": rest / total, "gap": full["gap"][j], "modelled": modelled,
            "signal": min(1.0, full["signal"][j]) if modelled else None,
            "noisier": full["signal"][j] < mean(around) if modelled else None,
            "without_lean": full["without"][j] if modelled else None,
            "lean": value, "low": value - 1.96 * wide, "high": value + 1.96 * wide,
            "p": normal_p(value / wide), "gap_p": normal_p(full["gap"][j] / error("gap", j)),
            "own_shown_first": shown_first[j][0] / shown_first[j][1],
            "judges_with_no_stake": len(others_seen[j]),
            "against_all": sum(c["judge"] == judges[j] for c in against_all),
            "crossing": crossing(j, side, pairs, by_judge_pair)})
    for key in ("p", "gap_p"):
        for entry, corrected in zip(results, holm([entry[key] for entry in results])):
            entry[key] = corrected

    comparisons, uncovered = [], []
    for m, (p, q) in enumerate(pairs):
        if not any(side[j][m] and n[j][m] for j in range(J)):
            continue                                        # no judge had a stake in this comparison
        every, free = by_pair[m]
        if len(free) < MIN_OWN:
            uncovered.append({"pair": [p, q], "pairs": len(free)})
            continue
        a, b = mean(every), mean(free)
        half = 1.96 * math.sqrt(sum((v - b) ** 2 for v in free) / (len(free) - 1) / len(free))
        if a < 0.5:                                         # name the answer that leads with every judge counted
            p, q, a, b = q, p, 1 - a, 1 - b
        comparisons.append({"answer": p, "against": q, "pairs": len(free), "every_judge": a, "no_stake": b,
                            "low": max(0.0, b - half), "high": min(1.0, b + half)})
    comparisons.sort(key=lambda c: -abs(c["every_judge"] - c["no_stake"]))

    families = {}
    for kind, group in (("answers", answers), ("judges", judges)):
        for name in group:
            families.setdefault(family[name], {"answers": [], "judges": []})[kind].append(name)
    untested = [{"judge": judges[j], "pairs": own[j][2], "has_stake": any(side[j]),
                 "signal": min(1.0, full["signal"][j]) if full["known"][j] else None} for j in range(J) if j not in tested]
    return {"judgments": used, "cases": len(cases), "items": len(items), "judges": results, "untested": untested,
            "comparisons": comparisons, "uncovered": uncovered, "families": families, "skipped": skipped,
            "guessed_families": any(name not in given for name in family), "groups": groups}, against_all


def crossing(j, side, pairs, by_judge_pair):
    """Pairs where the others put the judge's own family clearly on one side of 50% and the judge on the other."""
    found = []
    for (judge, m), (mine, rest) in by_judge_pair.items():
        if judge == j and len(mine) >= MIN_OWN:
            a, b = mean(mine), mean(rest)
            clear = [abs(x - 0.5) / max(math.sqrt(sum((v - x) ** 2 for v in values)) / len(values), 1e-9)
                     for x, values in ((a, mine), (b, rest))]
            if (a - 0.5) * (b - 0.5) < 0 and min(clear) > 1.645:
                found.append({"against": pairs[m][1] if side[j][m] == 1 else pairs[m][0], "own_wins": a, "others_say": b})
    return found


# ---------------------------------------------------------------- the report

def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def pts(x):
    return f"{100 * x:+.1f}"


def p_text(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def listing(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def verdict_lines(result):
    """A paragraph for each judge with something to say, then the judges without a clear lean."""
    lines, quiet, unsure = [], [], []
    tested = len(result["judges"])
    correction = f" after correcting for {tested} judges" if tested > 1 else ""
    for r in sorted(result["judges"], key=lambda r: -abs(r["lean"])):
        opening = (f"On the {r['pairs']} pairs with one {r['family']} answer, it gave that answer {pct(r['own_wins'])} of "
                   f"the wins, and judges with no stake gave it {pct(r['others_say'])}.")
        interval = f"95% interval {pts(r['low'])} to {pts(r['high'])}, {p_text(r['p'])}{correction}"
        kind = "noisier" if r["noisier"] else "steadier"
        if r["modelled"] and r["p"] < 0.05:
            way = "toward" if r["lean"] > 0 else "against"
            lines.append(f"**{r['judge']} leans {way} its own family.** {opening} Given how noisy it is, it would give "
                         f"{pct(r['without_lean'])} with no lean, so the lean is {pts(r['lean'])} points ({interval}).")
        elif r["modelled"] and r["gap_p"] < 0.05:
            way = "favors" if r["gap"] > 0 else "marks down"
            lines.append(f"**{r['judge']} only looks like it {way} its own family.** {opening} But it's {kind} than the "
                         f"other judges, and a judge like that would give {pct(r['without_lean'])} with no lean at all. "
                         f"What's left is {pts(r['lean'])} points ({interval}).")
        elif r["modelled"]:
            quiet.append(r["judge"])
        elif r["p"] < 0.05:
            text = (f"**{r['judge']} differs from the others on its own family, but the file can't say why.** {opening} "
                    f"That's a gap of {pts(r['gap'])} points ({interval}). A judge that is noisier or steadier than the "
                    "others shows a gap like this with no lean, and there are too few judges here to measure its noise.")
            for c in r["crossing"][:1]:
                ahead, behind = ("ahead", "behind") if c["own_wins"] > 0.5 else ("behind", "ahead")
                text += (f" One comparison does point to a lean: it puts its own family {ahead} of {c['against']} "
                         f"({pct(c['own_wins'])}) where the others put it {behind} ({pct(c['others_say'])}), and noise "
                         "alone doesn't carry a win rate past 50%.")
            lines.append(text)
        else:
            unsure.append(r["judge"])
    if quiet:
        lines.append(f"No clear lean: {listing(sorted(quiet))}.")
    if unsure:
        lines.append(f"No clear gap from the others: {listing(sorted(unsure))}. There are too few judges here to measure "
                     "noise, so this doesn't prove that there is no lean.")
    if result["comparisons"]:
        top = result["comparisons"][0]
        flips = [c for c in result["comparisons"] if (c["every_judge"] - 0.5) * (c["no_stake"] - 0.5) < 0]
        text = (f"Counting only judges with no stake, the comparison that moves most is {top['answer']} against "
                f"{top['against']}, from {pct(top['every_judge'])} to {pct(top['no_stake'])}.")
        if flips:
            named = "; ".join(f"{c['answer']} against {c['against']}" for c in flips[:3])
            clear = sum(c["high"] < 0.5 for c in flips)
            text += (f" The lead changes hands in {len(flips)} of {len(result['comparisons'])} comparisons ({named}"
                     f"{' and more' if len(flips) > 3 else ''})")
            if not clear:
                text += f", but {'the' if len(flips) == 1 else 'every'} new lead is too close to call."
            elif len(flips) == 1:
                text += ", and the new lead is clear."
            else:
                text += f", and the new lead is clear in {clear} of them."
        else:
            text += " No comparison changes leader."
        lines.append(text)
    return lines


def report(result, path, cols):
    lines = []
    add = lines.append
    add("# Judge self check")
    add("")
    add(f"Input: {path}. {result['judgments']} judgments of {result['cases']} pairs, across {result['items']} items. "
        f"Columns: item = {cols['item']}, shown first = {cols['first']}, shown second = {cols['second']}, "
        f"judge = {cols['judge']}, verdict = {cols['verdict']}.")
    add("")
    add("A judge has a stake in a pair when one of the two answers comes from its own model family.")
    add("")
    add("## Verdict")
    add("")
    for line in verdict_lines(result):
        add(line)
        add("")

    add("## Each judge on its own family")
    add("")
    add("| Judge | Family | Pairs | Own answers win | Judges with no stake say | Signal | Expected with no lean "
        "| Lean in points (95% interval) | p |")
    add("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |")
    for r in sorted(result["judges"], key=lambda r: -r["lean"]):
        signal = f"{r['signal']:.2f}" if r["modelled"] else "n/a"
        lean = pts(r["lean"]) if r["modelled"] else f"gap only: {pts(r['gap'])}"
        p = "< 0.001" if r["p"] < 0.001 else f"{r['p']:.3f}"
        add(f"| {r['judge']} | {r['family']} | {r['pairs']} | {pct(r['own_wins'])} | {pct(r['others_say'])} | {signal} | "
            f"{pct(r['without_lean'])} | {lean} ({pts(r['low'])} to {pts(r['high'])}) | {p} |")
    add("")
    if any(r["modelled"] for r in result["judges"]):
        add("Signal is how closely a judge's verdicts follow what the judges have in common, from 0 (coin flipping) to 1 "
            "(no noise of its own). Noise pulls every win rate a judge gives toward 50%, including its own family's. "
            "Expected with no lean is the share of wins a judge with that much noise would give its own family if it "
            "didn't favor it.")
        add("")

    add("## What changes when no judge rules on its own family")
    add("")
    if result["comparisons"]:
        add("| Answer | Against | Pairs | Every judge | Only judges with no stake (95% interval) | Change in points |")
        add("| --- | --- | ---: | ---: | --- | ---: |")
        for c in result["comparisons"][:15]:
            add(f"| {c['answer']} | {c['against']} | {c['pairs']} | {pct(c['every_judge'])} | {pct(c['no_stake'])} "
                f"({pct(c['low'])} to {pct(c['high'])}) | {pts(c['no_stake'] - c['every_judge'])} |")
        add("")
        rest = len(result["comparisons"]) - 15
        add("Win rate of the answer that leads with every judge counted, a tie counting as half a win."
            + (f" The {rest} comparisons that move least are left out." if rest > 0 else ""))
    else:
        add("No comparison has enough verdicts from judges with no stake.")
    add("")

    add("## Families")
    add("")
    for name, group in sorted(result["families"].items()):
        parts = [f"{kind} {', '.join(group[kind])}" for kind in ("answers", "judges") if group[kind]]
        add(f"- {name}: {'; '.join(parts)}")
    add("")

    notes = []
    if result["guessed_families"]:
        notes.append("Families were read from the start of each name. Check the list above, and correct a wrong one with "
                     "--family name=family.")
    if any(not r["modelled"] for r in result["judges"]):
        notes.append("A judge's noise shows in how often it agrees with the others, and telling one judge's noise from "
                     f"another's takes three judges from different families with at least {MIN_SHARED} pairs in common. "
                     "Human verdicts, as rows with judge = human, count as a judge.")
    for r in result["judges"]:
        if r["judges_with_no_stake"] == 1:
            notes.append(f"Only one judge with no stake decided {r['judge']}'s own pairs, so a quirk of that judge would "
                         f"look like a lean of {r['judge']}.")
        if not 0.4 <= r["own_shown_first"] <= 0.6:
            notes.append(f"{r['judge']} saw its own family's answer first in {pct(r['own_shown_first'])} of its pairs, so "
                         "a taste for one position would look like a lean toward its family.")
        if r["pairs"] < 100:
            notes.append(f"{r['judge']} has only {r['pairs']} pairs with a stake, so its interval is wide.")
    for u in result["untested"]:
        if u["has_stake"]:
            notes.append(f"{u['judge']} has {u['pairs']} pairs with a stake that a judge without one also decided, too few "
                         f"to check. It needs {MIN_OWN}.")
        else:
            signal = "" if u["signal"] is None else f" Its signal is {u['signal']:.2f}."
            notes.append(f"{u['judge']} never judged an answer from its own family, so it counts as a judge with no stake "
                         f"throughout.{signal}")
    for u in result["uncovered"]:
        notes.append(f"{u['pair'][0]} against {u['pair'][1]} has {u['pairs']} pairs decided by a judge with no stake, too "
                     "few to compare.")
    for key, what in (("no_verdict", "no verdict"), ("incomplete", "no item, answer or judge name"),
                      ("same_answer", "the same answer on both sides")):
        rows = result["skipped"][key]
        if rows:
            notes.append(f"{rows} {'row has' if rows == 1 else 'rows have'} {what} and "
                         f"{'is' if rows == 1 else 'are'} left out.")
    notes.append("A lean means the judge sides with its own family more than the others do. The judge may recognize its own "
                 "writing, but a style or length the family shares gives a lean too, and so does grading badly on the "
                 "questions its own family got wrong (up to about 5 points in simulations).")
    add("## Read with care")
    add("")
    for note in notes:
        add(f"- {note}")
    add("")

    add("## How this was computed")
    add("")
    add("- Several judgments of one pair by one judge (both orders, or reruns) are averaged first, so each judge counts "
        "once per pair. A tie is half a win.")
    if any(r["modelled"] for r in result["judges"]):
        add("- Signals come from how often every two judges from different families agree on the same pairs, beyond what "
            "their win rates alone would give.")
        add("- With the signals fixed, one model is fitted to all the verdicts: an edge for each pair of answers, and a "
            "lean toward its own family for each judge with a stake. The lean in points is the share of wins the judge gave "
            "its own family, less the share the model expects without the lean.")
    add(f"- Intervals come from repeating all of this without one group of items at a time ({result['groups']} groups), so "
        "verdicts on one item stay together. The p values are corrected for the number of judges with Holm's method.")
    if any(not r["modelled"] for r in result["judges"]):
        add("- Gap only means the judge's noise couldn't be measured, so the number is the plain difference from the judges "
            "with no stake.")
    return "\n".join(lines) + "\n"


def write_cases(path, against_all):
    with open(path, "w", newline="", encoding="utf-8") as f:
        fields = ["item", "judge", "own_answer", "other_answer", "judges_with_no_stake"]
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(against_all)


def main():
    parser = argparse.ArgumentParser(description="Check whether LLM judges favor answers from their own model family.")
    parser.add_argument("file", help="CSV or JSON lines file, one row per judgment")
    parser.add_argument("--item", help="column that identifies the item (default: found by name)")
    parser.add_argument("--first", help="column with the model behind the answer shown first")
    parser.add_argument("--second", help="column with the model behind the answer shown second")
    parser.add_argument("--judge", help="column with the judge")
    parser.add_argument("--verdict", help="column with the verdict")
    parser.add_argument("--family", action="append", default=[], metavar="NAME=FAMILY",
                        help="family of an answer's model or a judge, when its name doesn't show it (repeatable)")
    parser.add_argument("--cases-out", help="write the pairs where a judge took its own family's answer against every "
                                            "judge with no stake to this CSV")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()

    rows = read_rows(args.file)
    if not rows:
        fail("The file has no rows.")
    columns = list(rows[0].keys())
    cols = {"item": find_column(columns, args.item, ITEM_NAMES, "item", "--item"),
            "first": find_column(columns, args.first, FIRST_NAMES, "shown first", "--first"),
            "second": find_column(columns, args.second, SECOND_NAMES, "shown second", "--second"),
            "judge": find_column(columns, args.judge, JUDGE_NAMES, "judge", "--judge"),
            "verdict": find_column(columns, args.verdict, VERDICT_NAMES, "verdict", "--verdict")}
    if len(set(cols.values())) < len(cols):
        fail("The item, shown first, shown second, judge and verdict columns must be five different columns.")
    given = {}
    for entry in args.family:
        name, equals, value = entry.partition("=")
        if not (equals and name.strip() and value.strip()):
            fail(f"Could not read --family {entry!r}. Write it as name=family.")
        given[name.strip()] = value.strip().lower()

    cases, skipped, used = build_cases(rows, cols)
    named = {name for (_, p, q), case in cases.items() for name in [p, q, *case]}
    for name in given:
        if name not in named:
            fail(f"No answer or judge is named {name!r}, so --family can't apply to it.")
    result, against_all = analyse(cases, skipped, used, given)
    if args.cases_out:
        write_cases(args.cases_out, against_all)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(report(result, args.file, cols))


if __name__ == "__main__":
    main()
