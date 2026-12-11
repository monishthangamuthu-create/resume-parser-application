"""CSV, JSON, and XLSX exports; Excel output uses only Python's standard library."""

from io import BytesIO, StringIO
import csv
from xml.etree.ElementTree import Element, SubElement, tostring, register_namespace
from zipfile import ZIP_DEFLATED, ZipFile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE = "http://schemas.openxmlformats.org/package/2006/content-types"
register_namespace("", MAIN)
register_namespace("r", OFFICE_REL)
register_namespace("", PACKAGE_REL)
register_namespace("", CONTENT_TYPE)


def flatten_record(record: dict) -> dict:
    flat = dict(record)
    verified = flat.pop("verified_values", {}) or {}
    flat.pop("verified_by_human", None)
    for field, value in verified.items():
        flat[f"original_{field}"] = flat.get(field, "")
        flat[field] = value
    flat["human_verified_fields"] = ", ".join(verified)
    entries = flat.pop("experience_entries", [])
    evidence = flat.pop("evidence", {})
    review_flags = flat.pop("review_flags", {})
    flat["experience_entries"] = "\n".join(
        f"{item['description']} ({item['dates']})" for item in entries
    )
    for field, snippets in evidence.items():
        flat[f"evidence_{field}"] = " | ".join(snippets)
    flat["fields_to_verify"] = ", ".join(review_flags.get("missing_fields", []))
    flat["possible_duplicate_contact"] = "Yes" if review_flags.get("possible_duplicate_contact") else "No"
    return flat


def make_csv(records: list[dict]) -> bytes:
    rows = [flatten_record(record) for record in records]
    columns = list(rows[0]) if rows else ["file_name", "name", "email", "phone", "education", "skills", "work_experience", "experience_entries"]
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def make_xlsx(records: list[dict]) -> bytes:
    rows = [flatten_record(record) for record in records]
    columns = list(rows[0]) if rows else ["file_name", "name", "email", "phone", "education", "skills", "work_experience", "experience_entries"]
    sheet = Element(f"{{{MAIN}}}worksheet")
    sheet_data = SubElement(sheet, f"{{{MAIN}}}sheetData")
    for row_num, values in enumerate([columns] + [[str(row.get(col, "") or "") for col in columns] for row in rows], 1):
        row = SubElement(sheet_data, f"{{{MAIN}}}row", {"r": str(row_num)})
        for col_num, value in enumerate(values, 1):
            letters, n = "", col_num
            while n:
                n, rem = divmod(n - 1, 26)
                letters = chr(65 + rem) + letters
            cell = SubElement(row, f"{{{MAIN}}}c", {"r": f"{letters}{row_num}", "t": "inlineStr"})
            inline = SubElement(cell, f"{{{MAIN}}}is")
            SubElement(inline, f"{{{MAIN}}}t", {"{http://www.w3.org/XML/1998/namespace}space": "preserve"}).text = str(value)

    types = Element(f"{{{CONTENT_TYPE}}}Types")
    SubElement(types, f"{{{CONTENT_TYPE}}}Default", {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
    SubElement(types, f"{{{CONTENT_TYPE}}}Default", {"Extension": "xml", "ContentType": "application/xml"})
    SubElement(types, f"{{{CONTENT_TYPE}}}Override", {"PartName": "/xl/workbook.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"})
    SubElement(types, f"{{{CONTENT_TYPE}}}Override", {"PartName": "/xl/worksheets/sheet1.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"})

    root_rels = Element(f"{{{PACKAGE_REL}}}Relationships")
    SubElement(root_rels, f"{{{PACKAGE_REL}}}Relationship", {"Id": "rId1", "Type": f"{OFFICE_REL}/officeDocument", "Target": "xl/workbook.xml"})
    workbook = Element(f"{{{MAIN}}}workbook")
    sheets = SubElement(workbook, f"{{{MAIN}}}sheets")
    SubElement(sheets, f"{{{MAIN}}}sheet", {"name": "Candidates", "sheetId": "1", f"{{{OFFICE_REL}}}id": "rId1"})
    book_rels = Element(f"{{{PACKAGE_REL}}}Relationships")
    SubElement(book_rels, f"{{{PACKAGE_REL}}}Relationship", {"Id": "rId1", "Type": f"{OFFICE_REL}/worksheet", "Target": "worksheets/sheet1.xml"})

    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as package:
        for name, element in (
            ("[Content_Types].xml", types), ("_rels/.rels", root_rels),
            ("xl/workbook.xml", workbook), ("xl/_rels/workbook.xml.rels", book_rels),
            ("xl/worksheets/sheet1.xml", sheet),
        ):
            package.writestr(name, tostring(element, encoding="utf-8", xml_declaration=True))
    return output.getvalue()
