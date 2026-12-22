import csv
import sqlite3
from pathlib import Path

import eol_client
import validation

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUT_DIR = BASE_DIR / "output"
DB_PATH = OUT_DIR / "project.sqlite"

SCHEMA = """
CREATE TABLE devices(
    DeviceID        TEXT PRIMARY KEY,
    Model           TEXT NOT NULL,
    DeviceType      TEXT NOT NULL,
    OSProduct       TEXT NOT NULL,
    OSRelease       TEXT NOT NULL,
    PurchaseDate    TEXT NOT NULL,
    Department      TEXT NOT NULL
);

CREATE TABLE parts(
    PartCode        TEXT PRIMARY KEY,
    PartName        TEXT NOT NULL,
    UnitCostHUF     INTEGER NOT NULL,
    StockQty        INTEGER NOT NULL
);

CREATE TABLE tickets(
    TicketID            TEXT PRIMARY KEY,
    DeviceID            TEXT NOT NULL,
    OpenedDate          TEXT NOT NULL,
    PartCode            TEXT NOT NULL,
    QuantityNeeded      INTEGER NOT NULL,
    Priority            TEXT NOT NULL,
    ProblemDescription  TEXT NOT NULL,

    FOREIGN KEY(DeviceID) REFERENCES devices(DeviceID),
    FOREIGN KEY(PartCode) REFERENCES parts(PartCode)
);

CREATE TABLE api_eol(
    Product     TEXT NOT NULL,
    Release     TEXT NOT NULL,
    EolFrom     TEXT,
    IsEol       INTEGER NOT NULL,

    PRIMARY KEY (Product, Release)
);

CREATE TABLE extractions (
    RecordID            TEXT PRIMARY KEY,
    symptom_category    TEXT,
    data_loss_risk      INTEGER,
    safety_issue        INTEGER,
    ExtractionStatus    TEXT NOT NULL,

    FOREIGN KEY(RecordID) REFERENCES tickets(TicketID)
);

CREATE TABLE flags (
    RecordID    TEXT NOT NULL,
    RuleID      TEXT NOT NULL,
    ReasonCode  TEXT NOT NULL,
    Severity    TEXT NOT NULL,
    RiskScore   REAL NOT NULL,

    PRIMARY KEY (RecordID, RuleID),
    FOREIGN KEY(RecordID) REFERENCES tickets(TicketID)
);

CREATE TABLE cases(
    CaseID              TEXT PRIMARY KEY,
    Severity            TEXT NOT NULL,
    RiskScore           REAL NOT NULL,
    ReasonCodes         TEXT NOT NULL,
    Status              TEXT NOT NULL,
    Model               TEXT,
    OSProduct           TEXT,
    OSRelease           TEXT,
    PartName            TEXT,
    Priority            TEXT,
    symptom_category    TEXT,

    FOREIGN KEY(CaseID) REFERENCES tickets(TicketID)
);

CREATE TABLE reviews (
    CaseID          TEXT PRIMARY KEY,
    ReviewDecision  TEXT NOT NULL,
    ConfirmedCodes  TEXT NOT NULL,
    ReviewerNotes   TEXT NOT NULL,

    FOREIGN KEY(CaseID) REFERENCES cases(CaseID)
);

CREATE TABLE review_codes(
    CaseID      TEXT NOT NULL,
    ReasonCode  TEXT NOT NULL,

    PRIMARY KEY(CaseID, ReasonCode),
    FOREIGN KEY(CaseID) REFERENCES reviews(CaseID)
);
"""


def read_csv(path):
    """CSV file -> list of dicts."""
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def insert_rows(con, table, rows):
    """Insert a list of dicts. The dict keys must be the column names of the table."""
    if not rows:
        return
    cols = list(rows[0])
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    con.executemany(sql, [list(r.values()) for r in rows])
    print(f"{table:13}: {len(rows)} rows")


def build_database():
    DB_PATH.unlink(missing_ok=True)  
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)

    # Master data
    devices = read_csv(DATA_DIR / "devices.csv")
    insert_rows(con, "devices", devices)
    insert_rows(con, "parts", read_csv(DATA_DIR / "parts.csv"))

    # Tickets table
    valid, _rejected = validation.validate_tickets(
        DATA_DIR / "tickets_team.csv",
        DATA_DIR / "devices.csv",
        DATA_DIR / "parts.csv",
        OUT_DIR / "rejected_rows.csv",
    )
    insert_rows(con, "tickets", [{k: (v or "").strip() for k, v in r.items()} for r in valid])

    # API table
    api_rows = []
    for prod, rel in sorted({(d["OSProduct"], d["OSRelease"]) for d in devices}):
        is_eol, value = eol_client.is_eol(prod, rel, OUT_DIR / "api_cache")
        api_rows.append({
            "Product": prod,
            "Release": rel,
            "EolFrom": value if value[:1].isdigit() else None,  # only real dates
            "IsEol": int(is_eol),
        })
    insert_rows(con, "api_eol", api_rows)

    # Extractions table
    extractions = read_csv(OUT_DIR / "extractions.csv")
    for r in extractions:
        ok = r["ExtractionStatus"] == "ok"
        r["symptom_category"] = r["symptom_category"] if ok else None
        for col in ("data_loss_risk", "safety_issue"):
            r[col] = int(r[col] == "true") if ok else None
    insert_rows(con, "extractions", extractions)

    # Flags table
    insert_rows(con, "flags", read_csv(OUT_DIR / "flags.csv"))

    # Cases table
    cases = read_csv(OUT_DIR / "cases.csv")
    insert_rows(con, "cases", cases)

    # Reviews table
    reviews_path = OUT_DIR / "reviews.csv"
    if reviews_path.exists():
        case_ids = {c["CaseID"] for c in cases}
        reviews, codes = [], []
        for r in read_csv(reviews_path):
            if r["CaseID"] not in case_ids:
                print(f"WARNING: review of {r['CaseID']} skipped (no such case)")
                continue
            reviews.append(r)
            for code in r["ConfirmedCodes"].split(";"):
                if code:
                    codes.append({"CaseID": r["CaseID"], "ReasonCode": code})
        insert_rows(con, "reviews", reviews)
        insert_rows(con, "review_codes", codes)

    con.commit()
    con.close()


if __name__ == "__main__":
    build_database()