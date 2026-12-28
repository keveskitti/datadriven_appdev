# P07 — Repair Queue (team)

Members: *Bokor Csongor, Kévés Kitti, Somogyi Boglárka*

## 1. Architecture

(diagram: CSV → Python → API / Gemini → SQLite → reports; cases → SharePoint list → app → F2; run report → F1 → Excel)

## 2. Setup

- Python version: `pip install -r requirements.txt`
- Environment variables: `GEMINI_API_KEY`
- Power Platform: 
  - list name: **P07 Review Queue**
  - app name: 
  - flow names: **P07 - F1 Run Report**<br>
    &emsp;&emsp;&emsp;&emsp;&emsp;&nbsp;&nbsp;**P07 - F2 Case Approval**<br>
    &emsp;&emsp;&emsp;&emsp;&emsp;&nbsp;&nbsp;**P07 - F3 Urgent Safety Triage** 

## 3. Commands

| Purpose | Command |
|---|---|
| Full local pipeline | `python main.py --scope team` |
| Tests | `pytest` |
| Send the run report (F1) | `python main.py --scope team --send-report` |
| Team: import the review decisions | `python main.py --scope team --import-reviews <exported file>` |
| Team: run with the tuned threshold | `python main.py --scope team --<your parameter> <value>` |

## 4. Results of the final run

- Rows / accepted / rejected: **66 / 60 / 6**
- Flags per rule: **R1: 18, R2: 17, R3: 12, R4: 7, R5: 9**
- Cases (High / Medium): **29 / 14**

## 5. Database schema

<img width="1920" height="1080" alt="db_schema" src="https://github.com/user-attachments/assets/394403cc-47fc-46c7-851d-b4d0c6101dff" />

## 6. Gemini extraction

- Model, prompt idea, schema
- Accuracy on `llm_dev_set.csv` per field
- Errors and what you changed

## 7. App and flows

- Screens (screenshots)
- F1, F2 (and F3 for teams): trigger, steps, screenshot of a successful run (hide the URL)
- F3 (team): which feature was new for you, and what it does

## 8. Feedback loop (team)

- Who reviewed how many cases; how many were Confirmed / FalsePositive / NeedsMoreInfo
- Precision per rule (`output/rule_precision.csv`); which rules lost precision because of Gemini errors
- Analysis of the tuned rule: table and chart (value behind the rule vs. decision)
- The new threshold and why; `output/tuning_before_after.csv`
- Conclusion: how many fewer cases to review, and why no confirmed flag was lost

## 9. Extensions (team)

For each of the two extensions: what it does, how to run it, evidence (screenshots or link), what you checked.

## 10. Known limitations
*THE LIMIT DOES NOT EXIST*
