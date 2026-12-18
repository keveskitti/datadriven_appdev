import validation
import eol_client
import rules

from pathlib import Path
import csv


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

    flags, cases = rules.run_rules()
    print(f"Cases: {len(cases)} | Flags: {len(flags)}")