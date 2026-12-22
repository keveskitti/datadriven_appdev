import csv
import re
from datetime import datetime
from pathlib import Path

VALID_PRIORITIES = {"Low", "Normal", "Urgent"}


def load_valid_keys(csv_path: Path, key_col: str) -> set[str]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        return {row[key_col].strip() for row in csv.DictReader(f) if row.get(key_col, "").strip()}

def check_row(row: dict, seen_ids: set, devices: set, parts: set) -> str:
    """Return the reason code of the FIRST failed check, or "" if the row is valid."""
    ticket_id = row["TicketID"]
    if not ticket_id:
        return "MISSING_ID"
    if ticket_id in seen_ids:
        return "DUPLICATE_ID"
    if row["DeviceID"] not in devices or row["PartCode"] not in parts:
        return "UNKNOWN_REFERENCE"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["OpenedDate"]):
        return "INVALID_DATE"
    try:
        datetime.strptime(row["OpenedDate"], "%Y-%m-%d")
    except ValueError:
        return "INVALID_DATE"
    qty = row["QuantityNeeded"]
    if not re.fullmatch(r"\d+", qty) or not 1 <= int(qty) <= 20:
        return "INVALID_VALUE"
    if row["Priority"] not in VALID_PRIORITIES or not row["ProblemDescription"]:
        return "INVALID_VALUE"
    return ""

def validate_tickets(
    tickets_path: Path,
    devices_path: Path,
    parts_path: Path,
    rejected_path: Path,
) -> tuple[list[dict], list[dict]]:
    valid_devices = load_valid_keys(devices_path, "DeviceID")
    valid_parts = load_valid_keys(parts_path, "PartCode")

    valid_rows: list[dict] = []
    rejected_rows: list[dict] = []
    seen_ticket_ids: set[str] = set()

    with tickets_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=2):  # line 1 is header
            errors: list[str] = []

            ticket_id = row.get("TicketID", "").strip()
            device_id = row.get("DeviceID", "").strip()
            opened_date = row.get("OpenedDate", "").strip()
            part_code = row.get("PartCode", "").strip()
            qty_raw = row.get("QuantityNeeded", "").strip()
            priority = row.get("Priority", "").strip()
            desc = row.get("ProblemDescription", "").strip()

            # 1. TicketID required & unique
            if not ticket_id:
                errors.append("MISSING_TICKET_ID")
            elif ticket_id in seen_ticket_ids:
                errors.append("DUPLICATE_TICKET_ID")
            else:
                seen_ticket_ids.add(ticket_id)

            # 2. Foreign keys
            if device_id not in valid_devices:
                errors.append(f"UNKNOWN_DEVICE:{device_id}")
            if part_code not in valid_parts:
                errors.append(f"UNKNOWN_PART:{part_code}")

            # 3. Date format & real calendar date
            try:
                datetime.strptime(opened_date, "%Y-%m-%d")
            except ValueError:
                errors.append(f"INVALID_DATE:{opened_date}")

            # 4. Positive integer quantity
            try:
                if int(qty_raw) < 1:
                    errors.append(f"INVALID_QUANTITY:{qty_raw}")
            except ValueError:
                errors.append(f"INVALID_QUANTITY:{qty_raw}")

            # 5. Allowed priority (exact case)
            if priority not in VALID_PRIORITIES:
                errors.append(f"INVALID_PRIORITY:{priority}")

            # 6. Description required
            if not desc:
                errors.append("MISSING_DESCRIPTION")

            if errors:
                rejected_rows.append({
                    "RowNumber": row_num,
                    "TicketID": ticket_id,
                    "Reason": "; ".join(errors),
                })
            else:
                valid_rows.append(row)

    rejected_path.parent.mkdir(parents=True, exist_ok=True)
    with rejected_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["RowNumber", "TicketID", "Reason"])
        writer.writeheader()
        writer.writerows(rejected_rows)

    return valid_rows, rejected_rows


BASE_DIR = Path(__file__).resolve().parent.parent