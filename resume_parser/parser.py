"""Local, rule-based resume text extraction with explicit missing values."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re
import shutil
import os

import pymupdf
from docx import Document

NOT_FOUND = "Not found"
HEADINGS = {
    "education": {"education", "academic background", "qualifications", "academic qualifications"},
    "skills": {"skills", "technical skills", "core competencies", "areas of expertise"},
    "experience": {"experience", "work experience", "employment history", "professional experience", "work history"},
}
STOP_HEADINGS = set().union(*HEADINGS.values()) | {
    "summary", "profile", "objective", "projects", "certifications", "languages", "awards", "references"
}
SKILL_CATALOG = (
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "SQL", "Excel", "Power BI", "Tableau",
    "Machine Learning", "Data Analysis", "Data Science", "React", "Node.js", "Django", "Flask", "AWS",
    "Azure", "Docker", "Kubernetes", "Git", "Pandas", "NumPy", "Communication", "Project Management",
)


class ResumeParseError(ValueError):
    """A user-correctable file or extraction error."""


def _normalize(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\r", "\n")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip(" \t•●▪|-") for line in text.splitlines())


def extract_text(filename: str, content: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if not content:
        raise ResumeParseError("This file is empty.")
    if len(content) > 10 * 1024 * 1024:
        raise ResumeParseError("The file is larger than the 10 MB limit.")
    if suffix == ".pdf":
        try:
            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                text = "\n".join(page.get_text("text") for page in pdf)
                if not text.strip() and os.getenv("RESUME_PARSER_OCR", "1") != "0":
                    if not shutil.which("tesseract"):
                        raise ResumeParseError("No text was found. This scanned PDF needs Tesseract OCR; install Tesseract and add it to PATH, then restart the application.")
                    try:
                        language = os.getenv("OCR_LANGUAGE", "eng")
                        text = "\n".join(page.get_text("text", textpage=page.get_textpage_ocr(language=language, dpi=200)) for page in pdf)
                    except Exception as exc:
                        raise ResumeParseError("OCR could not read this scanned PDF. Check that Tesseract and the selected language data are installed.") from exc
        except ResumeParseError:
            raise
        except Exception as exc:
            raise ResumeParseError("Could not read this PDF. It may be damaged or password protected.") from exc
        if not text.strip():
            raise ResumeParseError("No readable text was found in this PDF, even after OCR.")
    elif suffix == ".docx":
        try:
            document = Document(BytesIO(content))
        except Exception as exc:
            raise ResumeParseError("Could not read this DOCX file. It may be damaged or unsupported.") from exc
        chunks = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    chunks.append(" | ".join(cells))
        text = "\n".join(chunks)
        if not text.strip():
            raise ResumeParseError("No readable text was found in this DOCX file.")
    else:
        raise ResumeParseError("Unsupported file type. Upload a PDF or DOCX file.")
    return _normalize(text)


def _section(text: str, field: str) -> str:
    lines = [line for line in _normalize(text).splitlines() if line]
    names = HEADINGS[field]
    values: list[str] = []
    active = False
    for line in lines:
        heading = line.rstrip(":").strip().lower()
        if active and heading in STOP_HEADINGS:
            break
        if heading in names:
            active = True
            continue
        if not active:
            labeled = re.match(rf"(?i)^{re.escape(field)}\s*:\s*(.+)$", line)
            if labeled:
                return labeled.group(1).strip()
        else:
            values.append(line)
    return "; ".join(values) if values else NOT_FOUND


def _name(text: str) -> str:
    lines = [line for line in _normalize(text).splitlines() if line]
    for line in lines[:12]:
        match = re.match(r"(?i)^name\s*:\s*(.+)$", line)
        if match:
            return match.group(1).strip()
    ignored = {"resume", "curriculum vitae", "professional summary", "profile"}
    for line in lines[:8]:
        if line.lower().rstrip(":") in ignored or re.search(r"@|\d|linkedin|github|https?://", line, re.I):
            continue
        tokens = line.split()
        if 2 <= len(tokens) <= 4 and all(re.fullmatch(r"[^\W\d_]+(?:[.'’-][^\W\d_]+)*", token, re.UNICODE) for token in tokens):
            return line
    return NOT_FOUND


def _email(text: str) -> str:
    match = re.search(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    return match.group(0) if match else NOT_FOUND


def _phone(text: str) -> str:
    for match in re.finditer(r"(?<!\w)\+?\d[\d().\s-]{7,}\d(?!\w)", text):
        digits = re.sub(r"\D", "", match.group(0))
        if 10 <= len(digits) <= 15:
            return match.group(0).strip()
    return NOT_FOUND


def _skills(text: str) -> str:
    section = _section(text, "skills")
    if section != NOT_FOUND:
        return section
    matched = [skill for skill in SKILL_CATALOG if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", text, re.I)]
    return ", ".join(matched) if matched else NOT_FOUND


def _experience_details(raw: str) -> list[dict[str, str]]:
    if raw == NOT_FOUND:
        return []
    entries = [part.strip() for part in re.split(r"\s*;\s*|\n", raw) if part.strip()]
    results = []
    for entry in entries:
        dates = re.findall(r"\b(?:19|20)\d{2}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(?:19|20)\d{2}\b", entry, re.I)
        results.append({"description": entry, "dates": ", ".join(dict.fromkeys(dates)) or NOT_FOUND})
    return results


def _evidence(text: str, field: str, value: str) -> list[str]:
    """Keep short, verbatim source lines beside extracted values for human review."""
    if value == NOT_FOUND:
        return []
    lines = [line.strip() for line in _normalize(text).splitlines() if line.strip()]
    section_field = {"education": "education", "skills": "skills", "work_experience": "experience"}.get(field)
    if section_field:
        labels = "|".join(re.escape(label) for label in HEADINGS[section_field])
        labeled = [line[:300] for line in lines if re.match(rf"(?i)^(?:{labels})\s*:", line)]
        if labeled:
            return labeled[:5]
        result, active = [], False
        for line in lines:
            heading = line.rstrip(":").strip().lower()
            if active and heading in STOP_HEADINGS:
                break
            if heading in HEADINGS[section_field]:
                active = True
                continue
            if active:
                result.append(line)
        if result:
            return [line[:300] for line in result[:5]]
    if field == "name":
        return [line[:300] for line in lines[:10] if value.casefold() in line.casefold()][:1]
    if field == "email":
        return [line[:300] for line in lines if value.casefold() in line.casefold()][:1]
    if field == "phone":
        digits = re.sub(r"\D", "", value)
        return [line[:300] for line in lines if digits and digits in re.sub(r"\D", "", line)][:1]
    if field == "skills":
        needles = [part.strip().casefold() for part in value.replace(";", ",").split(",") if part.strip()]
        return [line[:300] for line in lines if any(word in line.casefold() for word in needles)][:5]
    return []


def parse_resume(filename: str, content: bytes) -> dict:
    text = extract_text(filename, content)
    experience = _section(text, "experience")
    fields = {
        "name": _name(text),
        "email": _email(text),
        "phone": _phone(text),
        "education": _section(text, "education"),
        "skills": _skills(text),
        "work_experience": experience,
    }
    return {
        "file_name": Path(filename).name,
        **fields,
        "evidence": {field: _evidence(text, field, value) for field, value in fields.items()},
        "experience_entries": _experience_details(experience),
    }
