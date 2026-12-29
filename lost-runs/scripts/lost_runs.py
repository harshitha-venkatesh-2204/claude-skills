"""Works out what runs that crashed, timed out or never came back do to an eval score.

Usage:
    python lost_runs.py runs.csv --base old --rerun rerun.csv > report.md

runs.csv holds one row per run, with the question's id, the model (or agent, prompt, skill version), the result, and
what the file says about runs that didn't end well. The script shows every score with the lost runs left out, with
them counted as wrong, and counted by reason: a run that hit its own limit counts as wrong, and a run that the setup
took gets the chance that the other runs give it. Then it says whether the same model still wins.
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

ID_NAMES = ["question_id", "qid", "task_id", "case_id", "item_id", "test_id", "example_id", "sample_id", "id",
            "question", "task", "case", "item", "test", "task_name", "case_name"]
MODEL_NAMES = ["model", "model_name", "agent", "system", "setup", "config", "setting", "variant", "arm", "version",
               "submission"]
RESULT_NAMES = ["result", "correct", "is_correct", "passed", "pass", "success", "resolved", "solved", "score",
                "reward", "grade", "mark", "verdict", "outcome", "status"]
REASON_NAMES = ["error_type", "exception_type", "exit_reason", "error", "exception", "failure_reason", "failure_type",
                "stop_reason", "finish_reason", "termination_reason", "end_reason", "ended", "exit_status", "limit",
                "timed_out", "timeout", "errored", "is_error", "crashed", "error_message", "status", "state",
                "outcome"]
YES = {"1", "1.0", "true", "yes", "y", "pass", "passed", "correct", "c", "right", "success", "succeeded", "resolved",
       "solved"}
NO = {"0", "0.0", "false", "no", "n", "fail", "failed", "incorrect", "i", "wrong", "failure", "unresolved",
      "unsolved"}
FINE = YES | NO | {"", "na", "n a", "n/a", "nan", "null", "none", "[]", "{}", "ok", "complete", "completed", "done",
                   "ended", "finished", "stop", "end turn", "stop sequence", "tool use", "tool calls", "scored",
                   "graded"}

# What the words about a run have to hold to say one of these. They are tried in this order.
WRONG = re.compile(r"assert|\bexpected\b.*\b(got|but|actual|received|found|equal)\b|mismatch|incorrect|wrong answer"
                   r"|not match|(tests?|checks?) fail|fail\w* (tests?|checks?)\b")
SETUP = re.compile(
    r"rate limit|too many requests|quota|(usage|plan|session) limit|overload|billing|credit"
    r"|\b(http|status|code|error)\W{0,3}[45]\d\d\b|^\W*(429|5\d\d)\b|bad gateway|service unavailable|server error"
    r"|(api|request|read|connect|connection|gateway) (error|time ?d? ?out|has timed out|status)|connection|\beconn"
    r"|\betimedout|\benotfound|socket|network|\bdns\b|\bssl\b|fetch failed|unauthori[sz]ed|authenticat|credential"
    r"|docker|container|sandbox|daytona|environment|set ?up|install|image pull|no space|disk full|verifier|grader"
    r"|\bjudge|scorer|grading|reward file|infra|not run|never ran|not started|skipped|cancel|pending|interrupt")
OWN = re.compile(
    r"time ?d? ?out|time limit|deadline|max\w*.{0,12}(turn|step|iteration|token|message|length|round)"
    r"|\b(turn|step|iteration|token|message|context|length|budget|cost|recursion)s?\b.{0,8}(limit|exceed|window|length)"
    r"|^length$|too long|budget|refus|content filter|(empty|no|missing) (final )?(answer|patch|output|response)"
    r"|pars(e|ing)|invalid (json|answer|output)|malformed|\bformat|gave up|infinite loop")
CRASH = re.compile(r"error|exception|crash|traceback|kill|abort|signal|exit code|memory|unknown|incomplete|fail")

MIN_QUESTIONS = 10
FEW = 20                  # with fewer questions the ranges are rough
MIN_GROUPS = 10
MAX_BLOCKS = 50           # parts of the questions that are left out in turn to see how much a score moves
MIN_NEAR = 5              # lost runs with a finished one next to them, to say how hard their questions are
MANY = 0.2                # with a larger share of lost runs the estimate rests on too little
SHOWN = 12


class Cell(NamedTuple):
    """The runs of one model on one question. A run that hit its own limit counts as finished."""
    right: float          # the sum of the results of the finished runs
    runs: int             # how many finished
    lost: int             # how many the setup took, without those that were run again
    clean_right: float    # the same as the first two, without the runs that hit a limit
    clean_runs: int
    given: float          # the results that the file has for the lost runs


def fail(message):
    print(f"lost_runs: {message}", file=sys.stderr)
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
        rows.append({str(name).strip(): flat(value) for name, value in record.items() if name is not None})
    if not rows:
        fail(f"{path} has no rows under its header.")
    return rows


def flat(value):
    """A field as text. Of an object such as {"type": "time", "limit": 300} only the words count."""
    if isinstance(value, dict):
        value = " ".join(part for part in value.values() if isinstance(part, str)) or value or None
    return "" if value is None else str(value).strip()


def find_columns(columns, names):
    """The columns that have one of the known names, the best known name first."""
    lower = {column.lower().replace(" ", "_"): column for column in columns}
    return [lower[name] for name in names if name in lower]


def split_names(text):
    return list(dict.fromkeys(name.strip() for name in (text or "").split(",") if name.strip()))


def plain(text):
    """AgentTimeoutError and agent_timeout_error both become "agent timeout error"."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    return " ".join(re.sub(r"[_\-/:]+", " ", text).split()).lower()


class Records:
    """Every run in the file, sorted into the cells of a table with a row per question and a column per model."""

    def __init__(self, args):
        self.args, self.notes, self.reasons = args, [], {}
        self.rows = read_rows(args.file)
        self.columns = list(dict.fromkeys(name for row in self.rows for name in row))
        self.choose_columns()
        self.sort_runs()
        self.make_cells()

    def column(self, wanted, names, what, option):
        if wanted and wanted not in self.columns:
            fail(f"No column named {wanted!r}. The columns are: {', '.join(self.columns)}.")
        found = [wanted] if wanted else find_columns(self.columns, names)
        if not found and what:
            fail(f"Could not find {what}. Name its column with {option}. The columns are: {', '.join(self.columns)}.")
        return found

    def choose_columns(self):
        args = self.args
        values = {name: len({row.get(name, "") for row in self.rows}) for name in self.columns}
        ids = self.column(args.id, ID_NAMES, "the question's id", "--id")
        self.id_col = next((name for name in ids if values[name] < len(self.rows)), ids[0])     # not the run's own id
        named = [self.column(name, [], "", "")[0] for name in split_names(args.model)]
        known = [name for name in self.column(None, MODEL_NAMES, "", "") if name != self.id_col]
        self.model_cols = named or [name for name in known if values[name] > 1][:1] or known[:1]
        self.result_col = self.column(args.result, RESULT_NAMES, "the result of each run", "--result")[0]
        self.group_col = self.column(args.group, [], "", "")[0] if args.group else None
        named = [self.column(name, [], "", "")[0] for name in split_names(args.reason)]
        self.reason_cols = [name for name in named or find_columns(self.columns, REASON_NAMES)
                            if name != self.result_col]
        for name in [] if self.reason_cols else self.columns:
            telling = [row.get(name, "") for row in self.rows if re.search(f"{SETUP.pattern}|{OWN.pattern}",
                                                                           plain(row.get(name, "")))]
            if telling and name not in [self.id_col, self.result_col, *self.model_cols]:
                self.notes.append(f"No column was used that says how runs ended, but {name} has words such as "
                                  f"\"{short(telling[0])}\". If those are about the run, use --reason {name}.")

    def sort_runs(self):
        """Says for every run whether it finished, hit its own limit, or was lost to the setup."""
        rows, asked = [], {}
        for row in self.rows:
            question = row.get(self.id_col, "")
            model = ", ".join(row.get(name, "") for name in self.model_cols) if self.model_cols else "the model"
            if question and model.strip(", "):
                rows.append((question, model, row))
                asked.setdefault(model, set()).add(question)
        self.models = self.choose_models(asked)
        self.runs, self.groups, self.talk = {model: {} for model in self.models}, {}, Counter()
        for question, model, row in rows:
            if model not in self.runs:
                continue
            value, text = self.value(row.get(self.result_col, ""))
            words = [self.words(name, row.get(name, "")) for name in self.reason_cols] + [text]
            text = next((text for text in words if plain(text) not in FINE), "")
            kind = self.kind(plain(text), value)
            if kind != "finished":
                label = re.sub(r"\d+", "#", plain(text))[:60]
                entry = self.reasons.setdefault((kind, label),
                                                {"text": text, "runs": Counter(), "right": 0, "graded": 0})
                entry["runs"][model] += 1
                entry["right"] += value or 0
                entry["graded"] += value is not None
            elif text:
                self.talk[text] += 1
            self.runs[model].setdefault(question, []).append((kind, value or 0))
            self.groups.setdefault(question, row.get(self.group_col, "") if self.group_col else question)
        common = [question for question in self.groups
                  if sum(question in runs for runs in self.runs.values()) >= len(self.models) / 2]
        if len(common) < len(self.groups):
            self.notes.append(f"{count(len(self.groups) - len(common), 'question')} that most models didn't run "
                              f"{'was' if len(self.groups) - len(common) == 1 else 'were'} left out.")
        self.questions = common

    def choose_models(self, asked):
        """The models that ran most of the questions. One that was asked for by name has to be among them."""
        named = split_names(self.args.models)
        total = len(set().union(*(asked.get(name, ()) for name in named or asked)))
        chosen = []
        for name in named or asked:
            found = len(asked.get(name, ()))
            if not found:
                fail(f"No runs of {name!r}. The models are: {', '.join(asked)}.")
            if found >= total / 2:
                chosen.append(name)
            elif named or name == self.args.base:
                fail(f"{name} has runs for only {found:,} of the {total:,} questions, and all models need the same "
                     "ones.")
            else:
                self.notes.append(f"{code(name)} was left out, because it has runs for only {found:,} of the {total:,} "
                                  "questions.")
        if not chosen:
            fail(f"No model has runs for half of the questions in {self.args.file}. Does each question have the same "
                 "id for all models?")
        return chosen

    @staticmethod
    def words(column, text):
        """What a column says about a run. A yes under timed_out means that name, token under limit a token limit."""
        name = plain(column)
        if re.search(r"error|exception|crash|time ?d? ?out", name) and text.lower() in ("1", "1.0", "true", "yes", "y"):
            return column
        return f"{text} limit" if name.endswith("limit") and plain(text) not in FINE else text

    def value(self, text):
        """The result as a number from 0 to 1, or the text when it says something else."""
        word = text.lower()
        if word in YES or word in NO:
            return float(word in YES), ""
        try:
            number = float(text.rstrip("%")) / (100 if text.endswith("%") else 1)
        except ValueError:
            return None, text
        if math.isnan(number):
            return None, ""
        if not 0 <= number <= 1:
            fail(f"{text!r} isn't a result from 0 to 1. Divide the scores by the highest possible one first.")
        return number, ""

    def kind(self, text, value):
        """Whether a run finished, hit its own limit, got lost to the setup, or got lost and nobody knows why."""
        graded = value is not None
        for option, kind in ((self.args.setup, "setup"), (self.args.own, "own")):
            if text not in FINE and any(plain(part) in text for part in split_names(option)):
                return kind
        if text not in FINE and not (graded and WRONG.search(text)):
            for words, kind in ((SETUP, "setup"), (OWN, "own"), (CRASH, "unclear")):
                if words.search(text):
                    return kind
        return "finished" if graded else "unclear"

    def make_cells(self):
        """Counts the runs of every model on every question, with the ones that should be there and aren't."""
        self.cells, self.planned, self.missing, self.again = {}, {}, Counter(), 0
        total = len(self.questions)
        for model in self.models:
            runs = self.runs[model]
            sizes = Counter(len(found) for found in runs.values())
            plan = self.planned[model] = self.args.planned or max(sizes, key=lambda size: (sizes[size], size))
            self.cells[model] = []
            for question in self.questions:
                found = runs.get(question, [])
                done = [(kind, value) for kind, value in found if kind in ("finished", "own")]
                clean = [value for kind, value in done if kind == "finished"]
                gone = [value for kind, value in found if kind in ("setup", "unclear")]
                absent = max(0, plan - len(found))
                lost = min(len(gone) + absent, max(0, plan - len(done)))     # the others were run again
                self.missing[model] += min(absent, lost)
                self.again += len(gone) + absent - lost
                self.cells[model].append(Cell(sum(value for _, value in done), len(done), lost, sum(clean), len(clean),
                                              sum(gone) * min(1, lost / len(gone)) if gone else 0))
        if total < MIN_QUESTIONS:
            fail(f"{count(total, 'question')} {'is' if total == 1 else 'are'} too few. Use at least {MIN_QUESTIONS}.")
        groups = len({self.groups[question] for question in self.questions})
        if groups < MIN_GROUPS:
            fail(f"The questions come in only {count(groups, 'group')}, and that is too few to say how sure a "
                 f"difference is. Use at least {MIN_GROUPS}.")


# The estimate

def logit(share):
    return math.log(share / (1 - share))


def expit(number):
    return 1 / (1 + math.exp(-number))


class Sums(NamedTuple):
    """What the estimate needs to know about some of the questions, for one model."""
    questions: float = 0
    right: float = 0          # results of the finished runs
    runs: float = 0           # how many there are
    shares: float = 0         # the average result on each question with a finished run
    gone: float = 0           # questions without a finished run
    near_right: float = 0     # the average result on questions with both, once for each lost run
    near: float = 0           # how many lost runs that is
    others: float = 0         # how the other models do on the questions that this one finished, once for each run
    usual: float = 0          # how those models do in general
    met: float = 0
    others_gone: float = 0    # the same for the questions without a finished run
    usual_gone: float = 0
    met_gone: float = 0

    def __add__(self, other):
        return Sums(*(a + b for a, b in zip(self, other)))

    def __sub__(self, other):
        return Sums(*(a - b for a, b in zip(self, other)))

    def guess(self):
        """The chance of being right on a question where every run got lost."""
        def level(right, runs):
            return logit((right + 0.5) / (runs + 1))
        if self.met_gone:       # move the model's own rate by as much as the other models do worse there, or better
            harder = level(self.others_gone, self.met_gone) - level(self.usual_gone, self.met_gone)
            before = level(self.others, self.met) - level(self.usual, self.met)
            return expit(level(self.right, self.runs) + harder - before)
        if self.near >= MIN_NEAR:       # or it is like the questions where only some runs got lost
            return self.near_right / self.near
        return self.right / max(1, self.runs)

    def score(self):
        return (self.shares + self.gone * self.guess() if self.gone > 0.5 else self.shares) / self.questions


class Estimate:
    """The score of one model with every lost run counted at its chance of being right."""

    def __init__(self, cells, others, blocks):
        rows = [self.row(cell, others, number) for number, cell in enumerate(cells)]
        total = sum(rows, Sums())
        self.score, self.guess = total.score(), total.guess()
        self.without = [(total - sum((rows[number] for number in block), Sums())).score() for block in blocks]
        self.chances = [cell.right / cell.runs if cell.runs else self.guess for cell in cells]

    @staticmethod
    def row(cell, others, number):
        """`others` has the cells of every other model with its rate on all questions."""
        there = [(cells[number], rate) for cells, rate in others if cells[number].runs]
        runs = sum(other.runs for other, _ in there)
        right = sum(other.right for other, _ in there) / runs if runs else 0
        usual = sum(other.runs * rate for other, rate in there) / runs if runs else 0
        if not cell.runs:
            return Sums(questions=1, gone=1, others_gone=right, usual_gone=usual, met_gone=runs > 0)
        share, met = cell.right / cell.runs, cell.runs * (runs > 0)
        return Sums(1, cell.right, cell.runs, share, 0, cell.lost * share, cell.lost, met * right, met * usual, met)


class Check:
    """The scores of all models, counted in three ways."""

    def __init__(self, records):
        self.records, self.models, self.cells = records, records.models, records.cells
        self.blocks = self.cut(records)
        self.left, self.wrong, self.low, self.high, self.by, self.lost, rates = {}, {}, {}, {}, {}, {}, {}
        for model, cells in self.cells.items():
            right, runs, lost, clean, clean_runs, given = (sum(part) for part in zip(*cells))
            if not clean_runs or runs < 0.2 * (runs + lost):
                fail(f"Nearly all runs of {model} are lost, so there is nothing to work from. To leave it out, name "
                     "the others with --models.")
            rates[model], self.lost[model] = right / runs, lost
            self.left[model], self.wrong[model] = clean / clean_runs, (right + given) / (runs + lost)
        for model, cells in self.cells.items():
            others = [(self.cells[other], rates[other]) for other in self.models if other != model]
            found = self.by[model] = Estimate(cells, others, self.blocks)
            weights = [cell.lost / (cell.runs + cell.lost) for cell in cells]
            sure = found.score - average([weight * chance for weight, chance in zip(weights, found.chances)])
            self.low[model], self.high[model] = sure, sure + average(weights)
        self.order = sorted(self.models, key=lambda model: -self.by[model].score)

    @staticmethod
    def cut(records):
        """Splits the questions into parts of the same size. Questions of one group stay together."""
        groups = {}
        for number, question in enumerate(records.questions):
            groups.setdefault(records.groups[question], []).append(number)
        groups = list(groups.values())
        random.Random(1).shuffle(groups)
        blocks = [[] for _ in range(min(MAX_BLOCKS, len(groups)))]
        for number, group in enumerate(groups):
            blocks[number % len(blocks)] += group
        return blocks

    def spread(self, without):
        """How far a number is likely to be off, 95 times in 100, from its values without each part of the questions."""
        size, middle = len(self.blocks), average(without)
        error = math.sqrt((size - 1) / size * sum((part - middle) ** 2 for part in without))
        z, free = 1.959964, size - 1
        t = z + (z ** 3 + z) / (4 * free) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * free ** 2)       # Student's t
        return error, t

    def alone(self, model):
        """A score with its range. It is Wilson's, which also works close to 0% and 100%."""
        score, runs = self.by[model].score, sum(cell.runs for cell in self.cells[model])
        error, t = self.spread(self.by[model].without)
        size = min(runs, score * (1 - score) / error ** 2) if error > 1e-9 else len(self.records.questions)
        middle = (score + t * t / size / 2) / (1 + t * t / size)
        reach = t * math.sqrt(score * (1 - score) / size + t * t / size ** 2 / 4) / (1 + t * t / size)
        return score, middle - reach, middle + reach

    def against(self, model, other):
        """A difference with its range."""
        one, two = self.by[model], self.by[other]
        error, t = self.spread([a - b for a, b in zip(one.without, two.without)])
        gap = one.score - two.score
        return gap, gap - t * error, gap + t * error


def average(numbers):
    return sum(numbers) / len(numbers)


# The report

def count(number, noun):
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def pct(share, digits=1):
    return f"{100 * share:.{digits}f}%"


def listing(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def tenths(gap, sign=""):
    """A difference in points with one decimal."""
    text = f"{100 * gap:{sign}.1f}"
    return "0.0" if float(text) == 0 else text


def points(gap):
    return f"{tenths(gap)} point{'' if tenths(gap) == '1.0' else 's'}"


def change(gap, low, high):
    """A difference with its range, as in +2.1 (0.9 to 3.3)."""
    return f"{tenths(gap, '+')} ({tenths(low)} to {tenths(high)})"


def lead(gap, one, two):
    """Who is ahead, in words."""
    if tenths(gap) == "0.0":
        return "they are level"
    return f"{code(one if gap > 0 else two)} leads by {points(abs(gap))}"


def code(name):
    """A model's name inside a sentence."""
    return "`" + name.replace("`", "'") + "`"


def table(heads, rows):
    for cells in [heads, ["---"] * len(heads)] + rows:
        print("| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |")
    print()


def report(records, args):
    check = Check(records)
    if args.base and args.base not in check.models:
        fail(f"No runs of {args.base!r}. The models are: {', '.join(check.models)}.")
    own = sum(sum(entry["runs"].values()) for (kind, _), entry in records.reasons.items() if kind == "own")
    lost = sum(check.lost.values())
    print("# Lost runs\n")
    if not own and not lost:
        print("**No run was lost.** Every run has a result, so there is only one way to count them.\n")
    elif len(check.models) == 1:
        print(one_verdict(check) + "\n")
    else:
        print(pair_verdict(check, *chosen_pair(check, args.base)) + "\n")
    notes = find_notes(check, own)
    if notes:
        print("".join(f"- {note}\n" for note in notes))
    print_scores(check)
    if len(check.models) > 1:
        print_pairs(check, args.base or check.order[0])
    if own or lost:
        print_reasons(check)
        if lost:
            print_chances(check)
        print_limits(check, own, lost)
        print_next(check, args, lost)
    if args.rerun:
        write_reruns(check, args.rerun)


def chosen_pair(check, base):
    """The comparison to talk about first: the best one against the base, or against the next best."""
    others = [model for model in check.order if model != base]
    return (others[0], base) if base else (others[0], others[1])


def pair_verdict(check, one, two):
    gap, low, high = check.against(one, two)
    if gap < 0:
        one, two, gap, low, high = two, one, -gap, -high, -low
    left, wrong = check.left[one] - check.left[two], check.wrong[one] - check.wrong[two]
    text = (f"Leave them out and {lead(left, one, two)}. Count them as wrong and {lead(wrong, one, two)}. Counted by "
            f"reason, {lead(gap, one, two)}, and the real difference is very likely between {tenths(low)} and "
            f"{points(high)}.")
    signs = {float(tenths(number)) > 0 for number in (left, wrong, gap)}
    if signs == {True}:
        start = f"{code(one)} comes out ahead of {code(two)} however the lost runs are counted"
        start += "." if low > 0 else ", but not by a clear margin."
        if low > 0 and check.low[one] > check.high[two] and check.lost[one] + check.lost[two]:
            text += f" It would stay ahead even if all its lost runs had been wrong and all those of {code(two)} right."
    elif signs == {False}:
        start = f"{code(one)} and {code(two)} are level however the lost runs are counted."
    else:
        start = f"Who wins between {code(one)} and {code(two)} depends on how the lost runs are counted."
        text += f" That is a clear lead for {code(one)}." if low > 0 else " So these runs don't show a winner."
    return f"**{start}** {text}"


def one_verdict(check):
    model = check.models[0]
    score, low, high = check.alone(model)
    return (f"**The score is {pct(score)} when the lost runs are counted by reason.** Leave them out and it is "
            f"{pct(check.left[model])}. Count them as wrong and it is {pct(check.wrong[model])}. On more questions of "
            f"the same kind it would very likely be between {pct(low)} and {pct(high)}.")


def find_notes(check, own):
    """What the person should check before using the numbers."""
    records, notes = check.records, list(check.records.notes)
    if not records.model_cols:
        notes.append("No column says which model a run belongs to, so all runs count as the same model's. If there is "
                     "such a column, name it with --model.")
    if len(records.questions) < FEW:
        notes.append(f"{len(records.questions)} questions are few, so take the ranges as rough ones.")
    absent = [f"{code(model)} ({records.missing[model]:,})" for model in check.models if records.missing[model]]
    if absent:
        notes.append(f"Some runs that should be there have no row in the file: {some(absent)}. They count as lost. The "
                     "script expects as many runs for each question as most questions have. If another number was "
                     "planned, give it with --planned.")
    if records.again:
        notes.append(f"{count(records.again, 'lost run')} {'was' if records.again == 1 else 'were'} run again, and "
                     "only the later run counts.")
    if own:
        notes.append("Runs that hit their own limit count as wrong, or as graded if they have a result. If a limit "
                     "isn't part of the test, or a slow service caused it, run this again with that word after "
                     "--setup.")
    graded = [entry for (kind, _), entry in records.reasons.items() if kind != "own" and entry["graded"]]
    if graded:
        number, right = sum(entry["graded"] for entry in graded), sum(entry["right"] for entry in graded)
        notes.append(f"{count(number, 'lost run')} {'has' if number == 1 else 'have'} a result in the file all the "
                     f"same, {pct(right / number, 0)} right. It isn't used, because it says more about the setup than "
                     "about the model.")
    unclear = [short(entry["text"]) or "no reason given" for (kind, _), entry in records.reasons.items()
               if kind == "unclear"]
    if unclear:
        notes.append(f"These words don't say who is to blame: {some(unclear)}. Such runs count as lost to the setup. "
                     "If the model caused them, run this again with that word after --own.")
    if records.talk:
        number = sum(records.talk.values())
        notes.append(f"{count(number, 'run')} with a result also {'has' if number == 1 else 'have'} words that don't "
                     f"say that the run broke off, such as \"{short(records.talk.most_common(1)[0][0])}\". The result "
                     "counts.")
    shares = {model: check.lost[model] / sum(cell.runs + cell.lost for cell in check.cells[model])
              for model in check.models}
    heavy = [f"{code(model)} ({pct(share, 0)})" for model, share in shares.items() if share > MANY]
    if heavy:
        notes.append(f"More than {pct(MANY, 0)} of the runs are lost for {some(heavy)}. That is too much for a good "
                     "estimate, so repeat those runs before you use the score.")
    cells = check.cells[check.models[0]]
    gone = sum(not cell.runs for cell in cells)
    if gone and len(check.models) == 1 and sum(cell.lost for cell in cells if cell.runs) < MIN_NEAR:
        notes.append(f"Nothing in the file says how hard the {count(gone, 'question')} without a finished run "
                     f"{'is' if gone == 1 else 'are'}. They count like the others here, and that is too kind if long "
                     "and hard runs get lost more often.")
    return notes


def some(names, most=4):
    """The first few names of a long list."""
    return listing(names if len(names) <= most + 1 else names[:most] + [f"{len(names) - most:,} more"])


def short(text, size=60):
    text = " ".join(text.split())
    return text if len(text) <= size else text[:size - 3].rstrip() + "..."


def print_scores(check):
    print("## Scores\n")
    own, rows = Counter(), []
    for (kind, _), entry in check.records.reasons.items():
        if kind == "own":
            own.update(entry["runs"])
    for model in check.order:
        runs = sum(cell.runs + cell.lost for cell in check.cells[model])
        rows.append([model, f"{runs:,}", f"{own[model]:,}", f"{check.lost[model]:,}", pct(check.left[model]),
                     pct(check.wrong[model]), f"**{pct(check.by[model].score)}**",
                     f"{pct(check.low[model])} to {pct(check.high[model])}" if check.lost[model] else "-"])
    table(["Model", "Runs", "Hit its own limit", "Lost to the setup", "Left out", "As wrong", "By reason",
           "By reason, at worst and at best"], rows)
    print("**Left out** is the score of the runs that ended well. **As wrong** counts every other run as wrong, "
          "unless the file says it was right. **By reason** does the same with a run that hit its own limit, but gives "
          "a run that the setup took the chance of being right that the other runs point to. The last column says "
          "what that would come to if all of those had been wrong, or all right.\n")
    if len(check.models) > 2:
        firsts = [max(check.models, key=scores.get) for scores in (check.left, check.wrong)] + check.order[:1]
        left, wrong, by = map(code, firsts)
        print(f"{by} comes first in all three.\n" if len(set(firsts)) == 1 else
              f"First place goes to {left} when the lost runs are left out, to {wrong} when they count as wrong, and "
              f"to {by} when they are counted by reason.\n")


def print_pairs(check, base):
    print(f"## Against {code(base)}\n")
    rows = []
    for model in check.order:
        if model != base:
            low, high = check.low[model] - check.high[base], check.high[model] - check.low[base]
            rows.append([model, tenths(check.left[model] - check.left[base], "+"),
                         tenths(check.wrong[model] - check.wrong[base], "+"), change(*check.against(model, base)),
                         f"{tenths(low, '+')} to {tenths(high, '+')}" if check.lost[model] + check.lost[base] else "-"])
    table(["Model", "Left out", "As wrong", "By reason", "At worst and at best"], rows)
    print("Differences are in points. The range after the one by reason holds the real difference in about 95 of 100 "
          "cases, for more questions of the same kind.\n")


def print_reasons(check):
    """What the file says about the runs that didn't end well, and how each reason was counted."""
    records, names = check.records, check.models if len(check.models) <= 4 else []
    rows = [("no row in the file", records.missing, "never ran, estimated")] if sum(records.missing.values()) else []
    for (kind, _), entry in records.reasons.items():
        how = {"own": "its own limit, wrong", "setup": "the setup, estimated", "unclear": "unclear, estimated"}[kind]
        if kind == "own" and entry["right"]:
            how = f"its own limit, as graded ({pct(entry['right'] / entry['graded'], 0)} right)"
        rows.append((entry["text"] or "no result and no reason", entry["runs"], how))
    rows.sort(key=lambda row: -sum(row[1].values()))
    print("## Why runs have no proper result\n")
    table(["What the file says", *(names or ["Runs"]), "Counted as"],
          [[short(text), *([f"{runs[model]:,}" for model in names] or [f"{sum(runs.values()):,}"]), how]
           for text, runs, how in rows[:SHOWN]])
    if len(rows) > SHOWN:
        print(f"And {len(rows) - SHOWN} more reasons for {sum(sum(row[1].values()) for row in rows[SHOWN:]):,} runs.\n")


def print_chances(check):
    print("## What the lost runs would have done\n")
    found, rows = [model for model in check.order if check.lost[model]], []
    for model in found:
        cells, chances = check.cells[model], check.by[model].chances
        right = sum(cell.lost * chance for cell, chance in zip(cells, chances)) / check.lost[model]
        rest = sum(cell.right for cell in cells) / sum(cell.runs for cell in cells)
        rows.append([model, f"{check.lost[model]:,}", pct(right, 0), pct(rest, 0)])
    table(["Model", "Lost runs", "Would have been right", "The runs that finished"], rows[:SHOWN])
    if len(rows) > SHOWN:
        print(f"And {len(rows) - SHOWN} more models.\n")
    print("A lost run counts as the average of the model's other runs on the same question. Where there is none, the "
          + ("script looks at how the other models do on those questions and on the rest, and moves this model's rate "
             "by as much. " if len(check.models) > 1 else "model's rate on questions that lost only some of their runs "
             "is used, or its rate on all of them. ")
          + "If the lost runs would have been right less often than the others, they fell on harder questions, and "
          "leaving them out makes the score too high.\n")


def print_limits(check, own, lost):
    print("## What this can't tell\n")
    if lost:
        print("- Whether a lost run was on its way to a wrong answer. If wrong runs take longer and get hit more often "
              "for that, the scores by reason are a little too high.")
    print("- Whether a run that did finish suffered from the setup too, for example because a tool was down. It counts "
          "as it was graded.")
    if own:
        print("- Whether a limit is a fair part of the test.")
    print()


def print_next(check, args, lost):
    print("## Next\n")
    if lost:
        print(f"- Run the {count(lost, 'lost run')} again{f' (the list is in {args.rerun})' if args.rerun else ''}, "
              "each one once, and keep what comes out, also when it is wrong. Add the new rows to the file and check "
              "again. Don't repeat runs that hit their own limit, because that gives a model a second chance.")
    best = check.order[0]
    limits = [entry for (kind, _), entry in check.records.reasons.items() if kind == "own" and entry["runs"][best]]
    own, graded = sum(entry["runs"][best] for entry in limits), any(entry["graded"] for entry in limits)
    parts = [f"{own:,} hit the model's own limit and count as {'graded' if graded else 'wrong'}"] * bool(own) + \
        [f"{check.lost[best]:,} were lost to the setup and are estimated from similar runs"] * bool(check.lost[best])
    line = f"{pct(check.by[best].score)} of {sum(cell.runs + cell.lost for cell in check.cells[best]):,} runs"
    if parts:
        line += f". Of these, {listing(parts)}. Counting them as wrong gives {pct(check.wrong[best])}, and leaving " \
                f"them out {pct(check.left[best])}"
    print(f"- Say under each score how the lost runs were counted. For {code(best)}: \"{line}.\"")


def write_reruns(check, path):
    """One row for every question that lost runs of a model."""
    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["model", "question", "runs"])
            for model in check.models:
                writer.writerows([model, question, cell.lost]
                                 for question, cell in zip(check.records.questions, check.cells[model]) if cell.lost)
    except OSError as error:
        fail(f"Could not write {path}: {error.strerror}.")


def main():
    parser = argparse.ArgumentParser(description="What do runs that crashed or timed out do to an eval score?")
    parser.add_argument("file", help="the results, one row per run. CSV or JSON lines")
    parser.add_argument("--base", help="the model to compare the others with, such as the one in use now")
    parser.add_argument("--models", help="only look at these models, separated by commas")
    parser.add_argument("--own", help="words, separated by commas, that mark runs as ended by the model itself")
    parser.add_argument("--setup", help="words, separated by commas, that mark runs as lost to the setup")
    parser.add_argument("--planned", type=int, help="how many runs each question should have")
    parser.add_argument("--rerun", help="write the list of runs to repeat to this CSV file")
    parser.add_argument("--group", help="a column that says which questions belong together, such as a repository")
    parser.add_argument("--id", help="the column with the question's id")
    parser.add_argument("--model", help="the column with the model's name, or two columns to join")
    parser.add_argument("--result", help="the column with the result: right or wrong, or a score from 0 to 1")
    parser.add_argument("--reason", help="the columns that say how a run ended, separated by commas")
    args = parser.parse_args()
    if args.planned is not None and args.planned < 1:
        fail("--planned has to be 1 or more.")
    report(Records(args), args)


if __name__ == "__main__":
    main()
