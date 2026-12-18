import csv
import sys
from pathlib import Path
from typing import Callable

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from llm_extract import call_gemini, extract_one, load_cache  # noqa: E402


def evaluate_dev_set(
    dev_path: Path = BASE_DIR / "data" / "llm_dev_set.csv",
    cache_path: Path = BASE_DIR / "output" / "llm_cache.json",
    output_path: Path = BASE_DIR / "output" / "llm_dev_eval.csv",
    call_fn: Callable[[str], dict] = call_gemini,
) -> dict[str, float]:
    cache = load_cache(cache_path)
    results: list[dict] = []

    with dev_path.open("r", encoding="utf-8-sig", newline="") as f:
        dev_rows = list(csv.DictReader(f))

    cat_correct = 0
    dl_correct = 0
    safety_correct = 0

    for row in dev_rows:
        dev_id = row["DevID"].strip()
        text = row["Text"].strip()
        gold_cat = row["gold_symptom_category"].strip().lower()
        gold_dl = row["gold_data_loss_risk"].strip().lower()
        gold_safety = row["gold_safety_issue"].strip().lower()

        pred, _ = extract_one(text, cache, cache_path=cache_path, call_fn=call_fn)
        pred_cat = pred["symptom_category"].lower()
        pred_dl = str(pred["data_loss_risk"]).lower()
        pred_safety = str(pred["safety_issue"]).lower()

        cat_ok = pred_cat == gold_cat
        dl_ok = pred_dl == gold_dl
        safety_ok = pred_safety == gold_safety

        cat_correct += int(cat_ok)
        dl_correct += int(dl_ok)
        safety_correct += int(safety_ok)

        results.append({
            "DevID": dev_id,
            "gold_symptom_category": gold_cat,
            "pred_symptom_category": pred_cat,
            "symptom_match": str(cat_ok).lower(),
            "gold_data_loss_risk": gold_dl,
            "pred_data_loss_risk": pred_dl,
            "data_loss_match": str(dl_ok).lower(),
            "gold_safety_issue": gold_safety,
            "pred_safety_issue": pred_safety,
            "safety_match": str(safety_ok).lower(),
        })

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    n = len(dev_rows)
    metrics = {
        "symptom_category": cat_correct / n,
        "data_loss_risk": dl_correct / n,
        "safety_issue": safety_correct / n,
    }
    return metrics


if __name__ == "__main__":
    scores = evaluate_dev_set()
    for field, acc in scores.items():
        status = "PASS" if acc >= 0.80 else "FAIL"
        print(f"{field:18}: {acc:.0%} ({status})")