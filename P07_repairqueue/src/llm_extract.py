import csv
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from validation import validate_tickets 

SYMPTOM_CATEGORIES = ("battery", "display", "keyboard", "network", "software", "storage", "other")
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")  # fixed default model, prev not available
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

SYSTEM_PROMPT = """You classify IT repair ticket descriptions into a strict JSON object with three fields:
- symptom_category: choose the single primary complaint category from ["battery", "display", "keyboard", "network", "software", "storage", "other"].
  - battery: battery drain, charging issues, swollen battery (when battery is the primary complaint)
  - display: cracked screen, black display, flickering, green lines, monitor issues
  - keyboard: keys sticking or not working, double letters, liquid spilled on the keyboard
  - network: Wi-Fi, VPN, no network connectivity
  - software: app crashes, failed OS update, recovery mode, login loop, password issues
  - storage: disk full/slow, SSD SMART warning, clicking drive, storage failure
  - other: power button, fan noise, slow performance/RAM, random restarts
- data_loss_risk: true if there is unbacked-up or stale-backup risk (e.g., no backup, backup months ago, important/thesis files only on this disk, failing drive without backup). False if explicitly backed up to the cloud or no data-loss indicator is mentioned.
- safety_issue: true if there is a physical safety hazard (e.g., swollen battery / case won't close, very hot / overheating, burnt plastic smell, smoke, sparks, fire, shock). False otherwise.
If a secondary sentence mentions a swollen battery or burnt smell alongside another symptom, keep symptom_category as the primary symptom and set safety_issue to true."""

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "symptom_category": {
            "type": "STRING",
            "enum": list(SYMPTOM_CATEGORIES),
        },
        "data_loss_risk": {"type": "BOOLEAN"},
        "safety_issue": {"type": "BOOLEAN"},
    },
    "required": ["symptom_category", "data_loss_risk", "safety_issue"],
}


class GeminiError(RuntimeError):
    """An API call that still fails after the retries."""


def text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def load_cache(cache_path: Path) -> dict[str, dict]:
    if not cache_path.exists():
        return {}
    return json.loads(cache_path.read_text(encoding="utf-8"))


def save_cache(cache_path: Path, cache: dict[str, dict]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")


def validate_extraction(raw: dict) -> dict:
    """Validate LLM JSON strictly before trusting or caching it."""
    category = str(raw.get("symptom_category", "")).strip().lower()
    if category not in SYMPTOM_CATEGORIES:
        raise ValueError(f"Invalid symptom_category: {category!r}")

    data_loss = raw.get("data_loss_risk")
    safety = raw.get("safety_issue")
    if not isinstance(data_loss, bool) or not isinstance(safety, bool):
        raise ValueError(f"Expected booleans for risk/safety, got {data_loss!r}, {safety!r}")

    return {
        "symptom_category": category,
        "data_loss_risk": data_loss,
        "safety_issue": safety,
    }


def call_gemini(text: str, model: str = DEFAULT_MODEL, max_retries: int = 4) -> dict:
    """Call Gemini generateContent REST endpoint with structured JSON output."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in the environment.")

    url = f"{API_BASE}/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": f"Ticket description:\n{text.strip()}"}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        },
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    for attempt in range(max_retries):  # updated for auto retries
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp_data = json.loads(resp.read().decode("utf-8"))
            raw_text = resp_data["candidates"][0]["content"]["parts"][0]["text"]
            return validate_extraction(json.loads(raw_text))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 500, 503) and attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)
                print(f"HTTP {exc.code} — retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise GeminiError(f"Gemini API error (HTTP {exc.code}): {err_body}") from exc
        except (TimeoutError, urllib.error.URLError) as exc:
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)
                print(f"Network/timeout error ({exc}) — retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise GeminiError(f"Gemini API timeout/network error: {exc}") from exc

    raise GeminiError("Gemini API call failed after retries.")


def extract_one(
    text: str,
    cache: dict[str, dict],
    cache_path: Path | None = None,
    call_fn: Callable[[str], dict] = call_gemini,
    delay_seconds: float = 0.25,
) -> tuple[dict, bool]:
    """Return (extraction_dict, was_cache_hit)."""
    key = text_hash(text)
    if key in cache:
        return validate_extraction(cache[key]), True

    try:
        result = validate_extraction(call_fn(text))
    except (ValueError, KeyError, IndexError):  # invalid answer: retry once
        result = validate_extraction(call_fn(text))

    cache[key] = {
        "text": text.strip(),
        "model": DEFAULT_MODEL,
        **result,
    }
    if cache_path is not None:
        save_cache(cache_path, cache)
    if delay_seconds > 0:
        time.sleep(delay_seconds)
    return result, False


def extract_tickets(
    tickets_path: Path = BASE_DIR / "data" / "tickets_team.csv",
    devices_path: Path = BASE_DIR / "data" / "devices.csv",
    parts_path: Path = BASE_DIR / "data" / "parts.csv",
    rejected_path: Path = BASE_DIR / "output" / "rejected_rows.csv",
    cache_path: Path = BASE_DIR / "output" / "llm_cache.json",
    output_path: Path = BASE_DIR / "output" / "extractions.csv",
    call_fn: Callable[[str], dict] = call_gemini,
) -> tuple[list[dict], int, int]:
    """Validate tickets, extract structured fields (with cache), and write extractions.csv."""
    valid_tickets, _ = validate_tickets(tickets_path, devices_path, parts_path, rejected_path)
    cache = load_cache(cache_path)

    rows: list[dict] = []
    api_calls = 0
    cache_hits = 0
    failed = 0

    for t in valid_tickets:
        tid = t["TicketID"].strip()
        desc = t["ProblemDescription"].strip()
        row = {
            "RecordID": tid,
            "symptom_category": "",
            "data_loss_risk": "",
            "safety_issue": "",
            "ExtractionStatus": "failed",
        }
        try:
            extracted, hit = extract_one(desc, cache, cache_path=cache_path, call_fn=call_fn)
        except (RuntimeError, ValueError, KeyError, IndexError) as exc:
            if not os.getenv("GEMINI_API_KEY"):
                raise  # missing key: stop the run
            print(f"{tid}: extraction failed ({exc})")
            rows.append({"RecordID": tid, "symptom_category": "", "data_loss_risk": "",
                         "safety_issue": "", "ExtractionStatus": "failed"})
            continue
        else:
            cache_hits += int(hit)
            api_calls += int(not hit)
            row.update(
                symptom_category=extracted["symptom_category"],
                data_loss_risk=str(extracted["data_loss_risk"]).lower(),
                safety_issue=str(extracted["safety_issue"]).lower(),
                ExtractionStatus="ok",
            )
        rows.append(row)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["RecordID", "symptom_category", "data_loss_risk", "safety_issue", "ExtractionStatus"]
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Failed extractions: {sum(r['ExtractionStatus'] == 'failed' for r in rows)}")
    return rows, api_calls, cache_hits