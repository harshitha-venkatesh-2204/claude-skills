<p><a href="https://github.com/harshitha-venkatesh-2204"><img src="https://raw.githubusercontent.com/harshitha-venkatesh-2204/harshitha-venkatesh-2204/main/assets/strip.svg" width="100%" alt="Harshitha Venkatesh"></a></p>

# Number gate

<p><img src="https://img.shields.io/badge/Claude_skill-cfc8e3?style=flat-square" alt="Claude skill"> <img src="https://img.shields.io/badge/Python-f4e4a6?style=flat-square" alt="Python"></p>

A Claude skill that checks every number in a written note against the table it was written from and lists the ones the table does not support.

## Overview

A note written from data can carry numbers the data does not hold: a figure from the wrong row, a rise reported as a fall, two digits swapped. This skill gives Claude a script that looks up every number in the text, and a short procedure for the numbers the script cannot place.

The script gives each number one verdict:

| Verdict | Meaning |
| --- | --- |
| Supported (cell) | It is a cell of a row the sentence names |
| Supported (derived) | It can be worked out from the table: a difference, a percent change, a share, a ratio, a sum, a mean |
| Check the row | It is in the table, but in a row the sentence does not name |
| Wrong direction | The size matches a change in the table and the sign does not |
| Unsupported | Nothing the script tries produces it |
| Skipped | It is not a measurement: a date, a year, "top 3", "6 regions" |

The matching rules are a small, general version of the Level 1 number support check in [NumGate](https://github.com/harshitha-venkatesh-2204/NumGate), described in its [method notes](https://github.com/harshitha-venkatesh-2204/NumGate/blob/main/docs/method.md). NumGate has a second level that checks which row, metric and period each claim is attached to. This skill leaves that part to the reader.

## Contents

| File | Description |
| --- | --- |
| `SKILL.md` | The instructions Claude follows |
| `scripts/number_gate.py` | The checker. Python standard library only |
| `example/input-table.csv` | An invented weekly sales table with six regions |
| `example/input-note.md` | A note about that table with four planted errors |
| `example/output-report.md` | What the script printed for those two files |
| `example/output-reply.md` | The answer Claude wrote after following the skill on them |

## How to install

- Claude Code: copy this folder to `~/.claude/skills/number-gate` for all projects, or to `.claude/skills/number-gate` inside one project.
- Claude apps: zip the folder so that `number-gate/` is the top level of the archive, then upload it as a skill. [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude) has the current steps.

Then ask in plain words, for example: "Check the numbers in this note against the attached CSV."

## How to run

The script also runs on its own. It needs Python 3 and no extra packages, and was tested with Python 3.11, 3.12 and 3.13.

```bash
python scripts/number_gate.py --table example/input-table.csv --text example/input-note.md
```

| Option | Use |
| --- | --- |
| `--names Region` | The column that names each row, when it is not the first column |
| `--percent "Conversion,Bounce"` | Columns that hold percentages, when neither the header nor a % sign in the cells says so |
| `--json` | Print the result as JSON |
| `--strict` | Exit with status 1 if any number is unsupported or has the wrong direction |

The table needs one header row and one row per name. The script stops with a message if names repeat or if the file uses a decimal comma.

## Results

On the example files the script finds 24 numbers, checks 19 and flags 4. Those 4 are the planted errors.

| Line | Number | Verdict | Evidence |
| --- | --- | --- | --- |
| 6 | 8.7% | Wrong direction | the text says up; the table says West: Revenue_TW against Revenue_LW = -8.6608% |
| 7 | 12.1% | Unsupported | nothing the gate tries gives this number |
| 8 | 284 | Unsupported | nothing the gate tries gives this number |
| 9 | 4.6% | Check the row | South / Return_Rate_Pct = 4.6 |

The full report is in [example/output-report.md](example/output-report.md). What each flag turned out to be is in [example/output-reply.md](example/output-reply.md): the East figure should be 11.1%, and 284 is 248 with two digits swapped.

## Notes

- A pass means the table can produce the number. It does not mean the sentence attaches the number to the right thing, and claims without a number are not checked.
- Unsupported means the script could not produce the number, not that the number is wrong. A sum over rows the sentence does not name, for example, has to be checked by hand.
- Whole numbers and percentages with one decimal match more table values by chance than precise figures do.
- The script reads one table per run and digits in English number formats (1,234.56). It does not read number words such as "three" or "half".
- The example data is invented.

---

<sub>Part of <a href="https://github.com/harshitha-venkatesh-2204">Harshitha Venkatesh's work on GitHub</a>.</sub>
