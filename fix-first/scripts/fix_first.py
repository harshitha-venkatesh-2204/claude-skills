"""Works out how far the pass rate would rise if one kind of failure were fixed, and which kind to fix first.

Usage:
    python fix_first.py runs.csv > report.md

runs.csv holds one row per run with what went wrong in it, and nothing for a run that passed. It can say everything
that went wrong or only the first thing. If tasks were run several times, it should also say which task it was.
The script shows what each fix would bring, with a range, which kinds could be the best one, and what comes next.
Needs Python 3.9 or later and nothing else.
"""

import argparse
import csv
import difflib
import io
import json
import math
import re
import sys
from collections import Counter
from typing import NamedTuple

FAILURE_NAMES = ["failures", "failure", "failure_modes", "failure_mode", "failure_types", "failure_type",
                 "failure_categories", "failure_category", "failure_reason", "failure_kind", "first_failure",
                 "error_types", "error_type", "error_categories", "error_category", "errors", "error", "issues",
                 "issue", "problems", "problem", "what_went_wrong", "root_cause", "cause", "reasons", "reason",
                 "labels", "label", "categories", "category", "tags", "tag", "mode", "kind", "type", "outcome",
                 "result", "verdict", "status"]
CHECK_NAMES = ["check", "check_name", "criterion", "assertion", "metric", "rubric"]       # one row for each check
TASK_NAMES = ["task_id", "question_id", "qid", "case_id", "item_id", "test_id", "example_id", "scenario_id",
              "instance_id", "request_id", "task", "question", "case", "item", "test", "example", "scenario",
              "instance", "request", "task_name", "case_name", "prompt", "input", "id"]
RUN_NAMES = ["run_id", "trace_id", "trajectory_id", "conversation_id", "session_id", "simulation_id", "sample_id",
             "run", "trace", "trajectory", "conversation", "session", "simulation", "sample", "trial", "attempt",
             "epoch", "repeat", "seed"]
MODEL_NAMES = ["model", "model_name", "agent", "system", "setup", "config", "setting", "variant", "arm", "version",
               "submission"]
RESULT_NAMES = ["result", "correct", "is_correct", "passed", "pass", "success", "resolved", "solved", "ok", "met",
                "score", "reward", "grade", "mark", "verdict", "outcome", "status"]
STEP_NAMES = ["failed_step", "failure_step", "first_failure_step", "failed_at", "step", "step_index", "turn",
              "turn_index", "stage", "phase"]
YES = {"1", "1.0", "true", "yes", "y", "pass", "passed", "correct", "c", "right", "success", "succeeded", "resolved",
       "solved", "met", "ok"}
NO = {"0", "0.0", "false", "no", "n", "fail", "failed", "incorrect", "i", "wrong", "failure", "unresolved",
      "unsolved", "not met"}
MIN_FAILED = 10
FEW = 30                  # with fewer failed runs the ranges are rough
UNSURE = 0.2              # saved runs pass more or less often than others, by about this. Measured on real runs
SHOWN = 12
LISTED = 6
PATH = 5
MOST = 10_000
END = math.inf


def fail(message):
    print(f"fix_first: {message}", file=sys.stderr)
    sys.exit(2)


# Reading files

def read_rows(path):
    """The rows of a file, and the number that the first of them has in it."""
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
    return rows, 1 if start in "[{" else 2


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def plain(text):
    """Wrong date, wrong_date and Wrong-Date all become "wrongdate"."""
    return re.sub(r"[\s_\-/]+", "", text).lower()


# What people write when nothing went wrong, and names that don't say what did
NOTHING = {plain(name) for name in ("", "none", "n/a", "null", "nan", "ok", "pass", "passed", "success", "correct",
                                    "no failure", "no failures", "no error", "no errors", "no issue", "no issues",
                                    "nothing", "fine", "good", "right", "solved", "resolved", "complete",
                                    "completed", "done", "finished", "[]", "{}", "0", "0.0", "false", "no")}
VAGUE = {plain(name) for name in ("other", "others", "unknown", "misc", "miscellaneous", "unclear", "unsorted",
                                  "uncategorized", "unclassified", "something else", "rest", "various", "failed",
                                  "fail", "failure", "error", "wrong", "incorrect", "1", "1.0", "true", "yes")}


def number_from(text):
    try:
        number = float(text.rstrip("%")) / (100 if text.endswith("%") else 1)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def names_in(text, commas=False):
    """The failures that one cell holds. It can be a list."""
    text = text.strip()
    if text[:1] == "[" and text[-1:] == "]":
        text = re.sub(r"""["']\s*,\s*["']""", ";", text[1:-1])
        commas = commas or not re.search(r"""["']""", text)
    parts = [part.strip(" \"'") for part in re.split(r"[;|\n,]" if commas else r"[;|\n]", text)]
    return [part for part in parts if plain(part) not in NOTHING]


class Run(NamedTuple):
    name: str
    task: object
    passed: bool
    kinds: tuple = ()     # what went wrong, in the order in which it was noted
    place: float = END    # the step of the first failure, or how far a run got that passed


class Runs:
    """The runs of the file: which task each belongs to, whether it passed, and what went wrong."""

    def __init__(self, args):
        self.args, self.path, self.notes, self.names, self.strange = args, args.file, [], {}, set()
        self.rows, self.start = read_rows(args.file)
        self.columns = list(dict.fromkeys(name for row in self.rows for name in row))
        self.same = self.renamed(args.same)
        self.stages = {self.same.get(plain(name), plain(name)): float(place)
                       for place, name in enumerate(split_names(args.order), 1)}
        self.choose_columns()
        self.collect()
        self.check()
        self.place_runs()

    def renamed(self, text):
        """--same "wrong day=wrong date" makes one kind of the two."""
        pairs = {}
        for pair in split_names(text):
            old, sign, new = pair.partition("=")
            if not sign or not old.strip() or not new.strip():
                fail(f"--same takes pairs such as \"wrong day=wrong date\", not {pair!r}.")
            pairs[plain(old)] = plain(new)
            self.names[plain(new)] = new.strip()
        return pairs

    # Which column is which

    def known(self, names):
        """The columns that have one of the known names, the best known name first."""
        lower = {column.lower().replace(" ", "_"): column for column in self.columns}
        return [lower[name] for name in names if name in lower]

    def named(self, text):
        """The columns that the person named."""
        for name in split_names(text):
            if name not in self.columns:
                fail(f"No column named {name!r} in {self.path}. The columns are: {', '.join(self.columns)}.")
        return split_names(text)

    def choose_columns(self):
        args = self.args
        self.checks, self.flags = self.named(args.checks), self.named(args.failure)
        if self.checks and self.flags:
            fail("Use --failure or --checks, not both.")
        used = {*self.checks, *self.flags}

        def pick(wanted, names, fits=lambda name: True):
            chosen = (self.named(wanted) or [name for name in self.known(names) if name not in used and fits(name)]
                      or [None])[0]
            used.add(chosen)
            return chosen

        self.model_col = pick(args.model, MODEL_NAMES, lambda name: len({row.get(name) for row in self.rows}) > 1)
        self.run_col = pick(args.run, RUN_NAMES)
        self.task_col = pick(args.task, TASK_NAMES)
        self.result_col = pick(args.result, RESULT_NAMES, self.is_result)
        self.step_col = None if args.step == "none" else pick(args.step, STEP_NAMES)
        self.failure_col, self.by_check = self.flags.pop() if len(self.flags) == 1 else None, False
        if not self.failure_col and not self.flags and not self.checks:
            self.failure_col = pick(None, FAILURE_NAMES, self.is_failure)
            if not self.failure_col and self.result_col:
                self.failure_col = pick(None, CHECK_NAMES, lambda name: len({row.get(name) for row in self.rows}) > 1)
                self.by_check = bool(self.failure_col)
        if not (self.failure_col or self.flags or self.checks):
            fail(f"Could not find what went wrong in {self.path}. Name its column with --failure. If there is one "
                 "column for each kind, name them all: with --failure when a 1 says that it went wrong, or with "
                 f"--checks when a 1 says that it was fine. The columns are: {', '.join(self.columns)}.")
        if self.by_check and not self.run_col:
            self.run_col = self.task_col            # one run of each task, with a row for each check
            if not self.task_col:
                fail(f"{self.path} has a row for each check. Name the column that says which run it belongs to with "
                     "--run.")

    def is_result(self, column):
        """Whether a column says right or wrong, or holds a score."""
        texts = [row[column].lower() for row in self.rows if row.get(column)]
        return bool(texts) and all(text in YES or text in NO or number_from(text) is not None for text in texts)

    def is_failure(self, column):
        """Whether a column says what went wrong. One that is filled for the runs that passed says something else."""
        good = [row for row in self.rows if self.result_col and self.passes(row.get(self.result_col, ""))]
        filled = sum(bool(names_in(row.get(column, ""))) for row in good)
        return filled <= len(good) / 2 and any(names_in(row.get(column, "")) for row in self.rows)

    # What the rows say

    def key(self, name):
        key = self.same.get(plain(name), plain(name))
        self.names.setdefault(key, name)
        return key

    def passes(self, text):
        """Whether a result is good enough, or None if there is none."""
        word, number = text.lower(), number_from(text)
        if self.args.pass_mark is not None and number is not None:
            return number >= self.args.pass_mark
        if word in YES or word in NO:
            return word in YES
        if plain(text) in ("", "na", "nan", "null", "none"):
            return None
        fail(f"{text!r} is neither right nor wrong."
             + ("" if number is None else " Say from which score a run passes, such as --pass-mark 0.5."))

    def went_wrong(self, row):
        """What went wrong according to one row."""
        if self.checks:
            return [self.key(name) for name in self.checks if self.passes(row.get(name, "")) is False]
        if self.flags:
            return [self.key(name) for name in self.flags if plain(row.get(name, "")) not in NOTHING]
        return [self.key(name) for name in names_in(row.get(self.failure_col, ""), self.commas)]

    def split_at_commas(self):
        """Commas divide a cell only if nothing else does and the parts come back in other cells."""
        cells = {row.get(self.failure_col, "") for row in self.rows}
        if not any("," in cell for cell in cells) or any(sign in cell for cell in cells for sign in ";|\n"):
            return False
        return len({plain(name) for cell in cells for name in names_in(cell, True)}) < len(cells)

    def step(self, row, result):
        """How far a run had got at this row, as a number, or None."""
        text = row.get(self.step_col, "") if self.step_col else ""
        if not self.stages:
            return number_from(text)
        if text and plain(text) not in self.stages and result is False:
            self.strange.add(text)
        return self.stages.get(plain(text)) if result is False else None

    def choose_rows(self):
        """The rows of the one model that the report is about, with their number in the file."""
        rows, wanted = list(enumerate(self.rows, self.start)), self.args.models
        if wanted == "all" or not wanted and not self.model_col:
            return rows
        if not self.model_col:
            fail(f"Could not find the column with the model in {self.path}. Name it with --model.")
        found = Counter(row.get(self.model_col, "") for row in self.rows)
        if wanted and wanted not in found:
            fail(f"No runs of {wanted!r}. The names in {self.model_col} are: {', '.join(found)}.")
        if not wanted and len(found) > 1:
            fail(f"{self.path} has runs of {len(found)} models: {some(list(found))}. Each has its own failures, so "
                 f"name one, such as --models \"{next(iter(found))}\". To count them all together, use --models all.")
        return [(number, row) for number, row in rows if not wanted or row.get(self.model_col, "") == wanted]

    def collect(self):
        """Puts the rows of each run together."""
        self.commas = bool(self.failure_col) and self.split_at_commas()
        groups, rows = {}, self.choose_rows()
        for number, row in rows:
            model, task, run = (row.get(column, "") if column else ""
                                for column in (self.model_col, self.task_col, self.run_col))
            groups.setdefault((model, task, run) if run else number, []).append((number, row))
        self.alike = not self.run_col and len({row.get(self.task_col, "") for _, row in rows}) < len(rows)
        numbers = [one[2] for one in groups if isinstance(one, tuple)]
        self.again = len(set(numbers)) < len(numbers)       # the numbers of the runs start again for each task
        found = [self.one_run(one, rows) for one, rows in groups.items()]
        self.runs = [run for run in found if run]
        self.passed = [run for run in self.runs if run.passed]
        self.failed = [run for run in self.runs if not run.passed]
        self.read = [run for run in self.failed if run.kinds]
        gone = len(found) - len(self.runs)
        if gone:
            self.notes.append(f"{count(gone, 'run')} without a result {'was' if gone == 1 else 'were'} left out.")
        if len(self.runs) < MIN_FAILED <= len(rows):
            fail(f"These {len(rows):,} rows seem to hold only {count(len(self.runs), 'run')}. Name the column with the "
                 "task with --task, and the one that tells the runs of a task apart with --run.")

    def one_run(self, one, rows):
        """A run with all that its rows say. It passed if none of them says otherwise."""
        wrong, results, steps, noted = [], [], [], False
        for number, row in rows:
            kinds = self.went_wrong(row)
            result = self.passes(row.get(self.result_col, "")) if self.result_col else not kinds
            if result is None and kinds:
                result = False
            step = self.step(row, result)
            results.append(result)
            noted = noted or bool(kinds) and not self.by_check
            if step is not None:
                steps.append(step)
            if result is False:
                wrong += [(END if step is None else step, number, place, kind) for place, kind in enumerate(kinds)]
        if self.by_check and len({row.get(self.failure_col) for _, row in rows}) < len(rows):
            fail(f"{self.failure_col} has the same name twice in one run. Name the column that tells the runs apart "
                 "with --run.")
        if all(result is None for result in results):
            return None
        number, row = rows[0]
        task, name = row.get(self.task_col, "") if self.task_col else "", self.call(row, number)
        if False not in results:            # what was noted in a run that passed only has to be counted
            far = max(steps, default=0)
            return Run(name, task or one, True, ("noted",) if noted else (), far if far > 0 else END)
        wrong.sort()
        return Run(name, task or one, False, tuple(dict.fromkeys(kind for *_, kind in wrong)),
                   wrong[0][0] if wrong else END)

    def call(self, row, number):
        """A name under which the person can find a run again."""
        task, run = (" ".join(row.get(column, "").split()) if column else ""
                     for column in (self.task_col, self.run_col))
        task, run = (text if len(text) <= 40 else text[:37] + "..." for text in (task, run))
        if task and self.again:
            return f"{code(task)} {self.run_col.lower().replace('_', ' ')} {run}"
        return f"row {number}" if self.alike or not run + task else code(run or task)

    def check(self):
        """Stops when the file can't answer the question, and settles what it holds."""
        args, failed, read = self.args, len(self.failed), len(self.read)
        self.spoiled = sum(bool(run.kinds) for run in self.passed)
        turned = f" If a 1 in these columns means the opposite, use {'--failure' if self.checks else '--checks'}." \
            if self.checks or self.flags else ""
        if self.spoiled > len(self.passed) / 2 and turned:
            fail(f"Most of the runs that passed have something wrong in the {len(self.checks or self.flags)} columns."
                 + turned)
        if read < MIN_FAILED:
            fail(f"{count(read, 'failed run')} with a reason {'is' if read == 1 else 'are'} too few to go by. Read at "
                 f"least {MIN_FAILED}, or better 50.")
        kinds = Counter(kind for run in self.read for kind in run.kinds)
        lonely = sum(number == 1 for number in kinds.values())
        if self.failure_col and lonely > read / 2:
            fail(f"{lonely:,} texts in {self.failure_col} come up only once in {read:,} failed runs. Sort them into a "
                 "few kinds first, with a short name for each.")
        if all(kind in VAGUE for kind in kinds):
            fail(f"{self.path} doesn't say what went wrong, only {listing([self.names[kind] for kind in kinds])}. Read "
                 "the failed runs and give each failure a name first.")
        self.several = sum(len(run.kinds) > 1 for run in self.read)
        single = not self.several and bool(self.failure_col) and not self.by_check
        self.first = args.noted == "first" or args.noted is None and single
        if args.pass_rate is not None:
            self.rate = args.pass_rate / 100
        elif self.passed:
            self.rate = len(self.passed) / (len(self.passed) + failed)
        else:
            fail(f"No run in {self.path} passed.{turned} If it only holds failed runs, add the share of all runs that "
                 "pass, such as --pass-rate 70, or --pass-rate 0 if there really is none. If some of these passed, "
                 "name the column that says so with --result.")
        if self.first and not self.rate:
            fail("No run passes, so nothing shows how a run would go on after its first failure. Note everything that "
                 "is wrong in each run, and use --noted all.")

    def place_runs(self):
        """How far each run got, if only its first failure is known. Without steps, the kinds can have an order."""
        self.placed = self.first and any(run.place < END for run in self.read)
        if not self.first:
            if self.stages or self.args.step and self.step_col:
                self.notes.append("Everything that went wrong was noted, so the order makes no difference here.")
            return
        if self.stages and not self.placed and not self.args.step:
            self.strange = {self.names[run.kinds[0]] for run in self.read if run.kinds[0] not in self.stages}
            self.read = [run._replace(place=self.stages.get(run.kinds[0], 0)) for run in self.read]
            self.placed = True
        if self.stages and self.strange:
            fail("--order has to name all kinds of failure, or all values of the column with the stage. These are "
                 f"missing: {', '.join(sorted(self.strange))}.")
        lost = sum(run.place == END for run in self.read) if self.placed else 0
        if lost:
            self.notes.append(f"{count(lost, 'failed run')} without a step count{'s' if lost == 1 else ''} as failed "
                              "at the start.")
            self.read = [run._replace(place=0) if run.place == END else run for run in self.read]
        if self.step_col and not self.stages and not self.placed:
            self.notes.append(f"To make use of the column {code(self.step_col)}, add `--order` with its stages, the "
                              "earliest first.")


# The calculation

def student(free):
    """How many standard errors hold 95 of 100 cases."""
    z, free = 1.959964, max(3, free)
    return z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2) + \
        (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * free ** 3)


def around(share, error, size, t):
    """Wilson's range for a share. It also works close to 0% and 100%, where the usual one doesn't."""
    if error > 1e-9 and 0 < share < 1:
        size = min(size, share * (1 - share) / error ** 2)
    middle = (share + t * t / size / 2) / (1 + t * t / size)
    reach = t * math.sqrt(max(0, share * (1 - share)) / size + t * t / size ** 2 / 4) / (1 + t * t / size)
    return max(0, middle - reach), min(1, middle + reach)


class Fixes:
    """What the pass rate would be without some of the failures."""

    def __init__(self, runs):
        self.runs, self.first, self.names = runs, runs.first, runs.names
        self.read = [run._replace(kinds=run.kinds[:1]) for run in runs.read] if self.first else runs.read
        self.rate, self.fails, self.given = runs.rate, 1 - runs.rate, runs.args.pass_rate is not None
        self.whole = not self.given and len(self.read) == len(runs.runs) - len(runs.passed)
        self.each = self.fails / len(self.read)         # what one failed run counts, as a share of all runs
        self.count = Counter(kind for run in self.read for kind in run.kinds)
        self.share = {kind: number * self.each for kind, number in self.count.items()}
        self.only = Counter(run.kinds[0] for run in self.read if len(run.kinds) == 1)
        self.sets = Counter(frozenset(run.kinds) for run in self.read)
        self.tasks = {run.task for run in (self.read if self.given else runs.runs)}
        self.t = student(len(self.tasks) - 1)
        self.apart = Counter()          # by how much each task fails more or less often than usual
        if not self.given:
            for run in runs.runs:
                self.apart[run.task] += ((not run.passed) - self.fails) / len(runs.runs)
        if self.first:
            self.sort_places()
        self.chance = {kind: self.chances({kind}) for kind in self.count}
        self.gain = {kind: self.each * sum(chances) for kind, chances in self.chance.items()}
        ranked = sorted(self.count, key=lambda kind: (-self.gain[kind], -self.count[kind]))
        self.order = [kind for kind in ranked if kind not in VAGUE]
        self.vague = [kind for kind in ranked if kind in VAGUE]
        self.rivals = [kind for kind in self.order[1:] for gap, _, reach in [self.ahead(self.order[0], kind)]
                       if gap <= reach]                 # the kinds that could bring as much as the first one

    def sort_places(self):
        """Puts the runs in the order of how far they got, the longest first, with what each of them counts."""
        passed, placed = self.runs.passed, self.runs.placed
        rows = [(run.place if placed else 0, run.task, number, self.each) for number, run in enumerate(self.read)]
        rows += [(run.place if placed else 0, run.task, None, self.rate / len(passed)) for run in passed]
        if not passed:
            rows.append((END if placed else 0, None, None, self.rate))
        self.places = {}
        for place, *row in sorted(rows, key=lambda row: -row[0]):
            self.places.setdefault(place, []).append(row)

    def chances(self, fixed):
        """For each failed run, how likely it passes when these kinds never happen.

        If everything that went wrong was noted, a run passes when nothing else is left. If only the first failure was
        noted, nobody knows what would have come next. Then a saved run goes on like the other runs that got as far:
        those of the same task, and all others together count as much as half a run."""
        if not self.first:
            return [float(fixed.issuperset(run.kinds)) for run in self.read]
        found, half = [0.0] * len(self.read), self.each / 2
        whole, good, of, well = 0.0, 0.0, Counter(), Counter()
        for rows in self.places.values():
            saved = []
            for task, number, weight in rows:
                if number is not None and self.read[number].kinds[0] in fixed:
                    saved.append((task, number))
                    continue
                whole += weight
                of[task] += weight
                if number is None:
                    good += weight
                    well[task] += weight
            usual = good / whole if whole else self.rate
            for task, number in saved:
                found[number] = (well[task] + half * usual) / (of[task] + half)
            for task, number in saved:
                whole, good = whole + self.each, good + self.each * found[number]
                of[task] += self.each
                well[task] += self.each * found[number]
        return found

    def after(self, fixed):
        """The pass rate without these kinds."""
        if self.first:
            return self.rate + self.each * sum(self.chances(fixed))
        return self.rate + self.each * sum(number for kinds, number in self.sets.items() if kinds <= fixed)

    def error(self, chances):
        """The standard error of a gain. The runs of one task are alike, so it compares whole tasks."""
        middle = sum(chances) / len(chances)
        parts = Counter({task: part * middle for task, part in self.apart.items()})
        for run, chance in zip(self.read, chances):
            parts[run.task] += self.each * (chance - middle)
        size = max(2, len(self.tasks))
        return math.sqrt(size / (size - 1) * sum(part ** 2 for part in parts.values()))

    def loose(self, *kinds):
        """How much further off a gain can be, because nobody knows how the saved runs would go on. That is most when
        they pass half of the time, and nothing when they all pass or all fail."""
        spread = sum(self.gain[kind] * max(0, self.share[kind] - self.gain[kind]) for kind in kinds)
        return 1.96 * 2 * UNSURE * math.sqrt(spread) if self.first else 0

    def range(self, kind):
        gain, size = self.gain[kind], len(self.read) / self.fails
        low, high = around(gain, self.error(self.chance[kind]), size, self.t)
        with_it = [float(kind in run.kinds) for run in self.read]
        most = around(self.share[kind], self.error(with_it), size, self.t)[1]
        return max(0, gain - math.hypot(gain - low, self.loose(kind))), \
            min(most, gain + math.hypot(high - gain, self.loose(kind)))

    def ahead(self, one, two):
        """How much more the first fix brings than the second, how far luck can move that, and how far it can be off
        in all."""
        luck = self.t * self.error([a - b for a, b in zip(self.chance[one], self.chance[two])])
        return self.gain[one] - self.gain[two], luck, math.hypot(luck, self.loose(one, two))

    def enough(self, one, two):
        """About how many more runs it takes to tell two fixes apart, if the gap stays as it is, or None."""
        gap, luck, _ = self.ahead(one, two)
        rest, size = gap ** 2 - self.loose(one, two) ** 2, len(self.runs.runs) if self.whole else len(self.read)
        return max(10, 10 * math.ceil(size * (luck ** 2 / rest - 1) / 10)) if rest > 1e-12 else None

    def path(self):
        """The best fix, then the best one after it, and so on."""
        fixed, found = set(), []
        while len(found) < min(PATH, len(self.order)):
            rates = {kind: self.after(fixed | {kind}) for kind in self.order if kind not in fixed}
            best = max(rates, key=lambda kind: (rates[kind], self.count[kind]))
            fixed.add(best)
            found.append((best, rates[best]))
        return found

    def best_pair(self):
        """The two fixes that bring most together, with the pass rate after them. The best single one need not be
        among them."""
        often = sorted(self.order, key=lambda kind: -self.count[kind])[:2 * SHOWN]
        return max(((self.after({one, two}), one, two) for number, one in enumerate(often)
                    for two in often[number + 1:]), default=None)

    def together(self):
        """Pairs of kinds that share many runs, so that one may cause the other. Each comes with the runs, and with
        what fixing the first or the second brings if it causes the other."""
        found = []
        for number, one in enumerate(self.order):
            for two in self.order[number + 1:]:
                both = [run for run in self.read if one in run.kinds and two in run.kinds]
                rare, often = sorted((one, two), key=lambda kind: self.count[kind])
                shared, extra = len(both) / self.count[rare], self.each * self.sets[frozenset((one, two))]
                if len(both) < 3 or shared < 0.5 or shared < 2 * self.share[often] or not extra:
                    continue
                before = sum(run.kinds.index(one) < run.kinds.index(two) for run in both)
                cause, result = (one, two) if 2 * before >= len(both) else (two, one)       # mostly noted first
                found.append((both, cause, result, self.gain[cause] + extra, self.gain[result] + extra))
        return sorted(found, key=lambda pair: -len(pair[0]))[:3]


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def some(names, most=6):
    """The first few names of a long list."""
    return listing(names if len(names) <= most + 1 else names[:most] + [f"{len(names) - most:,} more"])


def tenths(gap, sign=""):
    """A difference in points with one decimal."""
    text = f"{100 * gap:{sign}.1f}"
    return "0.0" if float(text) == 0 else text


def points(gap):
    return f"{tenths(gap)} point{'' if tenths(gap) == '1.0' else 's'}"


def change(gain, low, high):
    """A gain with its range, as in +2.1 (0.9 to 3.3)."""
    return f"{tenths(gain, '+')} ({tenths(low)} to {tenths(high)})"


def code(name):
    """A name inside a sentence."""
    return "`" + name.replace("`", "'") + "`"


def part(fixes, kind):
    """How many of the runs with a failure would pass without it."""
    many, saved = fixes.count[kind], round(sum(fixes.chance[kind]))
    return f"all {many:,}" if saved == many else f"about {saved:,} of the {many:,}"


def table(heads, rows):
    for cells in [heads, ["---"] * len(heads)] + rows:
        print("| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |")
    print()


def report(runs):
    fixes = Fixes(runs)
    print("# What to fix first\n")
    print(verdict(fixes) + "\n")
    print("".join(f"- {note}\n" for note in find_notes(fixes)))
    print_gains(fixes)
    print_path(fixes)
    if not fixes.first:
        print_together(fixes)
    print_limits(fixes)


def verdict(fixes):
    names, first = fixes.names, fixes.order[0]
    gain, (low, high), now = fixes.gain[first], fixes.range(first), fixes.rate
    if not gain:
        text = f"**No single fix makes a failed run pass.** In each of the {len(fixes.read):,} failed runs something " \
               "else is wrong too."
        pair = fixes.best_pair()
        if pair and pair[0] > now:
            text += f" The best two to fix are {code(names[pair[1]])} and {code(names[pair[2]])}. Together they " \
                    f"bring {points(pair[0] - now)}."
        return text
    if fixes.rivals:
        others = listing([code(names[kind]) for kind in fixes.rivals]) if len(fixes.rivals) < 4 else \
            f"{len(fixes.rivals)} others"
        text = f"**{code(names[first])} looks like the best one to fix first, but {others} could bring as much.** " \
               f"Take the one that is easiest to fix. Fixing {code(names[first])} "
    else:
        text = f"**Fix {code(names[first])} first.** It "
    text += f"would take the pass rate from {pct(now)} to about {pct(now + gain)}. That is {points(gain)} more, and " \
            f"very likely between {tenths(low)} and {tenths(high)}. {why(fixes)}"
    pairs = [] if fixes.first else fixes.together()
    linked = [(brings, one, two) for _, one, two, brings, _ in pairs]
    if not fixes.runs.failure_col or fixes.runs.by_check:       # nothing says which of the two came first
        linked += [(back, two, one) for _, one, two, _, back in pairs]
    brings, cause, result = max(linked, default=(0, first, first))
    if cause != first and float(tenths(brings)) > float(tenths(gain)):
        text += f" If {code(names[cause])} is what causes {code(names[result])}, though, fixing it brings more: " \
                f"{points(brings)}. Find that out first."
    return text


def why(fixes):
    """What the plain count of failures would have said, and why it is wrong."""
    names, first = fixes.names, fixes.order[0]
    top = max(fixes.order, key=lambda kind: fixes.count[kind])
    number, more = fixes.count[first], fixes.count[top] - fixes.only[top]
    if fixes.count[top] > number:
        return f"The most common one is {code(names[top])}, in {fixes.count[top]:,} runs against {number:,}. But " + \
            ("fewer of the runs that get past it would pass" if fixes.first else
             f"in {more:,} of them something else is wrong too") + \
            f", so fixing it brings {points(fixes.gain[top])}."
    looks, more = points(fixes.share[first]), number - fixes.only[first]
    if fixes.first:
        return f"{count(number, 'run')} failed on it, which looks like {looks}. But a run that gets past it can " \
               f"still fail later. Going by the other runs, {part(fixes, first)} would pass."
    if not more:
        return f"It is in {count(number, 'run')}, and nothing else is wrong in them."
    return f"It is in {count(number, 'run')}, which looks like {looks}. But in {more:,} of them something else is " \
           "wrong too."


def find_notes(fixes):
    """What the numbers rest on, and what the person should check before using them."""
    runs, total, read = fixes.runs, len(fixes.runs.runs), len(fixes.read)
    failed, tasks = total - len(runs.passed), len({run.task for run in runs.runs})
    columns = runs.checks or runs.flags or [runs.failure_col]
    notes = [count(total, "run") + (f" of {count(tasks, 'task')}" if tasks < total else "")
             + (f", {len(runs.passed):,} passed and {failed:,} failed." if runs.passed else ", all failed.")
             + " What went wrong comes from "
             + (listing([code(name) for name in columns]) if len(columns) < 5 else f"{len(columns)} columns")
             + (f", and whether a run passed from {code(runs.result_col)}." if runs.result_col else ".")]
    if runs.args.noted is None and runs.failure_col and not runs.by_check:
        notes.append("No run has more than one failure, so this takes it that only the first one was noted. If "
                     "everything that went wrong was noted, add `--noted all`." if fixes.first else
                     f"{count(runs.several, 'run')} {'has' if runs.several == 1 else 'have'} more than one failure, so "
                     "this takes it that everything that went wrong was noted. If most runs were only read up to the "
                     "first failure, add `--noted first`.")
    if read < failed:
        notes.append(f"{count(failed - read, 'failed run')} {'has' if failed - read == 1 else 'have'} no reason. The "
                     f"{read:,} others stand for {'it' if failed - read == 1 else 'them'} too. That only works if "
                     "they were picked at random.")
    if fixes.given:
        notes.append(f"The pass rate of {pct(runs.rate)} was given, so the ranges take it as exact.")
    if runs.spoiled:
        notes.append(f"{count(runs.spoiled, 'run')} passed although something was noted in "
                     f"{'it' if runs.spoiled == 1 else 'them'}. That counts as passed.")
    if read < FEW:
        notes.append(f"{count(read, 'failed run')} with a reason can only give a rough idea. Better read 50 or more.")
    for kind in fixes.vague:
        notes.append(f"{code(fixes.names[kind])} has {count(fixes.count[kind], 'run')}, but it isn't one thing that "
                     "can be fixed. Read them and give what went wrong a name.")
    close = [(code(fixes.names[one]), code(fixes.names[two])) for number, one in enumerate(fixes.order)
             for two in fixes.order[number + 1:] if alike(fixes.names[one], fixes.names[two])]
    if close:
        pairs = [" and ".join(pair) for pair in close]
        notes.append(f"These may be the same: {some(pairs, 3)}. If so, run this again with `--same`.")
    if fixes.first and runs.placed:
        notes.append("How far a run got before it failed comes from " +
                     (f"{code(runs.step_col)}. If that says something else, add `--step none`." if runs.step_col else
                      "the order of the failures."))
    if fixes.first and tasks == total:
        notes.append("No task was run twice, so nothing shows which tasks are hard. Failed runs are often on harder "
                     "ones, and then the fixes bring less than this says.")
    return notes + runs.notes


def alike(one, two):
    """Whether two names differ in no more than the ending or the spelling of a word."""
    one, two = re.findall(r"\w+", one.lower()), re.findall(r"\w+", two.lower())
    return len(one) == len(two) and all(
        a == b or not re.search(r"\d", a + b) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8
        for a, b in zip(one, two))


def print_gains(fixes):
    first, names, kinds, rows = fixes.order[0], fixes.names, fixes.order + fixes.vague, []
    print("## What each fix would bring\n")
    for kind in kinds[:SHOWN]:
        best = "-" if kind in VAGUE else "no" if not fixes.gain[first] or kind not in [first, *fixes.rivals] else \
            "could be" if fixes.rivals else "yes"
        only = [] if fixes.first else [f"{fixes.only[kind]:,}"]
        rows.append([names[kind], f"{fixes.count[kind]:,}", *only, change(fixes.gain[kind], *fixes.range(kind)),
                     tenths(fixes.share[kind], "+"), best])
    table(["Kind of failure", "Runs", *([] if fixes.first else ["Nothing else wrong"]), "Fixing it brings",
           "The count promises", "Best one?"], rows)
    if len(kinds) > SHOWN:
        most = max(fixes.gain[kind] for kind in kinds[SHOWN:])
        print(f"{count(len(kinds) - SHOWN, 'more kind')} would bring {points(most)} or less.\n")
    if fixes.first:
        far = " that got at least as far" if fixes.runs.placed else ""
        others = f"the other runs of its task{far}, and a little like all others" \
            if len(fixes.tasks) < len(fixes.runs.runs) else f"the other runs{far}"
        print("Gains are in points of the pass rate. **The count promises** what you'd expect from the number of runs. "
              "**Fixing it brings** less, because a run that gets past its failure can still fail later. The script "
              f"takes it that such a run goes on like {others}. The range allows for luck, and for these runs passing "
              f"up to {200 * UNSURE:.0f} points more or less often than that.\n")
        saved = part(fixes, first)
        print(f"To test a fix of {code(names[first])}, repeat the runs that failed on it. "
              f"{saved[0].upper()}{saved[1:]} should pass then.\n")
    else:
        print("Gains are in points of the pass rate. **Fixing it brings** counts the runs in which nothing else is "
              "wrong, since only those would pass. The range holds the real gain in about 95 of 100 cases, for runs "
              "like these. **The count promises** what you'd expect from the number of runs. A fix only brings that "
              "much if this failure also causes everything else that is wrong in them.\n")
        alone = [run.name for run in fixes.read if run.kinds == (first,)]
        if alone:
            print(f"To test a fix of {code(names[first])}, start with the runs in which nothing else is wrong, because "
                  f"they should pass then: {some(alone, LISTED)}.\n")
    if fixes.rivals and fixes.gain[first]:
        print_enough(fixes, first, fixes.rivals[0])


def print_enough(fixes, one, two):
    names, (gap, _, _), extra = fixes.names, fixes.ahead(one, two), fixes.enough(one, two)
    if fixes.first and not extra:
        print(f"More runs like these won't show whether {code(names[one])} or {code(names[two])} brings more, because "
              "nobody knows how the saved runs would go on. Read the runs that failed in these two ways again. If "
              "they went on after that, note everything else that goes wrong in them.\n")
    elif extra:
        print(f"To be sure that {code(names[one])} brings more than {code(names[two])}, it takes "
              + (f"about {extra:,}" if extra <= MOST else f"more than {MOST:,}")
              + f" more {'runs' if fixes.whole else 'failed runs'}, if the gap stays at {points(gap)}.\n")


def print_path(fixes):
    path, before, rows, names = fixes.path(), fixes.rate, [], fixes.names
    if len(path) < 2:
        return
    print("## One after the other\n")
    for number, (kind, rate) in enumerate(path):
        rows.append([("then " if number else "") + code(names[kind]), pct(rate), tenths(rate - before, "+")])
        before = rate
    table(["Fix", "Pass rate", "More"], rows)
    print("Later fixes can bring more than they would alone, because fewer other failures are left by then.\n")
    if fixes.first:
        return
    rate, one, two = fixes.best_pair()
    if float(tenths(rate - fixes.rate)) > float(tenths(path[1][1] - fixes.rate)):
        print(f"If you can only do two, take {code(names[one])} and {code(names[two])}. Together they bring "
              f"{points(rate - fixes.rate)}, and the first two of the table {points(path[1][1] - fixes.rate)}.\n")


def print_together(fixes):
    pairs, names = fixes.together(), fixes.names
    if not pairs:
        return
    print("## What comes together\n")
    for both, one, two, brings, back in pairs:
        print(f"- {len(both):,} runs have both {code(names[one])} and {code(names[two])}. If the first causes the "
              f"second, fixing {code(names[one])} brings {tenths(brings, '+')} and not "
              f"{tenths(fixes.gain[one], '+')}. If it is the other way round, fixing {code(names[two])} brings "
              f"{tenths(back, '+')} and not {tenths(fixes.gain[two], '+')}. Read some of them to see which it is: "
              f"{some([run.name for run in both], LISTED)}.")
    print()


def print_limits(fixes):
    print("## What this can't tell\n")
    if fixes.first:
        print("- How a run would really go on after its first failure. To find out, correct that step by hand in 10 of "
              "the failed runs and let them continue.")
    else:
        print("- Whether one failure causes another. Then a fix brings more than this says.")
        print("- Whether a run that crashed or gave up would have failed at something later. Then a fix brings less.")
    print("- How many of the cases a fix will really catch. If it catches half of them, it brings half of the gain.")
    print("- Whether a fix breaks something that works now. Run all tasks again after it, not only those that failed.")


def main():
    parser = argparse.ArgumentParser(description="Which kind of failure should be fixed first, and what does it bring?")
    parser.add_argument("file", help="the runs with what went wrong in each. CSV or JSON lines")
    parser.add_argument("--failure", help="the column with what went wrong, or one column for each kind of failure")
    parser.add_argument("--checks", help="one column for each check, where 1 says that it was fine")
    parser.add_argument("--noted", choices=["all", "first"], help="whether everything that went wrong in a run was "
                        "noted, or only the first thing")
    parser.add_argument("--step", help="the column with the step or stage of the failure")
    parser.add_argument("--order", help="the stages, or the kinds of failure, in the order in which they come")
    parser.add_argument("--pass-rate", type=float, help="the share of all runs that pass, if the file has only failed "
                        "ones")
    parser.add_argument("--pass-mark", type=float, help="the score from which a run passes")
    parser.add_argument("--same", help="kinds that have two names, such as \"wrong day=wrong date\"")
    parser.add_argument("--models", help="the model or version to look at, or all")
    parser.add_argument("--task", help="the column with the task")
    parser.add_argument("--run", help="the column that tells the runs apart")
    parser.add_argument("--model", help="the column with the model or version")
    parser.add_argument("--result", help="the column that says whether a run passed")
    args = parser.parse_args()
    if args.pass_rate is not None and not 0 <= args.pass_rate < 100:
        fail("--pass-rate has to be from 0 to less than 100.")
    report(Runs(args))


if __name__ == "__main__":
    main()
