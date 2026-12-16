#!/usr/bin/env python3
"""Number gate: check every number in a piece of writing against the table it was written from.

usage:
    python number_gate.py --table table.csv --text note.md
    python number_gate.py --table table.csv --text note.md --names Region --percent "Return_Rate" --json

The table is a CSV with one header row and one row per thing the text talks about
(a region, a product, a week). Each number in the text gets one verdict:

    Supported (cell)      it is a cell of a row the sentence names
    Supported (derived)   it can be worked out from the table: a difference, a percent
                          change, a share, a ratio, a sum, a mean
    Check the row         it is in the table, but in a row the sentence does not name
    Wrong direction       the size matches a change in the table, the sign does not
    Unsupported           nothing the gate tries produces it
    Skipped               it is not a measurement: a date, a year, "top 3", "6 regions"

Standard library only. The rules follow the Level 1 check described in
https://github.com/harshitha-venkatesh-2204/NumGate/blob/main/docs/method.md
"""
import argparse
import bisect
import csv
import io
import json
import re
import statistics
import sys
from decimal import Decimal, ROUND_HALF_UP

SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}

# A direction word within the three words before a number signs it. A level word in between stops the search,
# so "fell to 515" is the level 515 and not a change of -515.
DOWN = set("fell fall falls falling down declined decline declines dropped drop drops decreased decrease decreases lost "
           "lower shrank slipped slid dipped sank slumped plummeted eased contracted loss reduction dip".split())
UP = set("rose rise rises rising up grew grow grows increased increase increases gained gain gains higher climbed "
         "jumped improved rebounded surged spiked growth improvement jump".split())
LEVEL = set("to at from was were is reaching totaling totalling".split())
DOWN_AFTER = set("decline drop decrease fall lower down below loss reduction dip".split())
UP_AFTER = set("increase rise gain growth higher up above jump improvement".split())

# Words that let a sentence use values of the whole table (means, highs, lows, top N) even when it names a row.
AGGREGATE = set("total totals totalled totaled overall average averaged mean median across all combined together "
                "highest lowest largest smallest maximum minimum most least top bottom best worst".split())

# Header words that say which period or version a column holds. "Revenue_TW" and "Revenue_LW" share the measure
# "revenue" and differ only in these words, so the gate can compare them.
LATER = set("tw ty cy tm this current curr now actual actuals new post after".split())
EARLIER = set("lw ly py lm last prev previous prior then plan planned budget forecast target base baseline old pre "
              "before".split())
MONTHS = "jan feb mar apr may jun jul aug sep sept oct nov dec"
PERIOD = LATER | EARLIER | set(("wtd mtd qtd ytd week wk month mo quarter q h fy year yr " + MONTHS).split())

EMPTY = {"", "-", "--", "n/a", "na", "nan", "null", "none"}
TOTAL_NAMES = {"total", "totals", "grand total", "overall", "all", "sum"}
PERCENT_HEADER = re.compile(r"pct|percent|%", re.I)
PERCENT_GUESS = re.compile(r"rate|share|margin|wow|yoy|mom|qoq|growth", re.I)     # "Hourly_Rate" may still be money
CHANGE_HEADER = re.compile(r"wow|yoy|mom|qoq|chg|change|growth|delta|diff|var", re.I)

URL = re.compile(r"https?://\S+|\S+@\S+\.\w+|\bv?\d+(?:\.\d+){2,}\b")
MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?"
         r"|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
DATE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b|\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b|\b\d{4}-W\d{1,2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\bW\d{1,2}\b"
    r"|\b\d{1,2}:\d{2}(?::\d{2})?(?:\s?[apAP][mM]\b)?|\b\d{1,2}\s?[apAP][mM]\b"
    r"|\b" + MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?(?![\d%]|[.,]\d|\s?percent)"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+" + MONTH + r"(?:\s+\d{4})?(?![A-Za-z\d])")
NUMBER = re.compile(r"""
    (?P<sign>(?<![\w%)])[-+\u2212\u2013])?                # a sign only at the start of a token: "5-6%" is a range
    (?P<cur>[£$€₹]|(?:GBP|USD|EUR|INR)\s?)?
    (?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)
    (?P<mult>[kKmMbB]\b|mn\b|bn\b|\s(?:thousand|million|billion)\b)?
    (?P<pct>\s?(?:%|percent\b|per\scent\b|pct\b|percentage\spoints?\b|points?\b|pts\b|pp\b))?
    (?P<times>x\b|\stimes\b|-fold\b)?
    (?P<ord>st\b|nd\b|rd\b|th\b)?
    (?!\w)""", re.X)
LABEL = re.compile(r"(?:\b(?:week|wk|day|month|quarter|year|fy|step|page|chapter|figure|fig|table|section|item|note|no)"
                   r"\.?\s|\#)$", re.I)
APPROX = re.compile(r"(?:\b(?:about|around|roughly|nearly|almost|approximately|approx\.?|circa)|~|≈)\s*$", re.I)
OVER = re.compile(r"(?:\b(?:more than|over|above|at least|upwards of|exceeding)|>|≥)\s*$", re.I)
UNDER = re.compile(r"(?:\b(?:less than|under|below|at most|fewer than)|<|≤)\s*$", re.I)
PERIOD_PHRASE = re.compile(r"^\s*(?:(?:week|month|quarter|year)[- ](?:on|over)[- ](?:week|month|quarter|year)"
                           r"|wow|yoy|mom|qoq)\b", re.I)
DURATION = re.compile(r"^\s+(?:consecutive\s+|straight\s+)?(day|week|month|quarter|year|hour|minute)s?\b", re.I)


def stop(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def to_number(cell):
    """Turn a table cell into a float, or None when it is empty or not a number."""
    text = re.sub(r"[£$€₹,%\s]", "", cell or "")
    if text.startswith("(") and text.endswith(")"):         # accounting style: (1,234) is -1234
        text = "-" + text[1:-1]
    try:
        return float(text)
    except ValueError:
        return None


def words(header):
    return re.findall(r"[a-z]+|\d+", header.lower())


def measure_of(header):
    """The header without its period words: 'Revenue_TW' and 'Revenue_LW' both give ('revenue',)."""
    return tuple(w for w in words(header) if w not in PERIOD and not w.isdigit())


def period_of(header):
    return tuple(w for w in words(header) if w in PERIOD or w.isdigit())


def in_order(a, b):
    """Two columns holding one measure for two periods, as (current, base). Both orders when the gate cannot tell."""
    wa, wb = set(words(a)), set(words(b))
    if wa & LATER and wb & EARLIER:
        return [(a, b)]
    if wb & LATER and wa & EARLIER:
        return [(b, a)]
    na, nb = [int(w) for w in words(a) if w.isdigit()], [int(w) for w in words(b) if w.isdigit()]
    if len(na) == 1 and len(nb) == 1 and na != nb:          # Sales_2026 against Sales_2025
        return [(a, b)] if na > nb else [(b, a)]
    return [(a, b), (b, a)]


def load_table(path, names_column=None, percent_columns=()):
    with open(path, newline="", encoding="utf-8-sig") as f:
        text = f.read()
    first_line = text.split("\n", 1)[0]
    delimiter = max(",;\t|", key=first_line.count)          # the separator used most in the header line
    records = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    if not records:
        stop("The table has no data rows.")
    headers = [h for h in records[0] if h]
    if delimiter == ";" and any(re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*,\d+", (v or "").strip())
                                for r in records for v in r.values() if isinstance(v, str)):
        stop("The table looks like it uses a decimal comma (1.234,56). Save it with decimal points (1,234.56 or 1234.56) first.")
    names = names_column or headers[0]
    if names not in headers:
        stop(f"No column called {names!r}. Columns: {', '.join(headers)}")
    for column in percent_columns:
        if column not in headers:
            stop(f"No column called {column!r}. Columns: {', '.join(headers)}")

    raw = {}
    for record in records:
        name = (record[names] or "").strip()
        if not name:
            continue
        if name in raw:
            stop(f"The {names!r} column repeats the value {name!r}. The gate needs one row per name: "
                 "reshape the table, or pass --names with a column whose values are unique.")
        raw[name] = record

    numeric, pct, sure_pct = [], [], []
    for h in headers:
        cells = [(r[h] or "").strip() for r in raw.values()]
        filled = [c for c in cells if c.lower() not in EMPTY]
        if h == names or not filled or any(to_number(c) is None for c in filled):
            continue
        numeric.append(h)
        if h in percent_columns or PERCENT_HEADER.search(h) or any("%" in c for c in filled):
            pct.append(h)
            sure_pct.append(h)
        elif PERCENT_GUESS.search(h):
            pct.append(h)
    if not numeric:
        stop("The table has no numeric columns.")

    rows = {name: {h: to_number(r[h]) for h in numeric} for name, r in raw.items()}
    body = [n for n in rows if n.lower() not in TOTAL_NAMES]        # a Total row is left out of sums and means
    measure = [h for h in numeric if h not in pct]
    pairs = [p for i, a in enumerate(numeric) for b in numeric[i + 1:]
             if measure_of(a) == measure_of(b) and (a in pct) == (b in pct) for p in in_order(a, b)]
    table = {
        "names": names, "rows": rows, "body": body, "numeric": numeric, "pct": pct, "measure": measure,
        "money": [h for h in numeric if h not in sure_pct],    # columns a number written with a currency sign can match
        "pairs": pairs,
        # two different measures of the same period, such as revenue and orders this week
        "ratios": [(a, b) for a in measure for b in measure
                   if a != b and measure_of(a) != measure_of(b) and period_of(a) == period_of(b)],
        "change": [h for h in numeric if CHANGE_HEADER.search(h) or any((rows[n][h] or 0) < 0 for n in rows)],
        "sums": {h: sum(rows[n][h] for n in body if rows[n][h] is not None) for h in measure},
        # the values of each column, largest first, for highs, lows, means and "top 3"
        "sorted": {h: sorted((rows[n][h] for n in body if rows[n][h] is not None), reverse=True) for h in numeric},
        # every cell, smallest size first, so the gate can jump straight to the cells near a number
        "cells": sorted((abs(v), n, h) for n in rows for h, v in rows[n].items() if v is not None),
    }
    table["sizes"] = [size for size, _, _ in table["cells"]]
    # the mean and median of each column
    table["middle"] = {h: (sum(v) / len(v), statistics.median(v)) for h, v in table["sorted"].items() if v}
    # one pattern that finds any row name in a sentence; longest names first, so "North East" wins over "North"
    patterns = [r"\s+".join(re.escape(part) for part in n.split()) for n in sorted(rows, key=len, reverse=True)]
    table["name_pattern"] = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(patterns) + r")(?![A-Za-z0-9])", re.I)
    table["name_lookup"] = {" ".join(n.lower().split()): n for n in rows}
    return table


def rows_named(sentence, table):
    """The rows a sentence names, each with the place where its name sits."""
    found = [(table["name_lookup"].get(" ".join(m.group(0).lower().split())), m.span())
             for m in table["name_pattern"].finditer(sentence)]
    return [(name, span) for name, span in found if name]


def direction(before, after):
    """+1, -1 or 0 from a direction word within three words before the number, or the word right after it."""
    clause = re.split(r"[;:(]|,\s", before)[-1]
    near = [w.lower() for w in re.findall(r"[A-Za-z]+", clause)][-3:]
    for i in range(len(near) - 1, -1, -1):
        if near[i] in LEVEL or (near[i] == "up" and i and near[i - 1] in ("made", "make", "makes", "making")):
            break                                           # "fell to 515", "made up 40%": a level, not a change
        if near[i] in DOWN:
            return -1
        if near[i] in UP:
            return 1
    rest = PERIOD_PHRASE.sub("", after, count=1)            # "a 39.2% year-on-year decline"
    following = re.match(r"\s+([A-Za-z]+)", rest)
    if following and following.group(1).lower() in DOWN_AFTER:
        return -1
    if following and following.group(1).lower() in UP_AFTER:
        return 1
    return 0


def find_numbers(sentence, table, name_spans):
    """Every numeric mention in one sentence, plus the N of a 'top N' or 'bottom N' if the sentence has one."""
    def blank(match):
        return " " * len(match.group(0))                    # hide a span but keep every position after it

    text = URL.sub(blank, sentence)
    found = [{"pos": m.start(), "end": m.end(), "written": m.group(0), "skip": "date or time"} for m in DATE.finditer(text)]
    text = DATE.sub(blank, text)
    noun = words(table["names"])[-1] if words(table["names"]) else "row"        # "Region" gives "6 regions"
    nouns = "|".join({noun, noun + "s", noun + "es", noun[:-1] + "ies", "rows", "entries"})
    headers = " ".join(table["numeric"]).lower()
    top_n = None

    for m in NUMBER.finditer(text):
        start, end = m.span()
        if start and (text[start - 1].isalnum() or text[start - 1] in "._"):
            continue                                        # glued to a word: Q3, FY26, v2
        before, after = text[:start], text[end:]
        number = m.group("num").replace(",", "")
        value = float(number)
        bare = not (m.group("cur") or m.group("mult") or m.group("pct") or m.group("times") or m.group("sign"))
        small_count = bare and number.isdigit() and "," not in m.group("num") and value <= 200
        last_word = (re.findall(r"[A-Za-z]+", before) or [""])[-1].lower()

        skip = None
        if any(a <= start and end <= b for a, b in name_spans):
            skip = "part of a row name"
        elif m.group("ord"):
            skip = "ordinal"
        elif small_count and LABEL.search(before):
            skip = "label"
        elif bare and number.isdigit() and "," not in m.group("num") and 1990 <= value <= 2035:
            skip = "year"
        elif small_count and last_word in ("top", "bottom", "first", "last", "next", "past") and before.rstrip().lower().endswith(last_word):
            skip = "counting word"
            if last_word in ("top", "bottom"):
                top_n = (last_word, int(value))
        elif small_count and (re.match(r"\s+(?:of|out of)\s+(?:the\s+)?(?:top\s+)?\d", after)
                              or re.search(r"\d\s+(?:of|out of)\s+(?:the\s+)?(?:top\s+)?$", before)
                              or re.match(r"\s+(?:[a-z]+\s+)?(?:" + nouns + r")\b", after, re.I)):
            skip = "counting word"
        elif small_count and DURATION.match(after) and DURATION.match(after).group(1).lower() not in headers:
            skip = "duration"

        sign = (1 if m.group("sign") == "+" else -1) if m.group("sign") else direction(before, after)

        mention = {
            "pos": start, "end": end, "written": m.group(0).strip(), "skip": skip,
            "value": value, "cited": Decimal(number), "decimals": len(number.split(".")[1]) if "." in number else 0,
            "scale": SCALES.get((m.group("mult") or "").strip().lower(), 1.0),
            "unit": "percent" if m.group("pct") else "ratio" if m.group("times") else "currency" if m.group("cur") else "plain",
            "sign": sign,
            "hedge": "approx" if APPROX.search(before) else "over" if OVER.search(before) else "under" if UNDER.search(before) else "",
        }
        mention["low"], mention["high"] = window(mention)
        found.append(mention)

    found.sort(key=lambda n: n["pos"])
    for a, b in zip(found, found[1:]):                      # "5-6%", "5 to 6%", "between 5 and 6%": the 5 is a percent too
        gap = text[a["end"]:b["pos"]].strip()
        between = re.search(r"\bbetween\s*$", text[:a["pos"]], re.I)
        if not a["skip"] and not b["skip"] and a["unit"] == "plain" and b["unit"] == "percent" \
                and (gap in ("-", "\u2013", "to") or (gap == "and" and between)):
            a["unit"] = "percent"
    return found, top_n


def window(mention):
    """The lowest and highest table value (ignoring sign) that could match. A quick test before the exact one."""
    cited, half_step = mention["value"], 0.5 * 10 ** -mention["decimals"]
    cut_short = 0.005 if mention["scale"] > 1 else 0        # 89,700 written as "89.8k": within half a percent
    low, high = min(cited - half_step, cited / (1 + cut_short)), max(cited + half_step, cited / (1 - cut_short))
    if mention["hedge"] == "approx":                        # "about 210k" may be 5 percent off
        low, high = min(low, cited / 1.05), max(high, cited / 0.95)
    elif mention["hedge"] == "over":                        # "more than 60k" passes for 60k up to 90k
        high = max(high, 1.5 * cited)
    elif mention["hedge"] == "under":
        low = min(low, cited * 2 / 3)
    return low * mention["scale"] * (1 - 1e-9), high * mention["scale"] * (1 + 1e-9)


def matches(mention, true_value, ignore_sign=False, loosely=False):
    """True when the table value rounds half-up to the number as it was written.

    With loosely=True a hedged number ("about", "over", "under") may also match inside its wider range.
    """
    if true_value is None or not mention["low"] <= abs(true_value) <= mention["high"]:
        return False
    if mention["sign"] and not ignore_sign and true_value != 0 and (true_value > 0) != (mention["sign"] > 0):
        return False
    scaled, cited = abs(true_value) / mention["scale"], mention["value"]
    step = Decimal(1).scaleb(-mention["decimals"])
    if Decimal(repr(round(scaled, 9))).quantize(step, rounding=ROUND_HALF_UP) == mention["cited"].quantize(step):
        return True
    if mention["scale"] > 1 and scaled > 0 and abs(scaled - cited) / scaled <= 0.005:
        return True
    if not loosely or scaled == 0:
        return False
    if mention["hedge"] == "approx":
        return abs(scaled - cited) / scaled <= 0.05
    if mention["hedge"] == "over":
        return cited <= scaled <= 1.5 * cited
    return mention["hedge"] == "under" and cited * 2 / 3 <= scaled <= cited


def fmt(x):
    if x is None:
        return "empty"
    return "0" if abs(x) < 0.00005 else f"{x:,.4f}".rstrip("0").rstrip(".")


def signed(x):
    return ("+" if x > 0 else "") + fmt(x)


def candidates(mention, named, table, aggregate, top_n):
    """Values tied to the rows a sentence names, then values of the whole table, in the order the gate tries them.

    Yields (verdict, evidence, value, is_change).
    """
    rows, numeric, pct, measure, sums = table["rows"], table["numeric"], table["pct"], table["measure"], table["sums"]
    percent, ratio = mention["unit"] == "percent", mention["unit"] == "ratio"
    amount = mention["unit"] in ("plain", "currency")
    plain = mention["unit"] == "plain"
    # a small whole number with no unit ("2", "15") matches too many ratios and means by chance, so it only
    # gets cells, differences, sums and counts
    loose = not (plain and mention["decimals"] == 0 and mention["scale"] == 1 and mention["value"] < 100)
    cell_columns = (pct or numeric) if percent else table["money"] if mention["unit"] == "currency" else numeric
    cell, derived = "Supported (cell)", "Supported (derived)"

    # 1. cells of the rows the sentence names
    if not ratio:
        for row in named:
            for col in cell_columns:
                yield cell, f"{row} / {col} = {fmt(rows[row][col])}", rows[row][col], col in table["change"]

    # 2. values worked out from those rows
    for row in named:
        r = rows[row]
        for current, base in table["pairs"]:
            a, b = r[current], r[base]
            if a is None or b is None:
                continue
            if current in pct:                              # two percent columns: the gap in points
                if percent or plain:
                    yield derived, f"{row}: {current} - {base} = {signed(a - b)} points", a - b, True
                continue
            if amount:
                yield derived, f"{row}: {current} - {base} = {signed(a - b)}", a - b, True
            if percent and b:
                yield derived, f"{row}: {current} against {base} = {signed((a - b) / abs(b) * 100)}%", (a - b) / abs(b) * 100, True
                yield derived, f"{row}: {current} as a percent of {base} = {fmt(a / b * 100)}%", a / b * 100, False
            if percent and sums[current] and sums[base] and row in table["body"]:
                move = a / sums[current] * 100 - b / sums[base] * 100
                yield derived, f"{row}: share of {current} - share of {base} = {signed(move)} points", move, True
            if ratio and b:
                yield derived, f"{row}: {current} / {base} = {fmt(a / b)}", a / b, False
        if percent and row in table["body"]:
            for col in measure:
                if r[col] is not None and sums[col]:
                    yield derived, f"{row}: share of total {col} = {fmt(r[col] / sums[col] * 100)}%", r[col] / sums[col] * 100, False
        if loose:
            for top, bottom in table["ratios"]:
                if r[top] is None or not r[bottom]:
                    continue
                if amount:
                    yield derived, f"{row}: {top} / {bottom} = {fmt(r[top] / r[bottom])}", r[top] / r[bottom], False
                if percent and mention["decimals"]:
                    yield derived, f"{row}: {top} as a percent of {bottom} = {fmt(r[top] / r[bottom] * 100)}%", r[top] / r[bottom] * 100, False

    # ... and from two named rows compared, or all the named rows added up
    for i, one in enumerate(named):
        for two in named[i + 1:]:
            for col in numeric:
                x, y = rows[one][col], rows[two][col]
                if x is None or y is None:
                    continue
                if (amount and col not in pct) or (col in pct and (percent or plain)):
                    yield derived, f"{col}: {one} - {two} = {signed(x - y)}", x - y, False
                    yield derived, f"{col}: {two} - {one} = {signed(y - x)}", y - x, False
                if col in pct:
                    continue
                for first, second, p, q in ((one, two, x, y), (two, one, y, x)):
                    if percent and q:
                        yield derived, f"{col}: {first} against {second} = {signed((p - q) / abs(q) * 100)}%", (p - q) / abs(q) * 100, False
                        yield derived, f"{col}: {first} as a percent of {second} = {fmt(p / q * 100)}%", p / q * 100, False
                    if ratio and q:
                        yield derived, f"{col}: {first} / {second} = {fmt(p / q)}", p / q, False
    if len(named) > 1:
        for col in measure:
            values = [rows[n][col] for n in named if rows[n][col] is not None]
            if len(values) == len(named):
                if amount:
                    yield derived, f"{col}: {' + '.join(named)} = {fmt(sum(values))}", sum(values), False
                if percent and sums[col]:
                    yield derived, f"{col}: {' + '.join(named)} as a share of the total = {fmt(sum(values) / sums[col] * 100)}%", sum(values) / sums[col] * 100, False

    # 3. values of the whole table. Column sums always; the rest when the sentence names no row or uses a word
    #    such as total, average, highest or top.
    if amount:
        for col in measure:
            yield derived, f"sum of {col} = {fmt(sums[col])}", sums[col], False
    if aggregate or not named:
        body = table["body"]
        for current, base in table["pairs"]:
            if current in pct:
                continue
            a, b = sums[current], sums[base]
            if amount:
                yield derived, f"sum of {current} - sum of {base} = {signed(a - b)}", a - b, True
            if percent and b:
                yield derived, f"sum of {current} against sum of {base} = {signed((a - b) / abs(b) * 100)}%", (a - b) / abs(b) * 100, True
                yield derived, f"sum of {current} as a percent of sum of {base} = {fmt(a / b * 100)}%", a / b * 100, False
            if ratio and b:
                yield derived, f"sum of {current} / sum of {base} = {fmt(a / b)}", a / b, False
        if amount:
            yield derived, f"number of rows = {len(body)}", float(len(body)), False
        if not ratio:
            for col in cell_columns:
                values = table["sorted"][col]
                if not values:
                    continue
                yield derived, f"highest {col} = {fmt(values[0])}", values[0], False
                yield derived, f"lowest {col} = {fmt(values[-1])}", values[-1], False
                if loose:
                    mean, median = table["middle"][col]
                    yield derived, f"mean of {col} = {fmt(mean)}", mean, False
                    yield derived, f"median of {col} = {fmt(median)}", median, False
        if loose and amount:
            for top, bottom in table["ratios"]:
                if sums[bottom]:
                    yield derived, f"sum of {top} / sum of {bottom} = {fmt(sums[top] / sums[bottom])}", sums[top] / sums[bottom], False
        if top_n:
            which, n = top_n
            for col in measure:
                values = table["sorted"][col][:n] if which == "top" else table["sorted"][col][-n:]
                if len(values) < n:
                    continue
                if amount:
                    yield derived, f"sum of the {which} {n} by {col} = {fmt(sum(values))}", sum(values), False
                if percent and sums[col]:
                    yield derived, f"share of the {which} {n} by {col} = {fmt(sum(values) / sums[col] * 100)}%", sum(values) / sums[col] * 100, False


def other_cells(mention, named, table):
    """Step 4: any other cell of the table. The number is real, but check which row the sentence means."""
    rows, sizes = table["rows"], table["sizes"]
    if mention["unit"] == "ratio":
        return
    columns = (table["pct"] or table["numeric"]) if mention["unit"] == "percent" \
        else table["money"] if mention["unit"] == "currency" else table["numeric"]
    for _, row, col in table["cells"][bisect.bisect_left(sizes, mention["low"]):bisect.bisect_right(sizes, mention["high"])]:
        if row not in named and col in columns:
            yield ("Check the row" if named else "Supported (cell)"), f"{row} / {col} = {fmt(rows[row][col])}", rows[row][col], False


def sentences(line):
    parts, out = re.split(r"(?<=[.!?])\s+(?=[A-Z(\[\"'])", line), []
    for part in parts:
        if out and re.search(r"\b(?:vs|approx|e\.g|i\.e|etc|no|est|avg|incl|excl)\.$", out[-1], re.I):
            out[-1] += " " + part                           # an abbreviation, not the end of a sentence
        else:
            out.append(part)
    return out


def check(table, text):
    results = []
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"^\s*(?:>\s*)*(?:#{1,6}\s+)?(?:[-*+]\s+|\d+[.)]\s+)?", "", raw).strip()
        for sentence in sentences(line):
            found_names = rows_named(sentence, table)
            named = list(dict.fromkeys(name for name, _ in found_names))
            aggregate = bool(AGGREGATE & {w.lower() for w in re.findall(r"[A-Za-z]+", sentence)})
            mentions, top_n = find_numbers(sentence, table, [span for _, span in found_names])
            for mention in mentions:
                verdict, evidence = "Unsupported", "nothing the gate tries gives this number"
                if mention["skip"]:
                    verdict, evidence = "Skipped", mention["skip"]
                else:
                    near = list(candidates(mention, named, table, aggregate, top_n))
                    far = list(other_cells(mention, named, table))
                    # An exact match beats a loose one, and the rows the sentence names beat the rest of the table.
                    # A bound ("over 60k") is never matched loosely against other rows: almost any bound fits some cell.
                    hedge = mention["hedge"]
                    passes = [(near, False), (near, True), (far, False), (far, True)]
                    for pool, loosely in passes:
                        if loosely and (not hedge or (pool is far and named and hedge != "approx")):
                            continue
                        hit = next((c for c in pool if matches(mention, c[2], loosely=loosely)), None)
                        if hit:
                            note = {"approx": " (matched as an approximation)", "over": " (fits the lower bound)",
                                    "under": " (fits the upper bound)"}[hedge] if loosely else ""
                            verdict, evidence = hit[0], hit[1] + note
                            break
                    else:
                        # same size, opposite sign: only for changes and negative values, never for another row's cell
                        flipped = next((c for c in near + ([] if named else far) if mention["sign"] and c[2] is not None
                                        and (c[3] or c[2] < 0) and matches(mention, c[2], ignore_sign=True)), None)
                        if flipped:
                            verdict = "Wrong direction"
                            evidence = f"the text says {'up' if mention['sign'] > 0 else 'down'}; the table says {flipped[1]}"
                results.append({"line": line_number, "number": mention["written"], "verdict": verdict,
                                "evidence": evidence, "sentence": sentence, "rows": named})
    return results


FLAGGED = ("Unsupported", "Wrong direction", "Check the row")
ORDER = ("Supported (cell)", "Supported (derived)", "Check the row", "Wrong direction", "Unsupported", "Skipped")


def report(results, table, table_path, text_path):
    def cell(text):
        return str(text).replace("|", "\\|")

    counts = {v: sum(1 for r in results if r["verdict"] == v) for v in ORDER}
    checked = len(results) - counts["Skipped"]
    flagged = [r for r in results if r["verdict"] in FLAGGED]
    out = ["# Number gate report", "",
           f"Table: `{table_path}` ({len(table['rows'])} rows, {len(table['numeric'])} numeric columns). Text: `{text_path}`.", "",
           f"{len(results)} numbers found, {checked} checked, {len(flagged)} to look at.", "",
           "| Verdict | Count |", "| --- | --- |"]
    out += [f"| {v} | {counts[v]} |" for v in ORDER]
    out += ["", "## Every number", "", "| Line | Number | Verdict | Evidence |", "| --- | --- | --- | --- |"]
    out += [f"| {r['line']} | {cell(r['number'])} | {r['verdict']} | {cell(r['evidence'])} |" for r in results]
    if flagged:
        out += ["", "## Lines to look at"]
        for sentence in dict.fromkeys(r["sentence"] for r in flagged):
            group = [r for r in flagged if r["sentence"] == sentence]
            out += ["", f"Line {group[0]['line']}: {sentence}", ""]
            out += [f"- {r['number']}: {r['verdict']}. {r['evidence']}" for r in group]
            for name in group[0]["rows"]:                   # the data of the rows the sentence names
                values = ", ".join(f"{h} {fmt(v)}" for h, v in table["rows"][name].items())
                out.append(f"- Table row {name}: {values}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Check every number in a text against the table it was written from.")
    ap.add_argument("--table", required=True, help="CSV file with one header row and one row per name")
    ap.add_argument("--text", required=True, help="text or markdown file to check")
    ap.add_argument("--names", help="column that names each row (default: the first column)")
    ap.add_argument("--percent", default="", help="comma-separated columns that hold percentages, if the headers do not say so")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown report")
    ap.add_argument("--strict", action="store_true", help="exit with status 1 if any number is unsupported or has the wrong direction")
    args = ap.parse_args()

    table = load_table(args.table, args.names, [c.strip() for c in args.percent.split(",") if c.strip()])
    with open(args.text, encoding="utf-8-sig") as f:
        results = check(table, f.read())
    print(json.dumps(results, indent=1, ensure_ascii=False) if args.json else report(results, table, args.table, args.text), end="")
    if args.strict and any(r["verdict"] in ("Unsupported", "Wrong direction") for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
