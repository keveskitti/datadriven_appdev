import csv
import re
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "output" / "project.sqlite"
SQL_PATH = BASE_DIR / "sql" / "queries.sql"
OUT_DIR = BASE_DIR / "output" / "sql"


def load_queries(path):
    """Split the SQL file at the '-- Qn' marker lines -> {'Q1': 'SELECT ...', ...}."""
    parts = re.split(r"^-- (Q\d+|PRECISION)\s*$", path.read_text(encoding="utf-8-sig"), flags=re.M)
    # parts: [text before the first marker, name, query, name, query, ...]
    return {name: query.strip() for name, query in zip(parts[1::2], parts[2::2])}


def run_queries():
    """Run every query and save its result as output/sql/Qn.csv."""
    if not DB_PATH.exists():
        raise SystemExit(f"Database not found: {DB_PATH} (run db_build.py first)")

    queries = load_queries(SQL_PATH)
    if not queries:
        raise SystemExit(f"No '-- Qn' markers found in {SQL_PATH}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    try:
        for name, query in queries.items():
            cursor = con.execute(query)
            header = [column[0] for column in cursor.description]
            rows = cursor.fetchall()

            if name == "PRECISION":
                out_path = BASE_DIR / "output" / "rule_precision.csv"
            else:
                out_path = OUT_DIR / f"{name}.csv"

            with out_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)

            print(f"{name}: {len(rows)} rows")
    finally:
        con.close()


if __name__ == "__main__":
    run_queries()