"""Typer CLI entrypoint for running the audit pipeline and verifying deliverables."""

from pathlib import Path
from typing import Annotated

import typer
from pypdf import PdfReader

from skillsift.exporters import build_audit_report, export_all_deliverables

app = typer.Typer(
    name="skillsift",
    help="Production audit, failure analysis, and remediation pipeline for JD skill tagging.",
    no_args_is_help=True,
)

_DEFAULT_ROOT = Path(__file__).resolve().parents[2]
_EXPECTED_PDF_PAGES = 1


@app.command()
def run(
    jds_csv: Annotated[
        Path,
        typer.Option(help="Path to raw job descriptions CSV."),
    ] = _DEFAULT_ROOT / "data" / "raw" / "job-descriptions-tagged.csv",
    skills_csv: Annotated[
        Path,
        typer.Option(help="Path to canonical skill taxonomy CSV."),
    ] = _DEFAULT_ROOT / "data" / "raw" / "skill-list.csv",
    aliases_json: Annotated[
        Path,
        typer.Option(help="Path to alias registry JSON."),
    ] = _DEFAULT_ROOT / "data" / "taxonomy" / "aliases.json",
    output_dir: Annotated[
        Path,
        typer.Option(help="Directory to write submission deliverables."),
    ] = _DEFAULT_ROOT / "submission",
    bundle_path: Annotated[
        Path,
        typer.Option(help="Path to write the packaged zip archive."),
    ] = _DEFAULT_ROOT / "dist" / "submission_bundle.zip",
) -> None:
    """Run full audit, remediation benchmark, and export CSV/XLSX/JSON/PDF/ZIP."""
    report = build_audit_report(jds_csv, skills_csv, aliases_json)
    outputs = export_all_deliverables(report, output_dir, _DEFAULT_ROOT, bundle_path=bundle_path)

    p = report.primary_metrics
    fix = report.remediation.fixed_tiered_required_strict
    typer.echo(f"Audited {report.total_jds} JDs against {report.taxonomy_size} canonical skills.")
    typer.echo(
        f"Primary (Required-Strict): Precision {p.precision * 100:.1f}% "
        f"({p.right_count}/{p.total_predicted}), Recall {p.recall * 100:.1f}% "
        f"({p.right_count}/{p.total_expected_for_recall}), Missed {p.missing_count}."
    )
    typer.echo(
        f"Post-Fix (Tiered Required): Precision {fix.precision * 100:.1f}% "
        f"({fix.right_count}/{fix.total_predicted}), Recall {fix.recall * 100:.1f}% "
        f"({fix.right_count}/{fix.total_expected_for_recall})."
    )
    for key, path in outputs.items():
        typer.echo(f"  {key}: {path}")


@app.command("verify-pdf")
def verify_pdf(
    pdf: Annotated[
        Path,
        typer.Option(help="Path to write-up PDF to verify page count."),
    ] = _DEFAULT_ROOT / "submission" / "writeup.pdf",
) -> None:
    """Verify the write-up PDF exists and is strictly 1 page."""
    reader = PdfReader(pdf)
    count = len(reader.pages)
    if count != _EXPECTED_PDF_PAGES:
        typer.echo(f"FAIL: {pdf} has {count} pages (must be exactly 1 page).", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"OK: {pdf} is strictly 1 page.")
