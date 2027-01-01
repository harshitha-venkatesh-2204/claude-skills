"""Works out how much of an improvement is luck when only the failed cases were run again after a fix.

Usage:
    python fix_luck.py before.csv after.csv > report.md
    python fix_luck.py before.csv after.csv --again again.csv > report.md

before.csv holds the results of the old version, one row for each run of a case, with the cases that passed too.
after.csv holds the results of the new version, for the failed cases or for all of them. again.csv is the old version
once more on the failed cases. It shows how many of them pass with nothing changed. The script says how much of the
gain is thanks to the fix, where the pass rate really is, and which runs are worth making next.
Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import io
import json
import math
import random
import re
import sys
from collections import Counter
from typing import NamedTuple

CASE_NAMES = ["case_id", "task_id", "test_id", "question_id", "qid", "item_id", "example_id", "scenario_id",
              "instance_id", "request_id", "case", "task", "test", "question", "item", "example", "scenario",
              "instance", "request", "case_name", "task_name", "test_name", "id", "name", "prompt", "input"]
RUN_NAMES = ["run", "trial", "attempt", "epoch", "repeat", "run_id", "trace_id", "trajectory_id", "session_id",
             "simulation_id", "sample_id", "trace", "seed"]
COUNTERS = RUN_NAMES[:5]                                    # these say which run came first
RESULT_NAMES = ["result", "correct", "is_correct", "passed", "pass", "success", "resolved", "solved", "ok", "met",
                "score", "reward", "grade", "mark", "verdict", "outcome", "status"]
VERSION_NAMES = ["version", "model", "agent", "variant", "system", "setup", "config", "arm", "prompt_version",
                 "release", "commit", "branch"]
FAILURE_NAMES = ["failure", "failures", "failure_mode", "failure_type", "failure_category", "failure_reason",
                 "error_type", "error", "issue", "problem", "reason", "category", "kind", "label", "tag"]
YES = {"1", "1.0", "true", "yes", "y", "pass", "passed", "correct", "c", "right", "success", "succeeded", "resolved",
       "solved", "met", "ok"}
NO = {"0", "0.0", "false", "no", "n", "fail", "failed", "incorrect", "i", "wrong", "failure", "unresolved",
      "unsolved", "not met"}
EMPTY = {"", "na", "nan", "null", "none"}
MIN_CASES = 5
MIN_CHECKED = 10
SAMPLE = 30
LISTED = 8
USUAL = 0.46        # how often failed cases pass the next time, as a part of the pass rate, in public runs of agents


def fail(message):
    print(f"fix_luck: {message}", file=sys.stderr)
    sys.exit(2)


# Reading files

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


def plain(text):
    """Wrong date, wrong_date and Wrong-Date all become "wrongdate"."""
    return re.sub(r"[\s_\-/]+", "", text).lower()


def number_from(text):
    try:
        number = float(text.rstrip("%")) / (100 if text.endswith("%") else 1)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


class Runs:
    """The results in one file: for each case all its runs in order, and what went wrong in it."""

    def __init__(self, path, args, version=None, must=False):
        self.path, self.args = path, args
        self.rows = read_rows(path)
        self.columns = list(dict.fromkeys(name for row in self.rows for name in row))
        versions = self.choose_rows(version, must)
        self.case_col = self.pick(args.case, CASE_NAMES, lambda name: name != versions)
        self.run_col = self.pick(args.run, RUN_NAMES, lambda name: len(self.values(name)) > 1)
        self.result_col = self.pick(args.result, RESULT_NAMES, self.is_result)
        self.kind_col = self.pick(args.failure, FAILURE_NAMES, lambda name: name != self.result_col)
        for column, what, option in ((self.case_col, "the case", "--case"), (self.result_col, "the result",
                                                                            "--result")):
            if not column:
                fail(f"Could not find the column with {what} in {path}. Name it with {option}. The columns are: "
                     f"{', '.join(self.columns)}.")
        self.collect()

    def values(self, column):
        return {row.get(column, "") for row in self.rows} - {""}

    def pick(self, wanted, names, fits=lambda name: True):
        """The column that the person named, or the first one with a known name that fits."""
        if wanted:
            if wanted not in self.columns:
                fail(f"No column named {wanted!r} in {self.path}. The columns are: {', '.join(self.columns)}.")
            return wanted
        lower = {column.lower().replace(" ", "_"): column for column in self.columns}
        return next((lower[name] for name in names if name in lower and fits(lower[name])), None)

    def is_result(self, column):
        """Whether a column says right or wrong, or holds a score."""
        found = [text for text in self.values(column) if plain(text) not in EMPTY]
        return bool(found) and all(text.lower() in YES | NO or number_from(text) is not None for text in found)

    def choose_rows(self, version, must):
        """Keeps the rows of one version. Returns the column with the versions if there is one."""
        named = self.args.version if must or self.args.version in self.columns else None
        column = version and self.pick(named, VERSION_NAMES, lambda name: version in self.values(name))
        if column:
            self.rows = [row for row in self.rows if row.get(column, "") == version]
        if must and not (column and self.rows):
            fail(f"No runs of {version!r} in {self.path}. Name the column with the version with --version.")
        if column:
            return column
        column = self.pick(named, VERSION_NAMES, lambda name: len(self.values(name)) > 1)
        names = sorted(self.values(column)) if column else []
        if len(names) > 1:
            fail(f"{self.path} has runs of {len(names)} versions: {some(names)}. Say which is the old one and which "
                 f"the new one, such as --old \"{names[0]}\" --new \"{names[1]}\".")
        return column

    def passes(self, text):
        """Whether a result is good enough, or None if there is none."""
        word, number = text.lower(), number_from(text)
        if self.args.pass_mark is not None and number is not None:
            return number >= self.args.pass_mark
        if word in YES or word in NO:
            return word in YES
        if plain(text) in EMPTY:
            return None
        fail(f"{text!r} in {self.path} is neither right nor wrong."
             + ("" if number is None else " Say from which score a run passes, such as --pass-mark 0.5."))

    def collect(self):
        """Puts the results of each case in order. A run with several rows passes if none of them fails."""
        found, self.kinds, self.lost = {}, {}, 0
        for row in self.rows:
            case, result = row.get(self.case_col, ""), self.passes(row.get(self.result_col, ""))
            if not case or result is None:
                self.lost += 1
                continue
            runs = found.setdefault(case, {})
            run = row.get(self.run_col, "") if self.run_col else ""
            runs[run or len(runs)] = runs.get(run, True) and result
            if self.kind_col and not result:
                kinds = re.split(r"[;|]", row.get(self.kind_col, ""))
                self.kinds.setdefault(case, set()).update(plain(kind) for kind in kinds if kind.strip())
        in_order = self.run_col and (self.args.run or self.run_col.lower() in COUNTERS) and \
            all(number_from(run) is not None for run in self.values(self.run_col))
        self.cases = {case: [runs[run] for run in (sorted(runs, key=lambda run: number_from(str(run))) if in_order
                                                   else runs)] for case, runs in found.items()}


class Case(NamedTuple):
    name: str
    first: tuple        # the runs of the old version that the first pass rate comes from
    again: tuple        # later runs of the old version
    new: tuple          # runs of the new version
    aimed: bool         # whether the fix was meant for it

    @property
    def unchanged(self):
        """All its runs in which nothing was changed for it."""
        return self.first + self.again + (() if self.aimed else self.new)


class Cases:
    """All cases with their results before and after the fix."""

    def __init__(self, args):
        self.args, self.notes = args, []
        if args.after is None and None in (args.old, args.new):
            fail("Name two files, one from before the fix and one from after it, or one file with --old and --new.")
        before = Runs(args.before, args, args.old, args.old is not None)
        after = Runs(args.after or args.before, args, args.new, args.new is not None)
        again = Runs(args.again, args, args.old).cases if args.again else {}
        usual = Counter(len(runs) for runs in before.cases.values() if runs[0])
        self.rounds = max(sorted(usual), key=usual.get, default=1)      # how often each case ran before the fix
        aims = {plain(kind) for kind in (args.aim or "").split(",") if kind.strip()}
        self.aim = " or ".join(kind.strip() for kind in (args.aim or "").split(",") if kind.strip())
        self.cases = []
        for name, runs in before.cases.items():
            kinds = before.kinds.get(name, set())
            self.cases.append(Case(name, tuple(runs[:self.rounds]), tuple(runs[self.rounds:] + again.get(name, [])),
                                   tuple(after.cases.get(name, [])), not aims or not kinds or bool(aims & kinds)))
        if aims and not any(aims & kinds for kinds in before.kinds.values()):
            fail(f"No failed case in {args.before} has the kind {args.aim!r}. Name the column with the kinds with "
                 "--failure.")
        if not set(after.cases) & set(before.cases):
            fail(f"No case of {after.path} is in {before.path}. Do both files call the cases the same?")
        unknown = len(set(after.cases) - set(before.cases))
        if unknown:
            self.notes.append(f"{count(unknown, 'case')} of `{after.path}` {be(unknown)} not in `{before.path}` and "
                              f"{be(unknown, past=True)} left out.")
        if before.lost + after.lost:
            self.notes.append(f"{count(before.lost + after.lost, 'row')} without a result "
                              f"{be(before.lost + after.lost, past=True)} left out.")
        self.clean()
        self.total = len(self.cases)
        self.failed, self.passed = self.split()
        self.checked = [case for case in self.passed if case.new]
        self.check()

    def split(self):
        """The cases that failed before the fix, at least once if they ran several times, and the others."""
        return ([case for case in self.cases if not all(case.first)], [case for case in self.cases if all(case.first)])

    def clean(self):
        """Leaves out results of the new version that would mislead."""
        passed = self.split()[1]
        tries, checked = [case.new for case in self.cases if case.new], [case for case in passed if case.new]
        most = max(map(len, tries))
        drop = {}
        if most > min(map(len, tries)) and \
                all(not any(runs[:-1]) and (runs[-1] or len(runs) == most) for runs in tries):
            drop = {case.name: case.new[:1] for case in self.cases}
            self.notes.append(f"Cases seem to have been run again until they passed, up to {most} times. Only the "
                              "first of these runs counts here. If something was changed in between, run the last "
                              "version on all of them once.")
        if checked and len(checked) == len(passed) and all(all(case.new) for case in checked) \
                and not self.args.full_run:
            drop.update({case.name: () for case in checked})
            self.notes.append(f"None of the {len(passed)} cases that passed before fails now. That is how it looks if "
                              "their old results were only copied over, so they were left out. If the new version "
                              "really ran on them, add `--full-run`.")
        elif 0 < len(checked) < min(MIN_CHECKED, len(passed)):
            drop.update({case.name: () for case in checked})
            self.notes.append(f"Only {count(len(checked), 'case')} that passed before {be(len(checked), past=True)} "
                              "run again. That's too few to say what the fix broke.")
        self.cases = [case._replace(new=drop.get(case.name, case.new)) for case in self.cases]

    def check(self):
        aimed = sum(1 for case in self.failed if case.new and case.aimed)
        if not self.failed:
            fail(f"No case in {self.args.before} failed, so there was nothing to fix.")
        if not self.passed:
            fail(f"No case in {self.args.before} passed. Add the cases that passed. If there were none, luck can "
                 "hardly be why some pass now.")
        if aimed < MIN_CASES:
            fail(f"The new version ran on {count(aimed, 'failed case')}. That's too few to say anything. It takes at "
                 f"least {MIN_CASES}.")


# The calculation

def student(free):
    """How many standard errors hold 95 of 100 cases."""
    z, free = 1.959964, max(3, free)
    return z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2) + \
        (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * free ** 3)


def average(numbers):
    return sum(numbers) / len(numbers)


def noise(values):
    """The squared standard error of an average."""
    middle = average(values)
    return sum((value - middle) ** 2 for value in values) / max(1, len(values) - 1) / len(values)


def around(values):
    """Wilson's range for an average of results from 0 to 1, one for each case. It also works close to 0 and 1."""
    share, size, t = average(values), len(values), student(len(values) - 1)
    if noise(values) > 1e-12:
        size = max(size, share * (1 - share) / noise(values))       # several runs of a case say more than one
    middle = (share + t * t / size / 2) / (1 + t * t / size)
    reach = t * math.sqrt(max(0, share * (1 - share)) / size + t * t / size ** 2 / 4) / (1 + t * t / size)
    return share, max(0, middle - reach), min(1, middle + reach)


class Luck:
    """How often cases pass with nothing changed, going by all runs in which nothing was changed.

    Every case has its own chance to pass. How much these chances differ shows in the cases that ran more than once.
    If a failed case never passes the second time, every case is either easy or too hard, and nothing is luck. The
    chances follow a beta distribution, and each shape of it counts as much as it fits the runs."""

    def __init__(self, cases):
        runs = self.groups(cases)
        self.twice = sum(number for (_, size), number in runs.items() if size > 1)
        self.known = self.twice >= MIN_CASES
        shapes = []
        for step in range(80):
            for part in range(60):
                middle, tight = (step + 0.5) / 80, 60 / (part + 0.5) - 1
                a, b = middle * tight, (1 - middle) * tight
                fit = sum(number * math.log(max(1e-300, self.chance(a, b, good, size - good)))
                          for (good, size), number in runs.items())
                shapes.append((fit, a, b))
        best = max(shapes)[0]
        limit = best - student(self.twice - 1) ** 2 / 2
        self.fitting = [(a, b) for fit, a, b in shapes if fit >= limit]
        self.shapes = [(math.exp(fit - best), a, b) for fit, a, b in shapes if fit > best - 15]
        self.weight, self.found = sum(weight for weight, _, _ in self.shapes), {}

    @staticmethod
    def groups(cases):
        """How many cases have the same number of passes in the same number of runs."""
        return Counter((sum(case.unchanged), len(case.unchanged)) for case in cases)

    @staticmethod
    def chance(a, b, good, bad):
        """How likely these passes and then these fails are for a case from one distribution."""
        found = 1.0
        for number in range(good):
            found *= (a + number) / (a + b + number)
        for number in range(bad):
            found *= (b + number) / (a + b + good + number)
        return found

    def expect(self, what):
        """The value of something that depends on the shape, over all shapes."""
        return sum(weight * what(a, b) for weight, a, b in self.shapes) / self.weight

    def next_pass(self, cases):
        """How often these cases pass the next time: the best guess, and the least and the most that is likely."""
        groups = self.groups(cases).items()

        def share(a, b):
            return sum(number * (a + good) / (a + b + size) for (good, size), number in groups) / len(cases)

        def spread(a, b):       # these cases can be a bit easier or harder than others with the same runs
            return sum(number * (a + good) * (b + size - good) / (a + b + size) ** 2 / (a + b + size + 1)
                       for (good, size), number in groups) / len(cases) ** 2

        guess, fitting = self.expect(share), [share(a, b) for a, b in self.fitting]
        reach = student(len(cases) - 1) * math.sqrt(self.expect(spread))
        return (guess, max(0, guess - math.hypot(guess - min(fitting), reach)),
                min(1, guess + math.hypot(max(fitting) - guess, reach)))

    def passing(self, case, passes, tries):
        """How likely a case passes exactly so many of its next tries."""
        good, bad = sum(case.unchanged), len(case.unchanged) - sum(case.unchanged)
        key = (good, bad, passes, tries)
        if key not in self.found:
            self.found[key] = math.comb(tries, passes) * self.expect(
                lambda a, b: self.chance(a + good, b + bad, passes, tries - passes))
        return self.found[key]

    def in_a_row(self, case, limit=0.05, most=30):
        """How often in a row a case has to pass before that would be rare with nothing changed."""
        return next((tries for tries in range(1, most + 1) if self.passing(case, tries, tries) < limit), None)


class Fix:
    """What the fix brought, apart from luck. All gains are parts of the pass rate."""

    def __init__(self, cases):
        self.cases, self.luck = cases, Luck(cases.cases)
        self.before = average([average(case.first) for case in cases.cases])
        self.rerun = [case for case in cases.failed if case.new]
        self.aimed = [case for case in self.rerun if case.aimed]
        self.seeming = sum(average(case.new) - average(case.first) for case in self.rerun) / cases.total
        twice = [case.first + case.again for case in cases.failed if len(case.first + case.again) > 1]
        self.cached = len(twice) >= MIN_CHECKED and not any(map(any, twice))        # no failed case ever passed
        now, low, high = around([average(case.new) for case in self.aimed])
        luck, least, most = self.luck.next_pass(self.aimed)
        if not self.luck.known:             # failed cases pass at most as often as all cases do
            luck, most = self.before, max(self.before, most)
        part = len(self.aimed) / cases.total
        self.passing, self.lucky = now * len(self.aimed), luck * len(self.aimed)
        self.gain = part * (now - luck)
        self.low = self.gain - part * math.hypot(now - low, most - luck)
        self.high = self.gain + part * math.hypot(high - now, luck - least)
        self.unlucky = 1 - self.luck.next_pass(cases.passed)[0]         # how often passed cases fail the next time
        self.net = self.compare() if cases.checked else None

    def compare(self):
        """The whole difference if cases that passed before ran again too. Luck cancels out in it, because about as
        many cases pass by luck as fail by bad luck."""
        cases, rerun = self.cases, self.rerun
        now, low, high = around([average(case.new) for case in rerun])
        broken, least, most = around([1 - average(case.new) for case in cases.checked])
        part, rest, scale = (len(rerun) / cases.total, len(cases.passed) / cases.total,
                             len(cases.passed) / len(cases.checked))
        gain = part * (now - average([average(case.first) for case in rerun])) - rest * broken
        each = [average(case.new) - average(case.first) for case in rerun]
        each += [-broken - scale * (1 - average(case.new) - broken) for case in cases.checked]
        each += [-broken] * (len(cases.passed) - len(cases.checked)) + [0.0] * (len(cases.failed) - len(rerun))
        new = part ** 2 * noise([average(case.new) for case in rerun]) + \
            rest ** 2 * noise([average(case.new) for case in cases.checked])
        old = student(cases.total - 1) ** 2 * max(0, noise(each) - new)
        return (gain, gain - math.sqrt((part * (now - low)) ** 2 + (rest * (most - broken)) ** 2 + old),
                gain + math.sqrt((part * (high - now)) ** 2 + (rest * (broken - least)) ** 2 + old))


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def be(number, past=False):
    return ("was" if past else "is") if number == 1 else ("were" if past else "are")


def times(number):
    return {1: "once", 2: "twice"}.get(number, f"{number} times")


def pct(share):
    return f"{100 * share:.1f}%"


def points(share):
    return f"{abs(100 * share):.1f}"


def change(share):
    """A difference in points with its sign, and never -0.0."""
    return f"{round(100 * share, 1) + 0.0:+.1f}"


def about(number):
    """A number of cases. It isn't whole if the cases ran several times."""
    return f"{round(number)}" if abs(number - round(number)) < 1e-6 else f"about {round(number)}"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def some(names, most=LISTED):
    """The first few names of a long list."""
    return listing(names if len(names) <= most + 1 else names[:most] + [f"{len(names) - most:,} more"])


def code(text):
    """A name from the file, safe inside a table."""
    return "`" + re.sub(r"\s+", " ", text).replace("`", "'").replace("|", "/")[:60] + "`"


def table(header, rows):
    return ["| " + " | ".join(row) + " |" for row in [header, ["---"] * len(header)] + rows]


def verdict(fix):
    cases, known, lucky = fix.cases, fix.luck.known, round(fix.lucky)
    group = f"{len(fix.aimed)} cases that failed with {cases.aim}" if cases.aim else f"{len(fix.aimed)} failed cases"
    passing = f"{about(fix.passing).capitalize()} of the {group} pass now" if fix.passing else \
        f"None of the {group} passes now"
    looks = f", {'which' if len(fix.aimed) == len(fix.rerun) else 'and with the other failed cases that'} looks like " \
            f"{points(fix.seeming)} points"
    if fix.net:
        gain, low, high = fix.net
        least, most = sorted((abs(low), abs(high)))
        size, broken = len(cases.checked), sum(1 - average(case.new) for case in cases.checked)
        text = f"**It isn't sure that the new version is better.** The difference is {change(gain)} points, and the " \
               f"real one is very likely between {change(low)} and {change(high)}. " if low <= 0 <= high else \
            f"**The new version is {'better' if gain > 0 else 'worse'} by {points(gain)} points**, and very likely " \
            f"by {points(least)} to {points(most)}. "
        if known:
            return text + f"{passing}, and about {lucky} would have passed anyway. {about(broken).capitalize()} of " \
                f"the {size} that passed before and ran again fail now, and about {round(fix.unlucky * size)} would " \
                "have failed anyway."
        if not broken:
            return text + f"{passing}{looks}. None of the {size} cases that passed before and ran again fails now. " \
                "By luck about as many would go one way as the other, so hardly any of the gain is luck."
        every = "" if size == len(cases.passed) else \
            f", which makes about {round(broken / size * len(cases.passed))} of all {len(cases.passed)}"
        return text + f"{passing}{looks}. But {about(broken)} of the {size} cases that passed before and ran again " \
            f"fail now{every}. By luck about as many go one way as the other, so only the difference counts."
    if not fix.passing:
        return f"**The fix repaired nothing.** {passing}."
    if not known and fix.low > 0:
        return f"**The fix helped, but this can't say how much.** {passing}{looks}. Some of them would have passed " \
               "anyway, and a single run of the old version doesn't show how many. Even if that is as much as it " \
               f"can be, the fix brought at least {points(fix.low)} points."
    if not known:
        return f"**This can't say whether the fix helped.** {passing}{looks}. But failed cases can pass the next " \
               "time with nothing changed, and a single run of the old version doesn't show how many do. Here it " \
               f"could be up to {lucky}. In public runs of agents it was about half of that on average, which would " \
               f"be {round(USUAL * fix.lucky)}."
    if fix.low > 0:
        start = f"**The fix brought about {points(fix.gain)} points, if the old version really ran again.** None of " \
                "the failed cases passed with nothing changed. That is rare, and a cache looks just like it, so " \
                "check that first. " if fix.cached else \
            f"**The fix brought about {points(fix.gain)} points, not the {points(fix.seeming)} it looks like.** "
        return start + f"{passing}, but about {lucky} would have passed anyway, with nothing changed. So about " \
            f"{round(fix.passing) - lucky} are thanks to the fix. The pass rate went from {pct(fix.before)} to about " \
            f"{pct(fix.before + fix.gain)}, if nothing changed for the cases that passed before."
    if fix.high < 0:
        return f"**The fix made it worse.** {passing}, but about {lucky} would have passed with nothing changed. The " \
               f"pass rate went down by about {points(fix.gain)} points."
    return f"**It isn't sure that the fix helped.** {passing}{looks}. But about {lucky} would have passed anyway, " \
           f"with nothing changed. That leaves {change(fix.gain)} points, and the real gain is very likely between " \
           f"{change(fix.low)} and {change(fix.high)}."


def often(runs):
    sizes = sorted({len(results) for results in runs})
    return times(sizes[0]) if len(sizes) == 1 else f"{sizes[0]} to {sizes[-1]} times"


def out_of(part, whole):
    return f"all {whole}" if part == whole else f"{part} of the {whole}"


def facts(fix):
    """What was run, and where luck shows."""
    cases, failed, passed = fix.cases, fix.cases.failed, fix.cases.passed
    lines = [f"{count(cases.total, 'case')}. " + (
        f"{len(passed)} passed before the fix and {len(failed)} failed." if cases.rounds == 1 else
        f"Each ran {times(cases.rounds)} before the fix. {len(passed)} passed every time and {len(failed)} failed at "
        "least once.")]
    lines.append(f"The new version ran {often([case.new for case in fix.rerun])} on "
                 f"{out_of(len(fix.rerun), len(failed))} "
                 "failed cases" + (f" and {often([case.new for case in cases.checked])} on "
                                   f"{out_of(len(cases.checked), len(passed))} that passed." if cases.checked else "."))
    again, others = [case for case in failed if case.again], [case for case in passed if case.again]
    if again:
        good = sum(average(case.again) for case in again)
        lines.append(f"The old version ran {often([case.again for case in again])} more on "
                     f"{out_of(len(again), len(failed))} failed cases"
                     + (f" and on {out_of(len(others), len(passed))} that passed" if others else "")
                     + f", with nothing changed. {about(good).capitalize() if good else 'None'} of the failed ones "
                     f"passed{', and that is luck' if good else ''}."
                     + (" A cache looks just like that." if fix.cached else ""))
    beside = [case for case in fix.rerun if not case.aimed]
    if beside:
        lines.append(f"{count(len(beside), 'failed case')} had other problems than {cases.aim}, so nothing was "
                     f"changed for them. {about(sum(average(case.new) for case in beside))} of them pass now too, and "
                     "that is luck.")
    if cases.rounds > 1:
        mixed = sum(0 < sum(case.first) < len(case.first) for case in cases.cases)
        lines.append(f"{count(mixed, 'case')} passed some runs before the fix and failed others, and that is luck.")
    if not fix.luck.known:
        lines.append("Nothing ran twice without a change, so the files don't show how much is luck."
                     if not fix.luck.twice else f"Only {count(fix.luck.twice, 'case')} ran twice without a change. It "
                     f"takes at least {MIN_CASES} to see how much is luck.")
    return [f"- {line}" for line in lines + cases.notes]


def rates(fix):
    """The pass rate as it looks, and as it is."""
    lucky = fix.seeming - fix.gain
    rows = [["Old version", pct(fix.before), ""],
            ["Failed cases again, with the fix", pct(fix.before + fix.seeming), change(fix.seeming)]]
    if fix.luck.known:
        rows += [["Failed cases again, with nothing changed", pct(fix.before + lucky), change(lucky)],
                 ["What the fix brought" + (" for the failed cases" if fix.net else ""), pct(fix.before + fix.gain),
                  f"{change(fix.gain)} ({change(fix.low)} to {change(fix.high)})"]]
    else:
        rows.append(["Failed cases again, with nothing changed", f"up to {pct(fix.before + lucky)}",
                     f"up to {change(lucky)}"])
    if fix.net:
        gain, low, high = fix.net
        rows.append(["New version on every case", pct(fix.before + gain),
                     f"{change(gain)} ({change(low)} to {change(high)})"])
    lines = table(["What was run", "Pass rate", "Gain"], rows)
    lines += ["", "Gains are in points of the pass rate."]
    if fix.luck.known or fix.net:
        lines[-1] += " The range holds the real one in about 95 of 100 cases."
    if fix.luck.known:
        until = sum(1 - fix.luck.passing(case, 0, 3) - average(case.first) for case in fix.rerun) / fix.cases.total
        lines[-1] += " More rounds bring more luck. If the failed cases ran until they pass, up to 3 times and with " \
                     f"nothing changed, the pass rate would look like {pct(fix.before + until)}."
    return lines


def repaired(fix):
    """Which of the cases are repaired, as far as anyone can tell."""
    cases, luck = fix.aimed, fix.luck
    chances = sorted((sum(luck.passing(case, good, len(case.new)) for good in range(sum(case.new), len(case.new) + 1)),
                      case.name) for case in cases)
    sure = max((place for place, (chance, _) in enumerate(chances, 1) if chance <= 0.1 * place / len(cases)),
               default=0)
    lines, tries = [], Counter(len(case.new) for case in cases)
    most = max(tries, key=tries.get)
    if most > 1:
        same = [case for case in cases if len(case.new) == most]
        lines += table(["Passes with the fix", "Cases", "With nothing changed"], [
            [f"{good} of {most}", f"{sum(sum(case.new) == good for case in same)}",
             f"about {round(sum(luck.passing(case, good, most) for case in same))}"]
            for good in range(most, -1, -1)]) + [""]
    names = [code(name) for _, name in chances[:sure]]
    if sure == 1:
        lines.append(f"Only {names[0]} passes too often for luck.")
    elif sure:
        lines.append(f"These {sure} pass too often for luck, and at most about 1 in 10 of them is a mistake: "
                     f"{some(names, 3 * LISTED)}.")
    else:
        lines.append("No single case can be called repaired yet.")
    records = Counter(len(case.unchanged) for case in cases if not any(case.unchanged))
    if records:
        size = max(records, key=records.get)
        needed = luck.in_a_row(next(case for case in cases
                                    if len(case.unchanged) == size and not any(case.unchanged)))
        if needed != 1:
            lines[-1] += f" A case that failed {times(size)} before has to pass {needed or 'more than 30'} times in " \
                         "a row with the fix before luck gets unlikely, below 5 in 100."
    return lines


def plan(fix):
    """Which runs would tell more."""
    cases, rows, lines = fix.cases, [], []
    left = [case for case in cases.passed if not case.new]
    chosen = sorted(random.Random(0).sample(range(len(left)), SAMPLE)) if len(left) > SAMPLE and not fix.net else []
    if fix.cached or not (fix.luck.known or fix.net):
        rows.append([f"{len(fix.aimed)}", "The old version on the failed cases, with nothing changed and no cache",
                     "How many would have passed anyway"])
    if chosen:
        rows.append([f"{SAMPLE}", f"The new version on {SAMPLE} of the cases that passed, picked at random",
                     "Whether the fix broke something. " + (
                         f"About {round(SAMPLE * fix.unlucky) or 'none'} of them would fail anyway" if fix.luck.known
                         else "Some of them would fail anyway")])
        lines = ["", "Picked at random: " + listing([code(left[place].name) for place in chosen]) + "."]
    if left:
        rows.append([f"{len(left)}", f"The new version on {'the other' if cases.checked else 'all'} {len(left)} "
                     "cases that passed", "The real pass rate. In a full run luck goes both ways"])
    _, low, high = fix.net or (0, fix.low, fix.high)
    if low <= 0 <= high and (fix.net or fix.luck.known):
        both = cases.cases if fix.net else fix.aimed
        rows.append([f"{4 * len(both)}", f"Both versions on {'all' if fix.net else 'the failed'} cases, 2 more times",
                     "Whether the gain is real. The range gets narrower"])
    return table(["Runs", "What to run", "What it shows"], rows) + lines if rows else []


def limits(fix):
    lines = ["Whether the fix helps with other cases. It was made with these failures in view.",
             "How much luck several rounds added. If the failed cases were fixed and run again more than once, run "
             "the last version on all cases once."]
    if not fix.net:
        lines.insert(0, "What the fix broke. The cases that passed before didn't run again.")
    if len(fix.aimed) < len(fix.rerun):
        lines.append(f"Whether the cases with other problems pass by luck as often as those with {fix.cases.aim}. "
                     "This takes it that they do.")
    return [f"- {line}" for line in lines]


def report(cases):
    fix = Fix(cases)
    lines = ["# How much of the fix is luck", "", verdict(fix), "", *facts(fix),
             "", "## The pass rate", "", *rates(fix)]
    if fix.luck.known:
        lines += ["", "## Which cases are repaired", "", *repaired(fix)]
    steps = plan(fix)
    if steps:
        lines += ["", "## What to run next", "", *steps]
    print("\n".join(lines + ["", "## What this can't tell", "", *limits(fix)]))


def main():
    parser = argparse.ArgumentParser(description="How much of an improvement is luck when only the failed cases were "
                                                 "run again after a fix?")
    parser.add_argument("before", help="results of the old version for all cases, as CSV or JSON")
    parser.add_argument("after", nargs="?", help="results of the new version, for the failed cases or for all")
    parser.add_argument("--again", metavar="FILE", help="results of the old version, run again on the failed cases")
    parser.add_argument("--old", help="the name of the old version, if one file holds both")
    parser.add_argument("--new", help="the name of the new version, if one file holds both")
    parser.add_argument("--for", dest="aim", metavar="KIND", help="the kind of failure that the fix was meant for")
    parser.add_argument("--full-run", action="store_true", help="the new version really ran on all cases")
    parser.add_argument("--pass-mark", type=float, help="the score from which a run passes")
    parser.add_argument("--case", help="the column with the case")
    parser.add_argument("--result", help="the column that says whether a run passed")
    parser.add_argument("--run", help="the column with the number of the run")
    parser.add_argument("--version", help="the column with the version")
    parser.add_argument("--failure", help="the column with the kind of failure")
    report(Cases(parser.parse_args()))


if __name__ == "__main__":
    main()
