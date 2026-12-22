#!/usr/bin/env python3
"""Check whether an LLM judge's pairwise verdicts follow answer length.

Each row of the input is one judgment: the item, the answer shown first, the
answer shown second, the judge's verdict, and the length of each answer (or
its text, so the script can count words). The script reports:

- how often the judge picked the longer answer, overall and by how much longer
- how that compares with human verdicts on the same pairs, when the file has them
- each comparison's win rate at equal length, from a logistic fit on the
  length ratio, the idea behind length-controlled AlpacaEval
- which answers tend to be the longer ones

Usage:
    python judge_length.py verdicts.csv
    python judge_length.py verdicts.csv --human human_winner

Python 3 standard library only.
"""

import argparse
import csv
import io
import json
import math
import random
import re
import statistics
import sys
from operator import itemgetter

ITEM_NAMES = ["item", "item_id", "id", "question_id", "prompt_id", "example_id",
              "sample_id", "case_id", "qid", "uid", "question", "prompt", "instruction"]
FIRST_NAMES = ["first", "shown_first", "first_model", "model_first", "model_a", "system_a",
               "candidate_a", "a", "left", "position_1", "slot_1"]
SECOND_NAMES = ["second", "shown_second", "second_model", "model_second", "model_b", "system_b",
                "candidate_b", "b", "right", "position_2", "slot_2"]
VERDICT_NAMES = ["winner", "verdict", "choice", "judgment", "judgement", "preference",
                 "preferred", "decision", "result", "label"]
HUMAN_NAMES = ["human", "human_winner", "human_verdict", "human_choice", "human_preference",
               "human_label", "gold", "gold_winner", "gold_label", "reference_winner"]
FIRST_LENGTH_NAMES = ["first_length", "first_len", "first_words", "first_tokens", "first_chars",
                      "length_first", "len_first", "length_a", "len_a", "words_a", "tokens_a",
                      "chars_a", "a_length", "a_len", "a_words", "a_tokens"]
SECOND_LENGTH_NAMES = ["second_length", "second_len", "second_words", "second_tokens", "second_chars",
                       "length_second", "len_second", "length_b", "len_b", "words_b", "tokens_b",
                       "chars_b", "b_length", "b_len", "b_words", "b_tokens"]
FIRST_TEXT_NAMES = ["first_text", "text_first", "first_answer", "first_response", "first_output",
                    "response_a", "output_a", "answer_a", "text_a", "completion_a", "a_text"]
SECOND_TEXT_NAMES = ["second_text", "text_second", "second_answer", "second_response", "second_output",
                     "response_b", "output_b", "answer_b", "text_b", "completion_b", "b_text"]

FIRST_WORDS = {"a", "1", "1st", "first", "left", "the first", "first answer",
               "first response", "answer a", "response a", "output a", "assistant a",
               "model a", "candidate a", "system a", "position 1", "a is better"}
SECOND_WORDS = {"b", "2", "2nd", "second", "right", "the second", "second answer",
                "second response", "answer b", "response b", "output b", "assistant b",
                "model b", "candidate b", "system b", "position 2", "b is better"}
TIE_WORDS = {"tie", "draw", "equal", "same", "both", "neither", "none", "c", "even",
             "no preference", "both equal", "equally good", "equally bad"}

BANDS = [(1.0, 1.25, "Under 1.25 times as long"), (1.25, 1.5, "1.25 to 1.5 times"),
         (1.5, 2.0, "1.5 to 2 times"), (2.0, math.inf, "2 times or more")]
MIN_JUDGMENTS = 20          # fewer usable judgments than this, and the check stops
MIN_FIT = 20                # a comparison needs this many judgments for the equal length fit
RIDGE = 0.01                # small penalty that keeps the fit finite when length predicts every verdict
DEFAULT_RESAMPLES = 2000
MIN_RESAMPLES = 500
WORK_BUDGET = 10_000_000    # most draws one bootstrap may make; very large files get fewer resamples


def fail(message):
    print("judge_length: " + message, file=sys.stderr)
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
    if text in TIE_WORDS or text.startswith("tie ") or (text == "0" and zero_is_tie):
        return 0                    # "tie (bothbad)" from arena style files reads as a tie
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


def zero_means_tie(rows, column, what):
    """0 means a tie only when 1 and 2 also appear; 0 and 1 alone could mean first and second."""
    seen = {clean(row.get(column, "")) for row in rows}
    if "0" in seen and "2" not in seen:
        fail(f"The {what} column holds 0 and 1 but no 2, so it could mean first and second or tie and first. "
             "Recode it as first, second and tie.")
    return "0" in seen


def word_count(text, chars):
    return len(text) if chars else len(text.split())


def build_judgments(rows, cols, chars):
    judgments = []
    skipped = {"no_verdict": 0, "incomplete": 0, "same_answer": 0, "no_length": 0}
    unreadable, bad_lengths = [], []
    zero_tie = zero_means_tie(rows, cols["verdict"], "verdict")
    human_zero_tie = zero_means_tie(rows, cols["human"], "human verdict") if cols["human"] else False
    for row in rows:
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
        if cols["first_length"]:
            texts = (row.get(cols["first_length"], ""), row.get(cols["second_length"], ""))
            if "" in texts:
                skipped["no_length"] += 1
                continue
            try:
                lengths = [float(text) for text in texts]
            except ValueError:
                bad_lengths.extend(t for t in texts if not re.fullmatch(r"\s*-?[\d.]+\s*", t))
                continue
            if min(lengths) < 0:
                bad_lengths.extend(t for t in texts if float(t) < 0)
                continue
        else:
            lengths = [word_count(row.get(cols["first_text"], ""), chars),
                       word_count(row.get(cols["second_text"], ""), chars)]
        slot = verdict_slot(raw, first, second, zero_tie)
        if slot is None:
            if raw not in unreadable:
                unreadable.append(raw)
            continue
        human = None
        if cols["human"] and row.get(cols["human"], "") != "":
            human = verdict_slot(row[cols["human"]], first, second, human_zero_tie)
            if human is None:
                if row[cols["human"]] not in unreadable:
                    unreadable.append(row[cols["human"]])
                continue
        judgments.append({"item": item, "first": first, "second": second, "slot": slot, "human": human,
                          "len1": lengths[0], "len2": lengths[1]})
    if bad_lengths:
        shown = ", ".join(repr(value) for value in bad_lengths[:5])
        fail(f"Could not read these lengths: {shown}. Lengths must be numbers of zero or more.")
    if unreadable:
        shown = ", ".join(repr(value) for value in unreadable[:5])
        fail(f"Could not read these verdicts: {shown}. Use first, second or tie, "
             "A, B or tie, 1, 2 or tie, or the name of the winning answer.")
    return judgments, skipped


def longer_slot(j):
    """1 if the answer shown first is longer, 2 if the second is, 0 if they are the same length."""
    if j["len1"] > j["len2"]:
        return 1
    if j["len2"] > j["len1"]:
        return 2
    return 0


def length_ratio(j):
    """How many times longer the longer answer is. An empty answer against any other counts as infinite."""
    short, long_ = sorted([j["len1"], j["len2"]])
    return long_ / short if short > 0 else math.inf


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


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def normal_p(z):
    """Two-sided p-value of a standard normal z."""
    return math.erfc(abs(z) / math.sqrt(2))


def fit_equal_length(points):
    """Logistic fit of outcome y (1 win, 0.5 tie, 0 loss) on x = log length ratio.

    points: (item, x, y). Returns the intercept a, slope b and their covariance,
    a sandwich estimate clustered by item, so judgments of one item count together.
    """
    a = b = 0.0
    for _ in range(100):
        ga = gb = haa = hab = hbb = 0.0
        for _, x, y in points:
            p = sigmoid(a + b * x)
            ga += y - p
            gb += (y - p) * x
            w = p * (1 - p)
            haa += w
            hab += w * x
            hbb += w * x * x
        ga -= RIDGE * a
        gb -= RIDGE * b
        haa += RIDGE
        hbb += RIDGE
        det = haa * hbb - hab * hab
        step_a = (hbb * ga - hab * gb) / det
        step_b = (haa * gb - hab * ga) / det
        a += step_a
        b += step_b
        if abs(step_a) + abs(step_b) < 1e-10:
            break
    # Recompute the curvature at the solution, then the score of each item
    haa = hab = hbb = 0.0
    scores = {}
    for item, x, y in points:
        p = sigmoid(a + b * x)
        w = p * (1 - p)
        haa += w
        hab += w * x
        hbb += w * x * x
        s = scores.setdefault(item, [0.0, 0.0])
        s[0] += y - p
        s[1] += (y - p) * x
    haa += RIDGE
    hbb += RIDGE
    det = haa * hbb - hab * hab
    inv = [[hbb / det, -hab / det], [-hab / det, haa / det]]
    g = len(scores)
    scale = g / (g - 1) if g > 1 else 1.0
    meat = [[0.0, 0.0], [0.0, 0.0]]
    for s0, s1 in scores.values():
        meat[0][0] += s0 * s0
        meat[0][1] += s0 * s1
        meat[1][1] += s1 * s1
    meat[1][0] = meat[0][1]
    cov = [[0.0, 0.0], [0.0, 0.0]]
    for i in range(2):
        for k in range(2):
            cov[i][k] = scale * sum(inv[i][m] * meat[m][n] * inv[n][k] for m in range(2) for n in range(2))
    return a, b, cov


def analyse(judgments, skipped, resamples, seed):
    rng = random.Random(seed)
    if len(judgments) < MIN_JUDGMENTS:
        fail(f"Only {len(judgments)} judgments could be used. The check needs at least {MIN_JUDGMENTS}.")

    # How often the judge picked the longer answer
    per_item = {}
    bands = [{"name": name, "verdicts": 0, "longer": 0, "human": 0, "human_longer": 0} for _, _, name in BANDS]
    equal = ties = shown_first_longer = 0
    for j in judgments:
        longer = longer_slot(j)
        if longer == 0:
            equal += 1
            continue
        shown_first_longer += longer == 1
        band = next(b for (low, high, _), b in zip(BANDS, bands) if low <= length_ratio(j) < high)
        if j["slot"] == 0:
            ties += 1
        else:
            tally = per_item.setdefault(j["item"], [0, 0])
            tally[0] += j["slot"] == longer
            tally[1] += 1
            band["verdicts"] += 1
            band["longer"] += j["slot"] == longer
        if j["human"] in (1, 2):
            band["human"] += 1
            band["human_longer"] += j["human"] == longer
    decisive = sum(t[1] for t in per_item.values())
    if decisive == 0:
        fail("No verdict picked a winner between two answers of different lengths, so there is nothing to measure.")
    longer_wins = sum(t[0] for t in per_item.values())
    low, high, share_reps = bootstrap([tuple(t) for t in per_item.values()], ratio_of_sums, resamples, rng)
    differ = len(judgments) - equal

    # The same pairs as judged by humans
    human = None
    labelled = [j for j in judgments if j["human"] is not None]
    if labelled:
        agree = sum(j["human"] == j["slot"] for j in labelled)
        paired, by_item = [], {}
        for j in labelled:
            longer = longer_slot(j)
            if longer and j["slot"] and j["human"]:
                pick = (int(j["slot"] == longer), int(j["human"] == longer))
                paired.append(pick)
                tally = by_item.setdefault(j["item"], [0, 0, 0])
                tally[0] += pick[0] - pick[1]
                tally[1] += 1
        human = {"labelled": len(labelled), "agree": agree, "agree_share": agree / len(labelled),
                 "paired": len(paired)}
        if paired:
            judge_longer = sum(p[0] for p in paired)
            human_longer = sum(p[1] for p in paired)
            judge_only = sum(p[0] and not p[1] for p in paired)      # judge took the longer, humans the shorter
            human_only = sum(p[1] and not p[0] for p in paired)
            gap_low, gap_high, reps = bootstrap([(t[0], t[1]) for t in by_item.values()], ratio_of_sums,
                                                resamples, rng)
            human.update({"judge_longer": judge_longer / len(paired), "human_longer": human_longer / len(paired),
                          "gap": (judge_longer - human_longer) / len(paired), "gap_low": gap_low,
                          "gap_high": gap_high, "judge_only": judge_only, "human_only": human_only,
                          "p": binom_two_sided(judge_only, judge_only + human_only), "resamples": reps})

    # Win rate at equal length, for each pair of answers
    by_pair = {}
    for j in judgments:
        p_name, q_name = sorted([j["first"], j["second"]])
        len_p = j["len1"] if j["first"] == p_name else j["len2"]
        len_q = j["len2"] if j["first"] == p_name else j["len1"]
        winner = {1: j["first"], 2: j["second"], 0: None}[j["slot"]]
        y = 0.5 if winner is None else float(winner == p_name)
        x = math.log((len_p + 1) / (len_q + 1))                # P's length relative to Q's, on a log scale
        by_pair.setdefault((p_name, q_name), []).append((j["item"], x, y, len_p > len_q))
    comparisons, too_few = [], []
    for (p_name, q_name), members in sorted(by_pair.items()):
        if len(members) < MIN_FIT:
            too_few.append((p_name, q_name, len(members)))
            continue
        raw = sum(m[2] for m in members) / len(members)
        a, b, cov = fit_equal_length([(m[0], m[1], m[2]) for m in members])
        se_a = math.sqrt(max(cov[0][0], 0.0))
        se_b = math.sqrt(max(cov[1][1], 0.0))
        entry = {"pair": [p_name, q_name], "judgments": len(members), "raw": raw,
                 "equal": sigmoid(a), "low": sigmoid(a - 1.96 * se_a), "high": sigmoid(a + 1.96 * se_a),
                 "twice": sigmoid(a + b * math.log(2)), "half": sigmoid(a - b * math.log(2)),
                 "longer_share": sum(m[3] for m in members) / len(members),
                 "slope": b, "slope_p": normal_p(b / se_b) if se_b > 0 else 1.0}
        if raw < 0.5:            # report the answer that leads as judged
            entry = {"pair": [q_name, p_name], "judgments": len(members), "raw": 1 - raw,
                     "equal": 1 - entry["equal"], "low": 1 - entry["high"], "high": 1 - entry["low"],
                     "twice": 1 - entry["half"], "half": 1 - entry["twice"],
                     "longer_share": sum((not m[3]) and m[1] != 0 for m in members) / len(members),
                     "slope": -b, "slope_p": entry["slope_p"]}
        comparisons.append(entry)

    # Typical length of each answer
    lengths = {}
    for j in judgments:
        for name, own, other in ((j["first"], j["len1"], j["len2"]), (j["second"], j["len2"], j["len1"])):
            entry = lengths.setdefault(name, {"lengths": [], "longer": 0, "judgments": 0})
            entry["lengths"].append(own)
            entry["longer"] += own > other
            entry["judgments"] += 1
    answer_lengths = {name: {"median": statistics.median(e["lengths"]), "judgments": e["judgments"],
                             "longer_share": e["longer"] / e["judgments"]} for name, e in lengths.items()}

    return {
        "judgments": len(judgments), "differ": differ, "equal_length": equal, "ties": ties,
        "decisive": decisive, "longer_wins": longer_wins, "longer_share": longer_wins / decisive,
        "low": low, "high": high, "share_resamples": share_reps, "bands": bands, "human": human,
        "comparisons": comparisons, "too_few": too_few, "answer_lengths": answer_lengths,
        "shown_first_longer": shown_first_longer / differ if differ else None,
        "items": len({j["item"] for j in judgments}), "skipped": skipped,
        "requested_resamples": resamples, "seed": seed,
    }


def pct(x, digits=1):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def pts(x):
    return f"{100 * x:.1f}"


def p_text(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def label(text, width=28):
    return text if len(text) <= width else text[:width - 3] + "..."


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def number(x):
    return f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}"


def report(result, path, cols, unit):
    lines = []
    add = lines.append
    human = result["human"]

    add("# Judge length check")
    add("")
    length_source = (f"lengths = {cols['first_length']} and {cols['second_length']}" if cols["first_length"]
                     else f"lengths counted in {unit} from {cols['first_text']} and {cols['second_text']}")
    add(f"Input: {path}. {result['judgments']} judgments used, across {result['items']} items. Columns: "
        f"item = {cols['item']}, shown first = {cols['first']}, shown second = {cols['second']}, "
        f"verdict = {cols['verdict']}, {length_source}" + (f", human verdict = {cols['human']}" if cols["human"] else "")
        + ".")
    add("")

    add("## Verdict")
    add("")
    text = (f"The judge picked the longer answer in {pct(result['longer_share'])} of the {result['decisive']} verdicts "
            f"that picked a winner between answers of different lengths (95% interval {pct(result['low'])} to "
            f"{pct(result['high'])}). A judge that ignores length, on answers whose quality has nothing to do with "
            "their length, sits near 50%.")
    add(text)
    add("")
    if human and human["paired"]:
        text = (f"On the {human['paired']} of those pairs that humans also judged, the humans picked the longer answer "
                f"in {pct(human['human_longer'])} and the judge in {pct(human['judge_longer'])}. Where the two picked "
                f"different winners, the judge chose the longer answer in {human['judge_only']} of "
                f"{human['judge_only'] + human['human_only']} ({p_text(human['p'])}). ")
        if human["p"] < 0.05 and human["judge_only"] > human["human_only"]:
            text += "The judge leans toward length more than the humans do."
        elif human["p"] < 0.05:
            text += "The judge leans toward the shorter answer more than the humans do."
        else:
            text += "That is not clearly different from the humans."
    else:
        text = ("The file has no human verdicts on the same pairs, so the check can't tell a taste for length apart "
                "from longer answers simply being better.")
    add(text)
    add("")
    if result["comparisons"]:
        c = max(result["comparisons"], key=lambda e: abs(e["raw"] - e["equal"]))
        name, other = c["pair"]
        text = (f"At equal length, {name} would win about {pct(c['equal'])} against {other} (95% interval "
                f"{pct(c['low'])} to {pct(c['high'])}), against the {pct(c['raw'])} it won as judged.")
        if c["low"] <= 0.5 <= c["high"] and c["raw"] > 0.55:
            text += " Its lead may come from length."
        if len(result["comparisons"]) > 1:
            text += " That is the biggest change among the comparisons below."
        add(text)
        add("")

    add("## Longer answer's win rate by length gap")
    add("")
    header = "| Longer answer is | Verdicts | Longer won |"
    rule = "| --- | ---: | ---: |"
    if human:
        header += " Human verdicts | Humans picked longer |"
        rule += " ---: | ---: |"
    add(header)
    add(rule)
    for band in result["bands"]:
        row = f"| {band['name']} | {band['verdicts']} | {pct(band['longer'] / band['verdicts']) if band['verdicts'] else 'n/a'} |"
        if human:
            row += f" {band['human']} | {pct(band['human_longer'] / band['human']) if band['human'] else 'n/a'} |"
        add(row)
    add("")
    add("A judge that rewards length picks the longer answer more often as the gap grows. Bands with few verdicts "
        "vary by chance.")
    add("")

    if human:
        add("## Against human verdicts")
        add("")
        add(f"- {human['labelled']} judgments have a human verdict too. The judge and the humans picked the same "
            f"outcome in {human['agree']} of them ({pct(human['agree_share'])}).")
        if human["paired"]:
            add(f"- On the {human['paired']} where both picked a winner and the lengths differ, the judge picked the "
                f"longer answer {pts(human['gap'])} points more often than the humans did (95% interval "
                f"{pts(human['gap_low'])} to {pts(human['gap_high'])} points).")
            add(f"- Of the {human['judge_only'] + human['human_only']} where they picked different winners, the judge "
                f"took the longer answer in {human['judge_only']} and the humans in {human['human_only']} "
                f"(exact McNemar, {p_text(human['p'])}). Without a difference in taste for length, these "
                "disagreements go both ways equally.")
        else:
            add("- None of them has two decisive verdicts on answers of different lengths, so the two can't be "
                "compared on length.")
        add("")

    add("## Each comparison at equal length")
    add("")
    if result["comparisons"]:
        add("Win rate of the answer that leads as judged, with a tie counting as half a win.")
        add("")
        add("| Answer | Against | Judgments | As judged | At equal length (95% interval) | Its answer longer in "
            "| If twice as long | If half as long |")
        add("| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |")
        for c in result["comparisons"]:
            name, other = c["pair"]
            add(f"| {label(name)} | {label(other)} | {c['judgments']} | {pct(c['raw'])} | {pct(c['equal'])} "
                f"({pct(c['low'])} to {pct(c['high'])}) | {pct(c['longer_share'])} | {pct(c['twice'])} | "
                f"{pct(c['half'])} |")
        add("")
        add("If twice as long and if half as long are the fitted win rates when its answer is twice or half as "
            "long as the other one.")
    else:
        add("No comparison has enough judgments for the fit (it needs at least "
            f"{MIN_FIT}).")
    add("")

    add("## Lengths")
    add("")
    add(f"| Answer | Judgments | Median length ({unit}) | Longer of the two in |")
    add("| --- | ---: | ---: | ---: |")
    for name, e in sorted(result["answer_lengths"].items(), key=lambda kv: -kv[1]["median"]):
        add(f"| {label(name)} | {e['judgments']} | {number(e['median'])} | {pct(e['longer_share'])} |")
    add("")

    notes = []
    s = result["skipped"]
    if s["no_verdict"]:
        notes.append(f"{plural(s['no_verdict'], 'judgment has', 'judgments have')} no verdict and "
                     f"{'is' if s['no_verdict'] == 1 else 'are'} left out.")
    if s["no_length"]:
        notes.append(f"{plural(s['no_length'], 'judgment has', 'judgments have')} no length for one of the answers "
                     f"and {'is' if s['no_length'] == 1 else 'are'} left out.")
    if s["incomplete"]:
        notes.append(f"{plural(s['incomplete'], 'judgment has', 'judgments have')} no item or no answer name and "
                     f"{'is' if s['incomplete'] == 1 else 'are'} left out.")
    if s["same_answer"]:
        notes.append(f"{plural(s['same_answer'], 'judgment compares', 'judgments compare')} an answer with itself "
                     f"and {'is' if s['same_answer'] == 1 else 'are'} left out.")
    if result["equal_length"]:
        notes.append(f"{plural(result['equal_length'], 'judgment compares', 'judgments compare')} answers of exactly "
                     "the same length and doesn't count toward the longer answer's win rate."
                     .replace("doesn't", "doesn't" if result["equal_length"] == 1 else "don't"))
    if result["ties"]:
        notes.append(f"{plural(result['ties'], 'tied verdict', 'tied verdicts')} between answers of different lengths "
                     f"{'doesn' if result['ties'] == 1 else 'don'}'t count toward the longer answer's win rate.")
    if result["decisive"] < 100:
        notes.append(f"With {result['decisive']} verdicts, the intervals are wide.")
    if human and 0 < human["paired"] < 50:
        notes.append(f"Only {human['paired']} pairs have both verdicts, so the comparison with humans is rough.")
    first = result["shown_first_longer"]
    if first is not None and not 0.4 <= first <= 0.6:
        notes.append(f"The longer answer was shown first in {pct(first)} of the judgments, so a lean toward one "
                     "position would look like a lean toward length. Judging each pair in both orders separates the two.")
    if result["comparisons"]:
        notes.append("At equal length removes any real value the extra length added, along with the judge's taste "
                     "for it. Read it as a bound, not as the true gap between the answers.")
    for c in result["comparisons"]:
        if not 0.15 <= c["longer_share"] <= 0.85:
            name = c["pair"][0]
            notes.append(f"{name}'s answer was the longer one in {pct(c['longer_share'])} of its judgments against "
                         f"{c['pair'][1]}, so the fit reaches equal length from few pairs near it and the interval "
                         "is wide.")
    for p_name, q_name, n in result["too_few"]:
        notes.append(f"{p_name} against {q_name} has only {n} judgments, too few for the equal length fit.")
    reps = [result["share_resamples"]] + ([human["resamples"]] if human and human.get("resamples") else [])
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
    if cols["first_length"]:
        add(f"- Lengths are the numbers in the length columns ({unit}).")
    else:
        add(f"- Lengths are counted in {unit} from the answer texts.")
    add(f"- The longer answer's win rate counts verdicts that picked a winner between answers of different lengths. "
        f"Its interval is a 95% percentile bootstrap over items (seed {result['seed']}), so several judgments of "
        "one item stay together.")
    if human:
        add("- The comparison with humans uses the judgments where both the judge and the humans picked a winner and "
            "the lengths differ, with an exact McNemar test on the ones where they disagree.")
    add("- At equal length: for each pair of answers, a logistic fit of the judged outcome (a tie counts as half) on "
        "the log of the length ratio, read at a ratio of 1. Its interval comes from a sandwich variance clustered by "
        "item. This follows the idea of length-controlled AlpacaEval without its per question term.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Check whether an LLM judge's pairwise verdicts follow answer length.")
    parser.add_argument("file", help="CSV or JSON lines file, one row per judgment")
    parser.add_argument("--item", help="column that identifies the item (default: found by name)")
    parser.add_argument("--first", help="column with the name of the answer shown first")
    parser.add_argument("--second", help="column with the name of the answer shown second")
    parser.add_argument("--verdict", help="column with the judge's verdict")
    parser.add_argument("--first-length", help="column with the length of the answer shown first")
    parser.add_argument("--second-length", help="column with the length of the answer shown second")
    parser.add_argument("--first-text", help="column with the text of the answer shown first")
    parser.add_argument("--second-text", help="column with the text of the answer shown second")
    parser.add_argument("--chars", action="store_true", help="count characters instead of words in the texts")
    parser.add_argument("--human", help="column with a human verdict on the same pair (found by name if present)")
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
        "human": find_column(columns, args.human, HUMAN_NAMES, "human verdict", "--human", required=False),
        "first_length": None, "second_length": None, "first_text": None, "second_text": None,
    }
    use_text = bool(args.first_text or args.second_text)
    if not use_text:
        cols["first_length"] = find_column(columns, args.first_length, FIRST_LENGTH_NAMES, "", "", required=False)
        cols["second_length"] = find_column(columns, args.second_length, SECOND_LENGTH_NAMES, "", "", required=False)
    if not (cols["first_length"] and cols["second_length"]):
        cols["first_length"] = cols["second_length"] = None
        cols["first_text"] = find_column(columns, args.first_text, FIRST_TEXT_NAMES, "", "", required=False)
        cols["second_text"] = find_column(columns, args.second_text, SECOND_TEXT_NAMES, "", "", required=False)
        if not (cols["first_text"] and cols["second_text"]):
            fail("Could not find the lengths of the answers. Add their lengths as first_length and second_length "
                 "(words or tokens), or their texts as first_text and second_text, or name the columns with "
                 "--first-length and --second-length or --first-text and --second-text. "
                 f"The columns are: {', '.join(columns)}.")
    named = [cols[k] for k in ("item", "first", "second", "verdict", "human", "first_length", "second_length",
                               "first_text", "second_text") if cols[k]]
    if len(set(named)) < len(named):
        fail("Each role needs its own column: item, shown first, shown second, verdict, lengths or texts, "
             "and human verdict.")

    judgments, skipped = build_judgments(rows, cols, args.chars)
    result = analyse(judgments, skipped, max(MIN_RESAMPLES, args.resamples), args.seed)
    if cols["first_length"]:
        name = cols["first_length"].lower()      # the unit of a length column, from its name
        unit = ("tokens" if "token" in name else "characters" if "char" in name
                else "words" if "word" in name else "the file's units")
    else:
        unit = "characters" if args.chars else "words"
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(report(result, args.file, cols, unit))


if __name__ == "__main__":
    main()
