# P07 — RepairQueue: IT repair desk tickets

> This file describes **both versions** of the project: the **team** version (full-time students, 3 per team) and the **solo** version (part-time students, one person). Read `../PROJECT_RULES.md` first: it defines what every project must contain, the output files and the grading. This brief adds only what is specific to this project.
>
> **As-of date: 2026-10-30.** R1 compares the end-of-life date with it. Use this fixed date, not today's date, so that your results can be compared with the reference results.

## 1. Scenario

The IT repair desk of a mid-sized company receives tickets for laptops, desktops, phones and lab servers. Users describe the problem in free text. The desk lead wants a review queue of tickets on devices whose operating system is no longer supported, tickets with safety or data-loss risk, tickets that need more spare parts than the stock holds, and devices that keep coming back.

A technician confirms the issue, marks it as a false positive or asks for more information. No part is ordered and no device is retired by the application.

## 2. Team and solo version at a glance

| | Team (3 students) | Solo (1 student) |
|---|---|---|
| Records file | `data/tickets_team.csv` (66 rows) | `data/tickets_solo.csv` (24 rows) |
| Review rules (Section 6) | R1, R2, R3, R4, R5 | R1, R2, R3 |
| SQL reports (Section 7) | Q1, Q2, Q3, Q4, Q5 | Q1, Q2 |
| App (Section 8) | browse + review (with confirmed codes) + dashboard, approval gate on Resolve | browse + review, approval state shown |
| Flows (Section 9) | F1 with duplicate check and error path, F2, F3 (own idea) | F1, F2 |
| Feedback loop (Section 10) | review of every case, precision per rule, tuning of R4 | — |
| Extensions | two from the menu in `PROJECT_RULES.md`, Section 3.10 | — |

Both records files contain some **invalid rows** on purpose. Your validation must find them (`PROJECT_RULES.md`, Section 3.1).

## 3. Data files (`data/`)

All files are UTF-8 CSV with a header row, comma separator and a decimal **point**. The data is synthetic.

### `devices.csv` — master data, 30 rows

| Column | Type | Meaning |
|---|---|---|
| `DeviceID` | text | primary key |
| `Model` | text | device model |
| `DeviceType` | text | Laptop, Desktop, Phone or Server |
| `OSProduct` | text | operating system, as named by endoflife.date (ubuntu, debian, macos, ios) |
| `OSRelease` | text | release of the operating system, as named by endoflife.date |
| `PurchaseDate` | text | YYYY-MM-DD |
| `Department` | text | department using the device |

### `parts.csv` — master data, 9 rows

| Column | Type | Meaning |
|---|---|---|
| `PartCode` | text | primary key |
| `PartName` | text | spare part |
| `UnitCostHUF` | integer | cost of one piece, HUF |
| `StockQty` | integer | pieces in the repair-desk stock today |

### `tickets_team.csv` and `tickets_solo.csv` — the records to check (one row = one repair ticket)

| Column | Allowed format | Meaning |
|---|---|---|
| `TicketID` | text, unique | unique ticket ID, e.g. TK-4001 |
| `DeviceID` | must exist in `devices.csv` (`DeviceID`) | reference to devices.csv |
| `OpenedDate` | date `YYYY-MM-DD` | YYYY-MM-DD |
| `PartCode` | must exist in `parts.csv` (`PartCode`) | reference to parts.csv (PT-NONE if no part is needed) |
| `QuantityNeeded` | whole number, 1–20 | pieces of the part needed |
| `Priority` | one of: `Low`, `Normal`, `Urgent` | priority chosen by the user |
| `ProblemDescription` | free text | free-text problem description (input for Gemini) |

The solo file contains the first 18 valid records of the team file plus the same 6 invalid rows.

### `llm_dev_set.csv` — labelled texts for testing your Gemini prompt

10 texts in the style of `ProblemDescription`, with the correct answers in the `gold_…` columns (lists are written as JSON, Booleans as `true`/`false`). Use it to measure the accuracy of your extraction (`PROJECT_RULES.md`, Section 3.3).

## 4. Public API

- **API:** endoflife.date API. Documentation: <https://endoflife.date/docs/api/v1/>
- **Example request:** `GET https://endoflife.date/api/v1/products/ubuntu  (also debian, macos, ios)`
- **What you need from it:** For each OSProduct/OSRelease of the devices, the end-of-life date of that release (`eolFrom` of the matching item in `result.releases`, matched by `name`). One request per product.
- **Store it in SQLite as:** `api_eol (Product, Release, EolFrom, IsEol)`
- A release whose `eolFrom` is empty and whose `isEol` is false is still supported. If `eolFrom` is empty but `isEol` is true, treat it as end of life.
- No API key is needed. Call it politely: cache the responses, so that a rerun does not call the API again.
- Check the documentation yourself; the example shows the idea, not necessarily every parameter you need.

## 5. Gemini extraction

From the free-text column **`ProblemDescription`** of every accepted record, extract a JSON object with exactly these fields:

| Field | JSON type | Allowed values / meaning |
|---|---|---|
| `symptom_category` | string | one of: battery, display, keyboard, storage, network, software, other |
| `data_loss_risk` | boolean | true if important data may be lost (no backup, failing disk) |
| `safety_issue` | boolean | true if there is a physical safety risk (swollen battery, overheating, burning smell, sparks) |

Hint for the prompt: A failing disk is a data-loss risk only if the text suggests that data is not backed up.

## 6. Review rules

A record that matches a rule gets a **flag**. One record can match several rules. RiskScore of a flag: High = 0.9, Medium = 0.6.

| Rule | ReasonCode | Severity | Input | Condition | Version |
|---|---|---|---|---|---|
| R1 | `OS_END_OF_LIFE` | High | API | The device's operating-system release has an end-of-life date (API) on or before the as-of date (2026-10-30). Flag every ticket of that device. | team and solo |
| R2 | `SAFETY_OR_DATA_RISK` | High | Gemini | Gemini extracted safety_issue = true or data_loss_risk = true. | team and solo |
| R3 | `PART_SHORTAGE` | Medium | data | QuantityNeeded is strictly greater than the part's StockQty. | team and solo |
| R4 | `REPEAT_DEVICE` | Medium | data, several rows together | A device has 3 or more accepted tickets. Flag every ticket of that device. Two tickets are not flagged. | team only |
| R5 | `PRIORITY_MISMATCH` | Medium | Gemini + data | Priority = `Urgent` but Gemini extracted neither safety_issue nor data_loss_risk, or Priority = `Low` but Gemini extracted safety_issue = true or data_loss_risk = true. | team only |

**Boundary cases.** Your code must handle these exactly as stated, and your tests must cover them:

- QuantityNeeded equal to StockQty is not a shortage (R3).
- An end-of-life date equal to the as-of date counts as end of life (R1: on or before).
- Team: a device with exactly 2 tickets is not flagged by R4.

## 7. SQL reports

Write each report as one SQL query in `sql/queries.sql` and save its result as `output/sql/Qn.csv`. The result must have exactly these columns, in this order.

| Report | Title | Result columns | Rows and sort order | Version |
|---|---|---|---|---|
| Q1 | Tickets waiting for parts | TicketID, Model, PartName, QuantityNeeded, StockQty, MissingQty | Tickets where QuantityNeeded > StockQty; MissingQty = QuantityNeeded − StockQty. Sort by MissingQty descending, then TicketID. | team and solo |
| Q2 | Tickets by device type | DeviceType, TicketCount, UrgentCount, PartCostHUF | PartCostHUF = sum of QuantityNeeded × UnitCostHUF. Sort by DeviceType. | team and solo |
| Q3 | Devices with repeat tickets | Model, Department, TicketCount, FirstOpened, LastOpened | Devices with 3 or more tickets (R4). Sort by TicketCount descending, then Model. | team only |
| Q4 | Review cases by operating system | OSProduct, OSRelease, TicketCount, CaseCount, HighCaseCount | A ticket counts once, even with several flags. Sort by OSProduct, then OSRelease. | team only |
| Q5 | Days since the previous ticket of the device | DeviceID, Model, TicketID, OpenedDate, PreviousOpened, DaysSincePrevious | Only tickets that have an earlier ticket of the same device. PreviousOpened = OpenedDate of the previous ticket of that device (`LAG()`, ordered by OpenedDate, then TicketID); DaysSincePrevious = the difference in days. Sort by DeviceID, OpenedDate, TicketID. | team only |

If a report needs a value computed in Python (for example a converted amount or a number of working days), store that value in SQLite as well, so the query can use it. Q5 (team) must use a window function (`... OVER (...)`) or a CTE (`WITH ...`), as its description says.

## 8. App

Import `output/cases.csv` into a SharePoint list named **`P07 Review Queue`** (`PROJECT_RULES.md`, Section 3.6). Besides the common case columns, `cases.csv` and the list must contain these context columns, so the reviewer can decide without opening other files:

`Model`, `OSProduct`, `OSRelease`, `PartName`, `Priority`, `symptom_category`

(Columns from master files, the API or the Gemini extraction are looked up in Python before export.)

## 9. Flows

- **F1 (team and solo):** the Python pipeline sends the run report to your HTTP flow; the flow writes it into the Excel table and answers with a receipt (`PROJECT_RULES.md`, Section 3.7).
- **F2 (team and solo):** the reviewer requests approval from the app; a High case goes to the approver (yourself), a Medium case gets `NotRequired`; the decision is written back to the list (`PROJECT_RULES.md`, Section 3.7).
- **F3 (team only):** your own flow. An idea that fits this project: a Teams adaptive card to the technician for every Urgent case with a safety issue; the card's answer sets the case to InReview. You may choose another idea, but it must use at least one Power Automate feature that was not covered in class. Send messages only to your own university address or your own Teams chat.

## 10. Review guideline and feedback loop (team only)

The members of a team act as the reviewers described in Section 1. They review **every case** in the app and record which reason codes of the case they confirm. Then the team measures how precise each rule is and tunes one rule (`PROJECT_RULES.md`, Section 3.9).

**Guideline for the reviewers**

1. Check every reason code of the case: is its condition really true? Use the record, the master data and the API values, and **read the original `ProblemDescription` yourself** instead of trusting the Gemini extraction. A code whose condition is not true (for example because Gemini misread the text) is not confirmed.
2. **Business tolerance for R4 `REPEAT_DEVICE`.** The desk lead escalates a device only **from its fourth ticket**: three tickets are normal for heavily used shared devices. The REPEAT_DEVICE flags of a device with exactly 3 tickets are false positives.
3. `ConfirmedCodes` = the confirmed codes of the case. `ReviewDecision` = `Confirmed` if at least one code is confirmed, `FalsePositive` if none is. Use `NeedsMoreInfo` only if the text really does not allow a decision.
4. `ReviewerNotes`: one sentence; for a code you do not confirm, say why (e.g. *tolerated: within the business tolerance* or *the text does not say this*).

**Rule to tune: R4 `REPEAT_DEVICE`.** The rule in Section 6 is stricter than the business tolerance above, so some of its flags will not be confirmed. After the review, measure the precision of every rule, analyse the reviewed R4 flags, and choose a new threshold for R4 from the data: it must remove the flags the reviewers did not confirm and keep every confirmed one. The threshold of Section 6 stays the default of your pipeline (so that `output/` can be compared with the reference); the tuned value is a parameter that writes `output/tuned/`.

## 11. Checklist for this project

- [ ] Rejected rows found with the right reason codes (team: 6 of 66, solo: 6 of 24).
- [ ] API data stored, R1 computed from it.
- [ ] Gemini extraction with JSON schema; accuracy on `llm_dev_set.csv` reported.
- [ ] Rules R1, R2, R3, R4, R5 (team) / R1, R2, R3 (solo), boundary cases tested.
- [ ] SQL reports Q1, Q2, Q3, Q4, Q5 (team) / Q1, Q2 (solo).
- [ ] `P07 Review Queue` list and the review app.
- [ ] Flows F1 and F2 (team: also F3).
- [ ] Team: every case reviewed by the guideline of Section 10; `reviews.csv`, rule precision, R4 tuned with a before/after comparison.
- [ ] Team: two extensions from `PROJECT_RULES.md`, Section 3.10.

The full grading checklist is in `../GRADING_CHECKLIST.md`.
