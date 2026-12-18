import csv
import re
from datetime import date, datetime
from pathlib import Path

from eol_client import AS_OF_DATE, is_eol
from validation import validate_tickets

BASE_DIR = Path(__file__).resolve().parent.parent

SAFETY_KEYWORDS = re.compile(
    r"\b(smoke|smelled burnt|burnt plastic|swollen|battery|spark|fire|shock|hot|overheat|data loss|no backup)\b",
    re.IGNORECASE,
)


def load_csv_by_key(path: Path, key_col: str) -> dict[str, dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return {row[key_col].strip(): row for row in csv.DictReader(f)}


def load_extractions(path: Path) -> dict[str, dict]:
    """Load M2's extractions.csv keyed by TicketID if it exists."""
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        key_col = "TicketID" if "TicketID" in (reader.fieldnames or []) else "CaseID"
        return {row[key_col].strip(): row for row in reader if row.get(key_col, "").strip()}


def evaluate_rules(
    valid_tickets: list[dict],
    devices_by_id: dict[str, dict],
    parts_by_code: dict[str, dict],
    cache_dir: Path,
    extractions_by_id: dict[str, dict] | None = None,
    as_of: date = AS_OF_DATE,
) -> tuple[list[dict], list[dict]]:
    extractions_by_id = extractions_by_id or {}

    # R4 helper: count tickets per DeviceID in this batch
    device_ticket_counts: dict[str, int] = {}
    for t in valid_tickets:
        did = t["DeviceID"].strip()
        device_ticket_counts[did] = device_ticket_counts.get(did, 0) + 1

    flags_rows: list[dict] = []
    cases_rows: list[dict] = []

    for t in valid_tickets:
        tid = t["TicketID"].strip()
        did = t["DeviceID"].strip()
        pcode = t["PartCode"].strip()
        qty = int(t["QuantityNeeded"].strip())
        priority = t["Priority"].strip()
        desc = t["ProblemDescription"].strip()

        dev = devices_by_id[did]
        part = parts_by_code[pcode]
        stock_qty = int(part["StockQty"].strip())
        unit_cost_huf = int(part["UnitCostHUF"].strip())
        purchase_date = datetime.strptime(dev["PurchaseDate"].strip(), "%Y-%m-%d").date()

        reasons: list[str] = []
        score = 0

        # R1: Safety or data-loss risk in description
        if SAFETY_KEYWORDS.search(desc):
            reasons.append("SAFETY_OR_DATA_RISK")
            score += 40

        # R2: OS release is End-of-Life as of AS_OF_DATE
        eol_flag, _ = is_eol(dev["OSProduct"], dev["OSRelease"], cache_dir, as_of=as_of)
        if eol_flag:
            reasons.append("EOL_OS")
            score += 25

        # R3: Stock shortage for requested part quantity
        if pcode != "PT-NONE" and qty > stock_qty:
            reasons.append("STOCK_SHORTAGE")
            score += 20

        # R4: Repeat device (baseline threshold: 3+ tickets; tune to 4+ in #12)
        if device_ticket_counts[did] >= 3:
            reasons.append("REPEAT_DEVICE")
            score += 15

        # R5: High-value / aging hardware or Urgent priority
        age_days = (as_of - purchase_date).days
        if priority == "Urgent" or (unit_cost_huf * qty >= 50000 and age_days >= 1095):
            reasons.append("HIGH_VALUE_OR_URGENT")
            score += 15

        # Gap 1 fix: only create a case if at least one rule fired
        if not reasons:
            continue

        severity = "High" if score >= 50 else "Medium"
        reason_str = ";".join(reasons)
        symptom_cat = extractions_by_id.get(tid, {}).get("symptom_category", "").strip()

        for code in reasons:
            flags_rows.append({
                "TicketID": tid,
                "DeviceID": did,
                "RuleCode": code,
            })

        # Gap 2 fix: match P07 Review Queue SharePoint columns
        cases_rows.append({
            "CaseID": tid,
            "Severity": severity,
            "RiskScore": score,
            "ReasonCodes": reason_str,
            "Status": "New",
            "Model": dev["Model"].strip(),
            "OSProduct": dev["OSProduct"].strip(),
            "OSRelease": dev["OSRelease"].strip(),
            "PartName": part["PartName"].strip(),
            "Priority": priority,
            "symptom_category": symptom_cat,
            "ApprovalStatus": "None",
        })

    return flags_rows, cases_rows


def run_rules(
    data_dir: Path = BASE_DIR / "data",
    output_dir: Path = BASE_DIR / "output",
    tickets_file: str = "tickets_team.csv",
) -> tuple[list[dict], list[dict]]:
    valid_tickets, _ = validate_tickets(
        data_dir / tickets_file,
        data_dir / "devices.csv",
        data_dir / "parts.csv",
        output_dir / "rejected_rows.csv",
    )
    devices_by_id = load_csv_by_key(data_dir / "devices.csv", "DeviceID")
    parts_by_code = load_csv_by_key(data_dir / "parts.csv", "PartCode")
    extractions_by_id = load_extractions(output_dir / "extractions.csv")

    flags_rows, cases_rows = evaluate_rules(
        valid_tickets,
        devices_by_id,
        parts_by_code,
        output_dir / "api_cache",
        extractions_by_id=extractions_by_id,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "flags.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["TicketID", "DeviceID", "RuleCode"])
        writer.writeheader()
        writer.writerows(flags_rows)

    case_fields = [
        "CaseID",
        "Severity",
        "RiskScore",
        "ReasonCodes",
        "Status",
        "Model",
        "OSProduct",
        "OSRelease",
        "PartName",
        "Priority",
        "symptom_category",
        "ApprovalStatus",
    ]
    with (output_dir / "cases.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=case_fields)
        writer.writeheader()
        writer.writerows(cases_rows)

    return flags_rows, cases_rows


if __name__ == "__main__":
    flags, cases = run_rules()
    print(f"Cases: {len(cases)} | Flags: {len(flags)}")