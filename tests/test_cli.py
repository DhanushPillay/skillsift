"""End-to-end CLI tests for running the audit pipeline and verifying PDF page constraints."""

from pathlib import Path

from typer.testing import CliRunner

from skillsift.cli import app

runner = CliRunner()


def test_cli_run_and_verify_pdf(tmp_path: Path) -> None:
    sub_dir = tmp_path / "submission"
    bundle_zip = tmp_path / "dist" / "submission_bundle.zip"
    result = runner.invoke(
        app,
        ["run", "--output-dir", str(sub_dir), "--bundle-path", str(bundle_zip)],
    )
    assert result.exit_code == 0, result.output
    assert "67.0%" in result.output
    assert "75.7%" in result.output
    assert bundle_zip.exists()

    pdf_path = sub_dir / "writeup.pdf"
    verify_result = runner.invoke(app, ["verify-pdf", "--pdf", str(pdf_path)])
    assert verify_result.exit_code == 0, verify_result.output
    assert "1 page" in verify_result.output
