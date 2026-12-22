import csv
from datetime import date, datetime
from pathlib import Path

from eol_client import AS_OF_DATE, is_eol
from validation import validate_tickets

BASE_DIR = Path(__file__).resolve().parent.parent

# RuleID -> (ReasonCode, Severity)
RULES = {
    "R1": ("OS_END_OF_LIFE", "High"),
    "R2": ("SAFETY_OR_DATA_RISK", "High"),
    "R3": ("PART_SHORTAGE", "Medium"),
    "R4": ("REPEAT_DEVICE", "Medium"),
    "R5": ("PRIORITY_MISMATCH", "Medium"),
}
RISK_SCORE = {"High": 0.9, "Medium": 0.6}


def load_csv_by_key(path: Path, key_col: str) -> dict[str, dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return {row[key_col].strip(): row for row in csv.DictReader(f)}


def load_extractions(path: Path) -> dict[str, dict]:
    """Load extractions.csv keyed by TicketID if it exists."""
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

        dev = devices_by_id[did]
        part = parts_by_code[pcode]
        ext = extractions_by_id.get(tid)
        has_ext = ext is not None and ext.get("ExtractionStatus", "ok") != "failed"
        risky = has_ext and "true" in (
            ext["safety_issue"].strip().lower(),
            ext["data_loss_risk"].strip().lower(),
        )

        eol_flag, _ = is_eol(dev["OSProduct"], dev["OSRelease"], cache_dir, as_of=as_of)

        matched: list[str] = []
        if eol_flag:
            matched.append("R1")
        if risky:
            matched.append("R2")
        if qty > int(part["StockQty"].strip()):
            matched.append("R3")
        if device_ticket_counts[did] >= 3:
            matched.append("R4")
        if has_ext and ((priority == "Urgent" and not risky) or (priority == "Low" and risky)):
            matched.append("R5")

        if not matched:
            continue

        for rule_id in matched:
            code, severity = RULES[rule_id]
            flags_rows.append({
                "RecordID": tid,
                "RuleID": rule_id,
                "ReasonCode": code,
                "Severity": severity,
                "RiskScore": RISK_SCORE[severity],
            })

        severity = "High" if any(RULES[r][1] == "High" for r in matched) else "Medium"
        cases_rows.append({
            "CaseID": tid,
            "Severity": severity,
            "RiskScore": RISK_SCORE[severity],
            "ReasonCodes": ";".join(RULES[r][0] for r in matched),
            "Status": "New",
            "Model": dev["Model"].strip(),
            "OSProduct": dev["OSProduct"].strip(),
            "OSRelease": dev["OSRelease"].strip(),
            "PartName": part["PartName"].strip(),
            "Priority": priority,
            "symptom_category": (ext or {}).get("symptom_category", "").strip(),
        })

    flags_rows.sort(key=lambda r: (r["RecordID"], r["RuleID"]))
    cases_rows.sort(key=lambda r: (-r["RiskScore"], r["CaseID"]))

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
        writer = csv.DictWriter(f, fieldnames=["RecordID", "RuleID", "ReasonCode", "Severity", "RiskScore"])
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