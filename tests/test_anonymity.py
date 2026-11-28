"""Guardrail tests guaranteeing zero personal identifiers or duplicate files."""

import hashlib
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader

from skillsift.exporters import build_audit_report, export_all_deliverables

ROOT = Path(__file__).resolve().parents[1]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LOCAL_PATH_RE = re.compile(r"C:\\Users\\|C:/Users/|/home/", re.IGNORECASE)
_SKIP_DIRS = {".venv", ".pytest_cache", ".ruff_cache", "__pycache__", ".git"}


def test_repository_files_contain_no_emails_author_fields_or_local_paths() -> None:
    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "authors" not in pyproject_text.lower()

    scan_paths = [
        ROOT / "pyproject.toml",
        ROOT / "README.md",
        ROOT / "Makefile",
        ROOT / "submission" / "AI_DISCLOSURE.md",
        *sorted((ROOT / "src").rglob("*.py")),
        *sorted((ROOT / "docs").rglob("*.md")),
    ]
    for path in scan_paths:
        content = path.read_text(encoding="utf-8")
        assert not EMAIL_RE.search(content), f"Email address leaked in {path}"
        assert not LOCAL_PATH_RE.search(content), f"Local path leaked in {path}"


def test_no_duplicate_files_exist_in_repository() -> None:
    hashes: dict[str, list[str]] = defaultdict(list)
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or any(part in _SKIP_DIRS for part in path.parts):
            continue
        if path.name == ".coverage":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        hashes[digest].append(path.relative_to(ROOT).as_posix())

    duplicates = {digest: paths for digest, paths in hashes.items() if len(paths) > 1}
    assert not duplicates, f"Duplicate files found: {duplicates}"


def test_exported_artifacts_have_empty_author_metadata(tmp_path: Path) -> None:
    report = build_audit_report(
        ROOT / "data" / "raw" / "job-descriptions-tagged.csv",
        ROOT / "data" / "raw" / "skill-list.csv",
        ROOT / "data" / "taxonomy" / "aliases.json",
    )
    outputs = export_all_deliverables(
        report,
        tmp_path / "submission",
        ROOT,
        bundle_path=tmp_path / "dist" / "submission_bundle.zip",
    )

    reader = PdfReader(outputs["writeup_pdf"])
    if reader.metadata:
        assert not (reader.metadata.get("/Author") or "").strip()
        assert not (reader.metadata.get("/Creator") or "").strip()

    wb = load_workbook(outputs["labels_xlsx"])
    assert not (wb.properties.creator or "").strip()
    assert not (wb.properties.lastModifiedBy or "").strip()
