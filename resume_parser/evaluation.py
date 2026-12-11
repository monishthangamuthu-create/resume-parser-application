"""Field-level exact-match evaluation for a labeled JSON validation set."""

FIELDS = ("name", "email", "phone", "education", "skills", "work_experience")


def _normalize(value):
    normalized = str(value or "").strip().casefold()
    return "" if normalized in {"not found", "n/a", "none", "null"} else normalized


def evaluate(gold_records: list[dict], predicted_records: list[dict]) -> dict:
    """Return exact-match accuracy per field and overall; requires aligned rows."""
    if len(gold_records) != len(predicted_records):
        raise ValueError("Gold and predicted record counts must match.")
    if not gold_records:
        raise ValueError("At least one labeled record is required.")
    per_field = {}
    for field in FIELDS:
        pairs = [(_normalize(g.get(field, "")), _normalize(p.get(field, ""))) for g, p in zip(gold_records, predicted_records)]
        correct = sum(g == p for g, p in pairs)
        true_positive = sum(bool(g) and g == p for g, p in pairs)
        false_positive = sum(bool(p) and g != p for g, p in pairs)
        false_negative = sum(bool(g) and g != p for g, p in pairs)
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_field[field] = {
            "exact_match_accuracy": correct / len(gold_records),
            "precision": precision, "recall": recall, "f1": f1,
            "correct": correct, "total": len(gold_records),
        }
    exact_all = sum(all(_normalize(g.get(f, "")) == _normalize(p.get(f, "")) for f in FIELDS) for g, p in zip(gold_records, predicted_records))
    return {"overall_exact_match_accuracy": exact_all / len(gold_records), "records": len(gold_records), "fields": per_field}
