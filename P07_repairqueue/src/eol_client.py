import csv
import json
import urllib.request
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AS_OF_DATE = date(2026, 10, 30)
API_BASE = "https://endoflife.date/api"


def fetch_product_cycles(product: str, cache_dir: Path) -> list[dict]:
    """Fetch release cycles for an OS product, using output/api_cache/<product>.json."""
    product_key = product.strip().lower()
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{product_key}.json"

    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{API_BASE}/{product_key}.json"
    req = urllib.request.Request(url, headers={"User-Agent": "P07-RepairQueue/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    cache_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def is_eol(product: str, release: str, cache_dir: Path, as_of: date = AS_OF_DATE) -> tuple[bool, str]:
    """Return (is_eol_bool, eol_value_str) for a given OS product and release."""
    cycles = fetch_product_cycles(product, cache_dir)
    target = release.strip()

    for entry in cycles:
        if str(entry.get("cycle", "")).strip() == target:
            eol = entry.get("eol")
            if isinstance(eol, bool):
                return eol, str(eol)
            if isinstance(eol, str):
                eol_date = datetime.strptime(eol, "%Y-%m-%d").date()
                return eol_date <= as_of, eol
    return False, "unknown"

if __name__ == "__main__":
    devices_path = BASE_DIR / "data" / "devices.csv"
    cache_dir = BASE_DIR / "output" / "api_cache"

    seen: set[tuple[str, str]] = set()
    with devices_path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            seen.add((row["OSProduct"].strip(), row["OSRelease"].strip()))

    for prod, rel in sorted(seen):
        eol_flag, eol_val = is_eol(prod, rel, cache_dir)
        status = "EOL" if eol_flag else "Supported"
        print(f"{prod:8} {rel:6} -> {status:9} (eol: {eol_val})")