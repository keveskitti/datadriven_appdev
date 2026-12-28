import csv
from pathlib import Path

import eol_client
import llm_extract
import rules
import validation
import llm_eval
import db_build
import run_queries
from collections import Counter


BASE_DIR = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    valid, rejected = validation.validate_tickets(
        BASE_DIR / "data" / "tickets_team.csv",
        BASE_DIR / "data" / "devices.csv",
        BASE_DIR / "data" / "parts.csv",
        BASE_DIR / "output" / "rejected_rows.csv",
    )
    print(f"Valid: {len(valid)} | Rejected: {len(rejected)}")

    devices_path = BASE_DIR / "data" / "devices.csv"
    cache_dir = BASE_DIR / "output" / "api_cache"

    seen: set[tuple[str, str]] = set()
    with devices_path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            seen.add((row["OSProduct"].strip(), row["OSRelease"].strip()))

    for prod, rel in sorted(seen):
        eol_flag, eol_val = eol_client.is_eol(prod, rel, cache_dir)
        status = "EOL" if eol_flag else "Supported"
        print(f"{prod:8} {rel:6} -> {status:9} (eol: {eol_val})")

    # #13: Gemini extraction
    extracted, calls, hits = llm_extract.extract_tickets()
    print(f"Extracted: {len(extracted)} | New API calls: {calls} | Cache hits: {hits}")

    # #10: Flags and Cases
    flags, cases = rules.run_rules()
    print(f"Cases: {len(cases)} | Flags: {len(flags)}")

    # #14: Evaulation
    scores = llm_eval.evaluate_dev_set()
    for field, acc in scores.items():
        status = "PASS" if acc >= 0.80 else "FAIL"
        print(f"{field:18}: {acc:.0%} ({status})")

    # #15: Build database
    db_build.build_database()

    # #16: Run queries
    run_queries.run_queries()

    # Counter for README.md file
    out_dir = BASE_DIR / "output"
    for filename, column in (("flags.csv", "RuleID"), ("cases.csv", "Severity")):
        with (out_dir / filename).open("r", encoding="utf-8-sig", newline="") as f:
            counts = Counter(row[column] for row in csv.DictReader(f))
        print(column, dict(sorted(counts.items())))