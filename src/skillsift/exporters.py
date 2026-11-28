"""Exporters for per-JD CSV/XLSX labels, JSON summaries, PDF write-up, and submission zip."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from skillsift.diagnostics import build_failure_patterns
from skillsift.evaluator import compute_wrong_breakdown, evaluate_dataset
from skillsift.models import (
    AuditBundleReport,
    JDAuditRow,
    RemediatedJDResult,
    ScoringMode,
)
from skillsift.parser import load_job_descriptions, parse_all_ground_truths
from skillsift.pdf_report import render_one_page_writeup_pdf
from skillsift.remediation import run_remediation_benchmark
from skillsift.taxonomy import SkillTaxonomy

_HEADER_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
_HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_SUBHEAD_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
_SUBHEAD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
_PASS_FILL = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
_FAIL_FILL = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
_THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)
_MAX_COL_WIDTH = 48
_MIN_COL_WIDTH = 10


def build_audit_report(
    raw_jds_csv: Path,
    skill_csv: Path,
    aliases_json: Path,
) -> AuditBundleReport:
    """Execute the full end-to-end audit, failure analysis, and remediation benchmark."""
    taxonomy = SkillTaxonomy.from_files(skill_csv, aliases_json)
    records = load_job_descriptions(raw_jds_csv)
    truths = parse_all_ground_truths(records, taxonomy)

    primary_metrics, primary_rows = evaluate_dataset(
        records, truths, taxonomy, mode=ScoringMode.REQUIRED_STRICT
    )
    sensitivity_modes = tuple(m for m in ScoringMode if m != ScoringMode.REQUIRED_STRICT)
    sensitivity_metrics = tuple(
        evaluate_dataset(records, truths, taxonomy, mode=mode)[0] for mode in sensitivity_modes
    )
    failure_patterns = build_failure_patterns(primary_rows)
    remediation, remediated_rows = run_remediation_benchmark(records, truths, taxonomy)

    return AuditBundleReport(
        taxonomy_size=len(taxonomy.skills),
        alias_count=len(taxonomy.aliases),
        total_jds=len(records),
        primary_metrics=primary_metrics,
        sensitivity_metrics=sensitivity_metrics,
        wrong_breakdown=compute_wrong_breakdown(primary_rows),
        rows=primary_rows,
        failure_patterns=failure_patterns,
        remediation=remediation,
        remediated_rows=remediated_rows,
    )


def _format_wrong_details(row: JDAuditRow) -> str:
    return "; ".join(
        f"{d.tag} -> {d.canonical_target} [{d.reason}]"
        if d.canonical_target
        else f"{d.tag} [{d.reason}]"
        for d in row.wrong_details
    )


def _row_metrics_and_status(row: JDAuditRow) -> tuple[float, float, str]:
    pred_n = len(row.model_tags)
    req_n = len(row.required_skills)
    prec = len(row.right_tags) / pred_n if pred_n else 0.0
    rec = (req_n - len(row.missing_required)) / req_n if req_n else 0.0
    status = "PASS" if (not row.wrong_tags and not row.missing_required) else "FAIL"
    return prec, rec, status


def _base_label_values(row: JDAuditRow) -> list[str]:
    return [
        row.jd_id,
        row.title,
        row.company,
        "; ".join(row.required_skills),
        "; ".join(row.nice_to_have_skills),
        "; ".join(row.model_tags),
        "; ".join(row.right_tags),
        "; ".join(row.wrong_tags),
        "; ".join(row.missing_required),
        _format_wrong_details(row),
    ]


_LABEL_HEADERS: tuple[str, ...] = (
    "jd_id",
    "title",
    "company",
    "required_skills",
    "nice_to_have_skills",
    "model_tags",
    "right_tags",
    "wrong_tags",
    "missing_required",
    "wrong_breakdown",
    "nice_to_have_tagged",
    "nice_to_have_omitted",
    "remediated_required_tags",
    "remediated_optional_tags",
    "jd_precision",
    "jd_required_recall",
    "status",
)


def _label_values(row: JDAuditRow, rem: RemediatedJDResult) -> tuple[object, ...]:
    """Build the shared per-JD label record for CSV and XLSX exports."""
    prec, rec, status = _row_metrics_and_status(row)
    omitted = tuple(s for s in row.nice_to_have_skills if s not in row.tagged_optional)
    return (
        *_base_label_values(row),
        "; ".join(row.tagged_optional),
        "; ".join(omitted),
        "; ".join(rem.required_tags),
        "; ".join(rem.optional_tags),
        round(prec, 4),
        round(rec, 4),
        status,
    )


def export_labels_csv(report: AuditBundleReport, output_path: Path) -> Path:
    """Export per-JD right, wrong, missing, and remediation labels as CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(_LABEL_HEADERS)
        for row, rem in zip(report.rows, report.remediated_rows, strict=True):
            writer.writerow(
                [
                    f"{value:.3f}" if isinstance(value, float) else value
                    for value in _label_values(row, rem)
                ]
            )
    return output_path


def _write_table_sheet(
    ws: Worksheet,
    headers: list[str],
    rows: Iterable[Sequence[object]],
) -> None:
    ws.append(headers)
    for row in rows:
        ws.append(list(row))
    ws.freeze_panes = "A2"
    for col_idx in range(1, ws.max_column + 1):
        max_len = _MIN_COL_WIDTH
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if row_idx == 1:
                cell.fill = _HEADER_FILL
                cell.font = _HEADER_FONT
            else:
                cell.font = Font(name="Calibri", size=10)
            longest = max((len(line) for line in str(cell.value or "").splitlines()), default=0)
            max_len = max(max_len, min(_MAX_COL_WIDTH, longest + 3))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len


def _populate_summary_sheet(ws: Worksheet, report: AuditBundleReport) -> None:
    all_modes = [
        ("Primary: Required-Strict", report.primary_metrics),
        *((f"Sensitivity: {m.mode.value}", m) for m in report.sensitivity_metrics),
        ("Post-Fix: Flat Canonical", report.remediation.fixed_flat_required_strict),
        ("Post-Fix: Flat Optional-Tolerant", report.remediation.fixed_flat_optional_tolerant),
        ("Post-Fix: Tiered Required", report.remediation.fixed_tiered_required_strict),
    ]
    _write_table_sheet(
        ws,
        [
            "Evaluation Policy / Stage",
            "JDs",
            "Pred",
            "Exp Req",
            "Right",
            "Wrong",
            "Missing",
            "Precision",
            "Req Recall",
            "Miss Rate",
            "F1",
            "Perfect JDs",
        ],
        [
            [
                label,
                m.total_jds,
                m.total_predicted,
                m.total_expected_for_recall,
                m.right_count,
                m.wrong_count,
                m.missing_count,
                round(m.precision, 4),
                round(m.recall, 4),
                round(m.miss_rate, 4),
                round(m.f1, 4),
                m.perfect_jd_count,
            ]
            for label, m in all_modes
        ],
    )
    for r_idx in range(2, len(all_modes) + 2):
        for c_idx in range(8, 12):
            ws.cell(row=r_idx, column=c_idx).number_format = "0.0%"

    start_row = ws.max_row + 2
    for col_idx, heading in enumerate(("Wrong Tag Category", "Count"), start=1):
        cell = ws.cell(row=start_row, column=col_idx, value=heading)
        cell.fill = _SUBHEAD_FILL
        cell.font = _SUBHEAD_FONT
    for offset, (reason, count) in enumerate(report.wrong_breakdown.items(), start=1):
        ws.cell(row=start_row + offset, column=1, value=reason)
        ws.cell(row=start_row + offset, column=2, value=count)


def _populate_labels_sheet(ws: Worksheet, report: AuditBundleReport) -> None:
    table_rows = [
        list(_label_values(row, rem))
        for row, rem in zip(report.rows, report.remediated_rows, strict=True)
    ]
    _write_table_sheet(ws, list(_LABEL_HEADERS), table_rows)
    ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    for r_idx in range(2, ws.max_row + 1):
        ws.cell(row=r_idx, column=15).number_format = "0.0%"
        ws.cell(row=r_idx, column=16).number_format = "0.0%"
        status_cell = ws.cell(row=r_idx, column=17)
        status_cell.fill = _PASS_FILL if status_cell.value == "PASS" else _FAIL_FILL


def export_labels_xlsx(report: AuditBundleReport, output_path: Path) -> Path:
    """Export an anonymized multi-sheet formatted Excel workbook."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.properties.creator = ""
    wb.properties.lastModifiedBy = ""
    wb.properties.title = "SkillSift: Labels & Analysis"

    summary_ws = wb.active
    if summary_ws is None:
        msg = "Workbook initialized without active worksheet"
        raise RuntimeError(msg)
    summary_ws.title = "Executive_Summary"
    _populate_summary_sheet(summary_ws, report)
    _populate_labels_sheet(wb.create_sheet("JD_Labels"), report)

    _write_table_sheet(
        wb.create_sheet("Failure_Patterns"),
        ["pattern_id", "title", "error_count", "affected_jds", "mechanism", "examples_by_jd_id"],
        [
            [
                p.pattern_id,
                p.title,
                p.count,
                p.affected_jd_count,
                p.mechanism,
                "\n".join(f"{e.jd_id} ({e.title} @ {e.company}): {e.evidence}" for e in p.examples),
            ]
            for p in report.failure_patterns
        ],
    )
    _write_table_sheet(
        wb.create_sheet("Remediation_Diff"),
        [
            "jd_id",
            "raw_model_tags",
            "cleaned_tags",
            "required_tags",
            "optional_tags",
            "dropped_oov",
            "dropped_ungrounded",
            "normalized_aliases",
        ],
        [
            [
                rem.jd_id,
                "; ".join(rem.raw_tags),
                "; ".join(rem.cleaned_tags),
                "; ".join(rem.required_tags),
                "; ".join(rem.optional_tags),
                "; ".join(rem.dropped_oov),
                "; ".join(rem.dropped_ungrounded),
                "; ".join(f"{k} -> {v}" for k, v in rem.normalized_aliases.items()),
            ]
            for rem in report.remediated_rows
        ],
    )
    wb.save(output_path)
    return output_path


def export_summary_json(report: AuditBundleReport, output_path: Path) -> Path:
    """Serialize full audit report to formatted JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return output_path


def export_submission_bundle(output_dir: Path, project_root: Path, zip_path: Path) -> Path:
    """Package submission artifacts and source code cleanly into a single zip archive."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    sub_files = (
        "labels.csv",
        "labels.xlsx",
        "writeup.pdf",
        "audit_summary.json",
        "AI_DISCLOSURE.md",
    )
    code_files = ("README.md", "pyproject.toml", "uv.lock", "Makefile")

    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
        for name in sub_files:
            if (path := output_dir / name).exists():
                archive.write(path, arcname=name)
        for name in code_files:
            if (path := project_root / name).exists():
                archive.write(path, arcname=f"code/{name}")
        for folder in ("src", "tests", "data", "docs"):
            for child in sorted((project_root / folder).rglob("*")):
                if child.is_file() and "__pycache__" not in child.parts:
                    archive.write(
                        child, arcname=f"code/{child.relative_to(project_root).as_posix()}"
                    )
    return zip_path


def export_all_deliverables(
    report: AuditBundleReport,
    output_dir: Path,
    project_root: Path,
    bundle_path: Path | None = None,
) -> dict[str, Path]:
    """Generate all submission artifacts and package the bundle zip."""
    return {
        "labels_csv": export_labels_csv(report, output_dir / "labels.csv"),
        "labels_xlsx": export_labels_xlsx(report, output_dir / "labels.xlsx"),
        "summary_json": export_summary_json(report, output_dir / "audit_summary.json"),
        "writeup_pdf": render_one_page_writeup_pdf(report, output_dir / "writeup.pdf"),
        "bundle_zip": export_submission_bundle(
            output_dir,
            project_root,
            bundle_path or (project_root / "dist" / "submission_bundle.zip"),
        ),
    }
