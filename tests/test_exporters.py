"""Tests for CSV, multi-sheet Excel, JSON, strictly 1-page PDF, and bundle export."""

import csv
import json
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook
from pypdf import PdfReader

from skillsift.exporters import build_audit_report, export_all_deliverables

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_JDS = DATA_DIR / "raw" / "job-descriptions-tagged.csv"
SKILL_CSV = DATA_DIR / "raw" / "skill-list.csv"
ALIASES_JSON = DATA_DIR / "taxonomy" / "aliases.json"


def test_export_all_deliverables_and_enforce_one_page_pdf_and_anonymity(tmp_path: Path) -> None:
    report = build_audit_report(RAW_JDS, SKILL_CSV, ALIASES_JSON)
    outputs = export_all_deliverables(
        report=report,
        output_dir=tmp_path / "submission",
        project_root=Path(__file__).resolve().parents[1],
        bundle_path=tmp_path / "dist" / "submission_bundle.zip",
    )

    # 1. Verify labels.csv has 50 rows and required audit columns
    csv_path = outputs["labels_csv"]
    assert csv_path.exists()
    with csv_path.open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert len(csv_rows) == 50
    assert {
        "jd_id",
        "right_tags",
        "wrong_tags",
        "missing_required",
        "wrong_breakdown",
    }.issubset(csv_rows[0].keys())

    # 2. Verify labels.xlsx sheets and scrubbed creator metadata
    xlsx_path = outputs["labels_xlsx"]
    assert xlsx_path.exists()
    wb = load_workbook(xlsx_path)
    assert wb.sheetnames == [
        "Executive_Summary",
        "JD_Labels",
        "Failure_Patterns",
        "Remediation_Diff",
    ]
    assert not wb.properties.creator
    assert wb["JD_Labels"].max_row == 51  # 1 header + 50 JDs
    assert [cell.value for cell in wb["JD_Labels"][1]] == list(csv_rows[0].keys())
    by_id = {row["jd_id"]: row for row in csv_rows}
    assert by_id["JD004"]["nice_to_have_tagged"] == "SEO"
    assert by_id["JD004"]["nice_to_have_omitted"] == ""

    # 3. Verify audit_summary.json parses and matches report counts
    json_path = outputs["summary_json"]
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["total_jds"] == 50
    assert payload["primary_metrics"]["right_count"] == 134
    json_jd004 = next(row for row in payload["rows"] if row["jd_id"] == "JD004")
    assert json_jd004["tagged_optional"] == ["SEO"]
    assert json_jd004["missing_optional"] == []

    # 4. Verify writeup.pdf is strictly 1 page, contains key numbers, and leaks no PII
    pdf_path = outputs["writeup_pdf"]
    reader = PdfReader(pdf_path)
    assert len(reader.pages) == 1
    pdf_text = reader.pages[0].extract_text() or ""
    assert "67.0%" in pdf_text
    assert "75.7%" in pdf_text
    assert "134 / 200" in pdf_text or "134/200" in pdf_text
    assert "JD004" in pdf_text
    if reader.metadata:
        assert not (reader.metadata.get("/Author") or "").strip()

    # 5. Verify submission_bundle.zip contains core deliverables
    zip_path = outputs["bundle_zip"]
    assert zip_path.exists()
    with ZipFile(zip_path) as zf:
        names = set(zf.namelist())
    assert "labels.csv" in names
    assert "labels.xlsx" in names
    assert "writeup.pdf" in names
    assert "audit_summary.json" in names
    assert "code/docs/SOLUTION.md" in names
