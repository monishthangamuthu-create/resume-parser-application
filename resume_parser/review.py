"""Explainable extraction coverage and duplicate-contact signals."""

from collections import Counter
import re

REVIEW_FIELDS = ("name", "email", "phone", "education", "skills", "work_experience")


def apply_verified_values(record: dict) -> dict:
    """Return a display/export copy with explicit human corrections applied."""
    return {**record, **(record.get("verified_values") or {})}


def save_verified_values(record: dict, values: dict[str, str]) -> dict:
    """Store nonblank reviewer edits separately so extracted originals remain inspectable."""
    valid = {field: str(value).strip() for field, value in values.items() if field in REVIEW_FIELDS}
    original = record.get("verified_values", {})
    record["verified_values"] = {**original, **valid}
    record["verified_by_human"] = True
    return record


def _contact_key(value: str, field: str) -> str:
    value = str(value or "").strip().casefold()
    if value in {"", "not found", "n/a", "none"}:
        return ""
    return re.sub(r"\D", "", value) if field == "phone" else value


def annotate_records(records: list[dict]) -> list[dict]:
    """Return copies marked for missing-field review and repeated contacts.

    These are data-quality cues only. They do not score or rank candidates.
    """
    effective_rows = [apply_verified_values(row) for row in records]
    emails = Counter(_contact_key(row.get("email"), "email") for row in effective_rows)
    phones = Counter(_contact_key(row.get("phone"), "phone") for row in effective_rows)
    annotated = []
    for row, effective in zip(records, effective_rows):
        missing = [field for field in REVIEW_FIELDS if str(effective.get(field, "")).strip().casefold() in {"", "not found", "n/a", "none"}]
        email = _contact_key(effective.get("email"), "email")
        phone = _contact_key(effective.get("phone"), "phone")
        duplicate = bool((email and emails[email] > 1) or (phone and phones[phone] > 1))
        annotated.append({**row, "review_flags": {"missing_fields": missing, "possible_duplicate_contact": duplicate}})
    return annotated


def match_requirements(record: dict, requirements: list[str]) -> list[dict]:
    """Show exact keyword presence in job-related resume text, without scoring."""
    record = apply_verified_values(record)
    evidence_map = record.get("evidence", {})
    searchable = "\n".join([
        str(record.get("skills", "")),
        str(record.get("education", "")),
        str(record.get("work_experience", "")),
        "\n".join(snippet for field in ("skills", "education", "work_experience") for snippet in evidence_map.get(field, [])),
    ])
    results = []
    for requirement in requirements:
        requirement = requirement.strip()
        if not requirement:
            continue
        pattern = r"(?<!\w)" + re.escape(requirement) + r"(?!\w)"
        present = bool(re.search(pattern, searchable, re.I))
        evidence = []
        if present:
            evidence = [line[:240] for line in searchable.splitlines() if re.search(pattern, line, re.I)][:3]
        results.append({"requirement": requirement, "present": present, "evidence": evidence})
    return results
