---
name: number-gate
description: Checks every number in a written note, summary or report against the table it was written from, and lists the ones the table does not support, such as a figure from the wrong row, a rise reported as a fall, swapped digits or a change nobody computed. Use it whenever someone has a draft with figures and the CSV or spreadsheet behind it and wants the numbers verified or fact checked, and before sending out any report drafted from data, especially one an AI drafted.
---

# Number gate

A note written from a table can read well and still carry a number the table does not hold: a figure from the wrong row, "rose" where the table says fell, two digits swapped, a percent change nobody computed. Reading the note against the table by eye misses these, because a wrong number looks exactly like a right one.

This skill splits the work in two. A script does the lookup: it finds every number in the text and tries to produce it from the table. You do the part that needs judgment: working out what happened with each number the script could not place, and telling the person plainly.

## What you need

- **The text.** A markdown or plain text file. If it arrives as a Word file, a PDF, an email or a chat message, save its text to a file first, keeping the lines as written.
- **The table.** A CSV with one header row and one row per thing the text talks about (a region, a product, a week), with that name in one column. For an Excel file, export the sheet the note was written from to CSV.

If there is no table, stop and ask for it. Do not check numbers against memory, the web or another document. The question this skill answers is whether the note matches its source, and without the source there is nothing to check against.

If the table has one row per name and period (North in week 1, North in week 2), reshape it first so each name is one row and each period is a column, such as `Revenue_TW` and `Revenue_LW`. The script stops with a message when names repeat.

## Steps

1. Run the script from this skill's folder:

   ```bash
   python scripts/number_gate.py --table table.csv --text note.md
   ```

   - `--names Region` if the column of names is not the first column.
   - `--percent "Conversion,Bounce"` if some columns hold percentages and neither a % sign in the cells nor the header (pct, percent, rate, share, margin) says so.
   - `--json` prints the same result as JSON. `--strict` exits with status 1 when a number is unsupported or points the wrong way.

2. Read the report. Every number has one verdict:

   | Verdict | Meaning |
   | --- | --- |
   | Supported (cell) | It is a cell of a row the sentence names. |
   | Supported (derived) | It can be worked out from the table: a difference, a percent change, a share, a ratio, a sum, a mean. The evidence column shows how. |
   | Check the row | The number is in the table, but in a row the sentence does not name. |
   | Wrong direction | The size matches a change in the table and the sign does not. |
   | Unsupported | Nothing the script tries produces it. |
   | Skipped | Not a measurement: a date, a year, "top 3", "6 regions". |

3. Go through every number marked Check the row, Wrong direction or Unsupported. The report repeats each of those sentences under "Lines to look at", with the data of the rows it names. For each one, decide which of these it is:

   - **A real error.** A wrong row, a wrong direction, a typo (284 for 248), a change that was never in the data. Say what the text says and what the table says.
   - **Right, but worked out a way the script does not try.** For example a sum over a few rows the sentence does not name one by one, a change across three periods, a weighted average. Recompute it from the table yourself, show the working, and call it supported.
   - **Not from this table.** A target, a headcount, a number from another report. Say that it cannot be checked here.

   Unsupported means the script could not produce the number. It does not mean the number is wrong. That call is yours, and it has to rest on the table, not on what sounds plausible.

4. Skim the supported numbers too, reading the evidence column. A pass only says the table can produce the number. It does not say the sentence attaches it to the right thing. Look hardest at whole numbers and percentages with one decimal, which match more values by chance, at sentences that name two or more rows, and at matches the report marks as a bound or an approximation. Check the skipped numbers that are really claims, such as "2 of the 6 regions fell", by hand.

5. Tell the person, in this order:

   - One line with the counts: how many numbers, how many checked, how many need a change.
   - A table of only the numbers that need attention: the line, what the text says, what the table says, what to do.
   - One line on what was skipped and anything you could not check.

   Do not rewrite the note unless asked. If asked, change only the flagged numbers and the words tied to them ("rose" to "fell"), then run the script again on the new text and report the second result.

## What the script does not do

Say these when they matter for the note in front of you.

- It checks support, not meaning. "North has the lowest return rate at 3.1%" passes when North's rate is 3.1, even if another row is lower. Claims without a number are not checked at all.
- It reads one table per run. For a note written from two tables, run it once per table and combine the results yourself.
- It reads digits in English number formats (1,234.56). It does not read number words such as "three", "half" or "double", and it stops on a table that uses a decimal comma.
- A range ("between 5 and 6%") is checked as two separate numbers, so one end can come back unsupported while the value sits inside the range.
- It trusts the table. If the table is wrong, a matching note is wrong too.

## Example

`example/input-table.csv` is an invented weekly sales table and `example/input-note.md` is a note about it with four planted errors. `example/output-report.md` is what the script printed for them, and `example/output-reply.md` is the answer that came out of steps 3 to 5.
