import csv
import json
import requests
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AS_OF_DATE = date(2026, 10, 30)
API_BASE = "https://endoflife.date/api/v1/products"

def fetch_product_cycles(product: str, cache_dir: Path) -> list[dict]:
    """Fetch release cycles for an OS product, using output/api_cache/<product>.json."""
    product_key = product.strip().lower()
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{product_key}.json"

    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{API_BASE}/{product_key}.json"
    resp = requests.get(f"{API_BASE}/{product_key}", timeout=15)
    resp.raise_for_status()
    data = resp.json()["result"]["releases"]

    cache_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data

def is_eol(product: str, release: str, cache_dir: Path, as_of: date = AS_OF_DATE) -> tuple[bool, str]:
    """Return (is_eol_bool, eol_value_str) for a given OS product and release."""
    cycles = fetch_product_cycles(product, cache_dir)
    target = release.strip()

    for entry in cycles:
        if entry["name"] == target:
            eol = entry.get("eolFrom")
            if eol:
                eol_date = datetime.strptime(eol, "%Y-%m-%d").date()
                return eol_date <= as_of, eol
            return entry["isEol"], str(entry["isEol"])
    raise ValueError(f"Release {release} of {product} not found in the API data")