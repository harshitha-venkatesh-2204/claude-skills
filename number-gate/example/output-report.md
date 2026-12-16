# Number gate report

Table: `example/input-table.csv` (6 rows, 5 numeric columns). Text: `example/input-note.md`.

24 numbers found, 19 checked, 4 to look at.

| Verdict | Count |
| --- | --- |
| Supported (cell) | 7 |
| Supported (derived) | 8 |
| Check the row | 1 |
| Wrong direction | 1 |
| Unsupported | 2 |
| Skipped | 5 |

## Every number

| Line | Number | Verdict | Evidence |
| --- | --- | --- | --- |
| 1 | 24 | Skipped | label |
| 1 | 2026 | Skipped | year |
| 3 | $208.8k | Supported (derived) | sum of Revenue_TW = 208,822.9 |
| 3 | 5.2% | Supported (derived) | sum of Revenue_TW against sum of Revenue_LW = +5.2445% |
| 3 | 2,779 | Supported (derived) | sum of Orders_TW = 2,779 |
| 4 | $61,875.90 | Supported (cell) | Online / Revenue_TW = 61,875.9 |
| 4 | 29.6% | Supported (derived) | Online: share of total Revenue_TW = 29.6308% |
| 4 | 18.2% | Supported (derived) | Online: Revenue_TW against Revenue_LW = +18.2173% |
| 5 | $48.3k | Supported (cell) | North / Revenue_TW = 48,250.75 |
| 5 | 612 | Supported (cell) | North / Orders_TW = 612 |
| 5 | $78.84 | Supported (derived) | North: Revenue_TW / Orders_TW = 78.8411 |
| 6 | 9.4% | Supported (derived) | South: Revenue_TW against Revenue_LW = -9.4162% |
| 6 | $36,120.40 | Supported (cell) | South / Revenue_TW = 36,120.4 |
| 6 | 8.7% | Wrong direction | the text says up; the table says West: Revenue_TW against Revenue_LW = -8.6608% |
| 7 | 12.1% | Unsupported | nothing the gate tries gives this number |
| 7 | $27,890 | Supported (cell) | East / Revenue_TW = 27,890 |
| 8 | 284 | Unsupported | nothing the gate tries gives this number |
| 8 | 275 | Supported (cell) | West / Orders_LW = 275 |
| 9 | 4.6% | Check the row | South / Return_Rate_Pct = 4.6 |
| 9 | 6.4% | Supported (cell) | Online / Return_Rate_Pct = 6.4 |
| 10 | 3 | Skipped | counting word |
| 10 | $146.2k | Supported (derived) | sum of the top 3 by Revenue_TW = 146,247.05 |
| 10 | 2 | Skipped | counting word |
| 10 | 6 | Skipped | counting word |

## Lines to look at

Line 6: South fell 9.4% to $36,120.40 and West rose 8.7%.

- 8.7%: Wrong direction. the text says up; the table says West: Revenue_TW against Revenue_LW = -8.6608%
- Table row South: Revenue_TW 36,120.4, Revenue_LW 39,875.1, Orders_TW 455, Orders_LW 498, Return_Rate_Pct 4.6
- Table row West: Revenue_TW 19,455.25, Revenue_LW 21,300, Orders_TW 248, Orders_LW 275, Return_Rate_Pct 5.2

Line 7: East grew 12.1% to $27,890.

- 12.1%: Unsupported. nothing the gate tries gives this number
- Table row East: Revenue_TW 27,890, Revenue_LW 25,110.5, Orders_TW 371, Orders_LW 340, Return_Rate_Pct 2.8

Line 8: West took 284 orders, down from 275.

- 284: Unsupported. nothing the gate tries gives this number
- Table row West: Revenue_TW 19,455.25, Revenue_LW 21,300, Orders_TW 248, Orders_LW 275, Return_Rate_Pct 5.2

Line 9: North has the lowest return rate at 4.6%, and Online the highest at 6.4%.

- 4.6%: Check the row. South / Return_Rate_Pct = 4.6
- Table row North: Revenue_TW 48,250.75, Revenue_LW 44,810.2, Orders_TW 612, Orders_LW 580, Return_Rate_Pct 3.1
- Table row Online: Revenue_TW 61,875.9, Revenue_LW 52,340.8, Orders_TW 890, Orders_LW 771, Return_Rate_Pct 6.4
