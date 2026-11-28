"""One-page analytical write-up rendered with ReportLab."""

from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from skillsift.models import AuditBundleReport, ModeMetrics, WrongTagReason

_INK = colors.HexColor("#1A1A1A")
_MUTED = colors.HexColor("#5C5C5C")
_RULE = colors.HexColor("#C8C8C8")
_ACCENT = colors.HexColor("#173F5F")

_USABLE_WIDTH = 532.0
_MARGIN_X = 40.0


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _style(
    name: str,
    font: str,
    size: float,
    leading: float,
    color: colors.Color = _INK,
) -> ParagraphStyle:
    return ParagraphStyle(
        name,
        fontName=font,
        fontSize=size,
        leading=leading,
        textColor=color,
    )


_KICKER = _style("Kicker", "Helvetica-Bold", 7.8, 9.2, _ACCENT)
_TITLE = ParagraphStyle(
    "Title", fontName="Times-Bold", fontSize=22, leading=24, textColor=_INK, spaceAfter=3
)
_DECK = ParagraphStyle(
    "Deck", fontName="Times-Roman", fontSize=10.4, leading=13, textColor=_MUTED, spaceAfter=9
)
_SECTION = ParagraphStyle(
    "Section",
    fontName="Helvetica-Bold",
    fontSize=9.0,
    leading=11,
    textColor=_ACCENT,
    spaceBefore=9,
    spaceAfter=3,
)
_BODY = ParagraphStyle(
    "Body", fontName="Times-Roman", fontSize=9.2, leading=11.1, textColor=_INK, spaceAfter=3
)
_SMALL = _style("Small", "Helvetica", 7.0, 8.6, _MUTED)
_TH = _style("TH", "Helvetica-Bold", 7.2, 8.8, _INK)
_TD = _style("TD", "Helvetica", 7.8, 9.6, _INK)
_TDB = _style("TDB", "Helvetica-Bold", 7.8, 9.6, _INK)
_TDC = _style("TDC", "Times-Roman", 7.9, 9.8, _INK)


def _rule(width: float = _USABLE_WIDTH) -> Table:
    line = Table([[""]], colWidths=[width], rowHeights=[0.6])
    line.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, -1), 1.1, _ACCENT),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return line


def _header(report: AuditBundleReport) -> list[object]:
    return [
        Paragraph("SKILL TAGGING AUDIT", _KICKER),
        Paragraph("How often are the model's skill tags right?", _TITLE),
        Paragraph(
            f"{report.total_jds} job descriptions, {report.taxonomy_size} canonical skills, "
            "and one question: can the tags be trusted?",
            _DECK,
        ),
        _rule(),
    ]


def _metrics_table(report: AuditBundleReport) -> Table:
    primary = report.primary_metrics
    by_mode = {m.mode.value: m for m in report.sensitivity_metrics}
    fixed_flat = report.remediation.fixed_flat_required_strict
    fixed_tiered = report.remediation.fixed_tiered_required_strict
    rows: list[tuple[str, ModeMetrics, bool]] = [
        ("Required strict (primary)", primary, True),
        ("Optional tolerant", by_mode["optional_tolerant_strict"], False),
        ("Required normalized", by_mode["required_normalized"], False),
        ("Optional tolerant normalized", by_mode["optional_tolerant_normalized"], False),
        ("All stated strict", by_mode["all_stated_strict"], False),
        ("All stated normalized", by_mode["all_stated_normalized"], False),
        ("After gate: flat canonical", fixed_flat, False),
        ("After gate: tiered required", fixed_tiered, True),
    ]

    data: list[list[object]] = [
        [
            Paragraph("Check", _TH),
            Paragraph("Right / tags", _TH),
            Paragraph("Precision", _TH),
            Paragraph("Recall", _TH),
            Paragraph("Missing", _TH),
            Paragraph("Perfect JDs", _TH),
        ]
    ]
    for label, metrics, bold in rows:
        style = _TDB if bold else _TD
        data.append(
            [
                Paragraph(label, style),
                Paragraph(f"{metrics.right_count} / {metrics.total_predicted}", style),
                Paragraph(_pct(metrics.precision), style),
                Paragraph(_pct(metrics.recall), style),
                Paragraph(f"{metrics.missing_count} / {metrics.total_expected_for_recall}", style),
                Paragraph(str(metrics.perfect_jd_count), style),
            ]
        )

    table = Table(data, colWidths=[186, 70, 64, 60, 76, 76], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 0.9, _ACCENT),
                ("LINEBELOW", (0, 0), (-1, 0), 0.7, _ACCENT),
                ("LINEBELOW", (0, -1), (-1, -1), 0.9, _ACCENT),
                ("INNERGRID", (0, 1), (-1, -1), 0.25, _RULE),
                ("BOX", (0, 1), (-1, -1), 0.0, colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return table


def _failure_table(report: AuditBundleReport) -> Table:
    patterns = {p.pattern_id: p for p in report.failure_patterns}
    p1 = patterns["P1_TAXONOMY_DRIFT"]
    p2 = patterns["P2_COMPANY_PRIOR_BIAS"]
    drops = report.remediation.fixed_tiered_required_strict.missing_count
    b = report.wrong_breakdown
    oov = b.get(WrongTagReason.OOV_SOFT_SKILL, 0)
    aliases = b.get(WrongTagReason.NON_CANONICAL_ALIAS, 0)
    opt_n = b.get(WrongTagReason.OPTIONAL_AS_FLAT_TAG, 0)
    alias_misses = report.remediation.aliases_recovered

    entries = (
        (
            "Taxonomy drift",
            f"{p1.count} tags",
            (
                f"{oov} out-of-taxonomy soft skills and {aliases} unnormalized aliases. "
                "Examples: JD003 (Leadership, Node), JD023 (Communication, Node, API), "
                f"JD047 (Excel, Financial Modeling). The aliases also leave {alias_misses} "
                "canonical skills missing."
            ),
        ),
        (
            "Company priors",
            f"{p2.count} tags",
            (
                "Canonical skills tied to employer names but absent from the text: SAP at "
                "Orbit Logistics, Kubernetes at Lumen Cloud Systems, Blockchain at Kosha "
                "Fintech, Machine Learning at Nimbus AI Labs. Examples: JD004, JD007, JD030."
            ),
        ),
        (
            "Tier conflation and drops",
            f"{drops} drops + {opt_n} opt",
            (
                f"{drops} required skills never emitted, mostly in 'You will use ... every day' "
                f"clauses, plus {opt_n} bonus skills tagged as if they were requirements. "
                "Examples: JD010, JD043, JD046."
            ),
        ),
    )

    data: list[list[object]] = [
        [
            Paragraph("Pattern", _TH),
            Paragraph("Count", _TH),
            Paragraph("Mechanism and examples", _TH),
        ]
    ]
    for name, count, text in entries:
        data.append(
            [
                Paragraph(name, _TDB),
                Paragraph(count, _TD),
                Paragraph(text, _TDC),
            ]
        )

    table = Table(data, colWidths=[116, 68, 348], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 0.9, _ACCENT),
                ("LINEBELOW", (0, 0), (-1, 0), 0.7, _ACCENT),
                ("LINEBELOW", (0, -1), (-1, -1), 0.9, _ACCENT),
                ("INNERGRID", (0, 1), (-1, -1), 0.25, _RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return table


def render_one_page_writeup_pdf(report: AuditBundleReport, output_path: Path) -> Path:
    """Render the audit summary into a restrained single-page PDF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=_MARGIN_X,
        rightMargin=_MARGIN_X,
        topMargin=38,
        bottomMargin=34,
        title="Skill Tagging Audit",
        author="",
        subject="Evaluation, failure patterns, and remediation",
        creator="",
    )

    p = report.primary_metrics
    b = report.wrong_breakdown
    r = report.remediation
    ft = r.fixed_tiered_required_strict
    miss_rate = p.missing_count / p.total_expected_for_recall

    check_text = (
        "A tag is right only when it matches a canonical skill verbatim and that skill is "
        "required by the same job description. Everything else is wrong. A required skill "
        "with no matching tag is missing. We read the tier from the description text, not "
        "from the job title or company."
    )
    policy_text = (
        f"Synonyms: {report.alias_count} surface variants (Node, Excel, Financial Modeling, "
        "JS, API, Postgres, Social Media, ML) do not match the canonical keys, so they count "
        "as wrong and their "
        "canonical target counts as missing. Nice-to-haves: the model returns a flat list, so "
        "a bonus skill emitted as a tag reads like a hard requirement. Under the primary check "
        "it is wrong; omitting it is not a miss. Five sensitivity modes show how the result "
        "moves when either rule is relaxed."
    )
    numbers_text = (
        f"Under the primary check, {p.right_count} of {p.total_predicted} tags are right "
        f"({_pct(p.precision)}), and {p.missing_count} of {p.total_expected_for_recall} required "
        f"skills are missing ({_pct(miss_rate)} miss rate, {_pct(p.recall)} recall). "
        f"{p.perfect_jd_count} of {p.total_jds} job descriptions have no error."
    )
    breakdown_text = (
        f"The {p.wrong_count} wrong tags split into "
        f"{b.get(WrongTagReason.OPTIONAL_AS_FLAT_TAG, 0)} bonus over-tags, "
        f"{b.get(WrongTagReason.NON_CANONICAL_ALIAS, 0)} alias variants, "
        f"{b.get(WrongTagReason.OOV_SOFT_SKILL, 0)} out-of-taxonomy soft skills, and "
        f"{b.get(WrongTagReason.COMPANY_PRIOR_HALLUCINATION, 0)} company-prior hallucinations. "
        f"The {p.missing_count} misses split into {r.aliases_recovered} alias targets and "
        f"{ft.missing_count} skills the model never emitted."
    )
    fix_text = (
        f"Add a closed-taxonomy gate after inference. It maps the {report.alias_count} aliases, "
        f"drops tags outside the {report.taxonomy_size}-skill list, drops canonical tags with no "
        "match in the job text, and "
        "splits required from bonus by cue. No retraining and no new model call. The gate "
        f"removes {r.oov_dropped} out-of-taxonomy tags and {r.company_priors_dropped} "
        f"company-prior tags, recovers {r.aliases_recovered} alias misses, and moves "
        f"{r.optional_separated} bonus tags out of the required list. Flat precision rises "
        f"from {_pct(p.precision)} to {_pct(r.fixed_flat_required_strict.precision)} "
        f"({r.fixed_flat_required_strict.right_count}/"
        f"{r.fixed_flat_required_strict.total_predicted}); "
        f"tiered precision reaches {_pct(ft.precision)} ({ft.right_count}/{ft.total_predicted}). "
        f"Recall stays at {_pct(ft.recall)} because the gate cannot invent the "
        f"{ft.missing_count} skills the model never emitted."
    )
    why_text = (
        "Why this first: downstream matching joins exact canonical keys, and a flat list hides "
        "the tier. Fixing the output layer removes both failure modes without waiting for a "
        "model change."
    )
    verify_text = (
        "How to check it: assert zero out-of-taxonomy tags, zero ungrounded tags, and recall at "
        "or above baseline on a golden holdout; run the gate in shadow mode before cutover; "
        "monitor skill-mismatch reports after launch. The tier cues match the synthetic sentence "
        "templates, so 100% precision is a ceiling on this format, not a general claim."
    )
    scope_text = (
        "This audit covers a synthetic set with fixed sentence templates. The reference labels "
        "come from those templates, not from human annotation, so the results measure tag "
        "quality against this format. A production check needs a human-labeled holdout and a "
        "sample of real postings."
    )
    disclosure_text = (
        "Method: docs/SOLUTION.md. AI assisted with scaffold and layout; scoring rules, alias "
        "policy, and counts were checked by hand. Disclosure: AI_DISCLOSURE.md."
    )

    story: list[object] = [
        *_header(report),
        Spacer(1, 2),
        Paragraph("The check", _SECTION),
        Paragraph(check_text, _BODY),
        Paragraph(policy_text, _BODY),
        Paragraph("The numbers", _SECTION),
        Paragraph(numbers_text, _BODY),
        Spacer(1, 2),
        _metrics_table(report),
        Spacer(1, 3),
        Paragraph(breakdown_text, _SMALL),
        Paragraph("Three ways it fails", _SECTION),
        _failure_table(report),
        Paragraph("The first fix", _SECTION),
        Paragraph(fix_text, _BODY),
        Paragraph(why_text, _BODY),
        Paragraph(verify_text, _BODY),
        Paragraph("Scope and limits", _SECTION),
        Paragraph(scope_text, _BODY),
        Spacer(1, 2),
        _rule(),
        Spacer(1, 2),
        Paragraph(disclosure_text, _SMALL),
    ]
    doc.build(story)

    reader = PdfReader(output_path)
    if len(reader.pages) != 1:
        msg = f"Write-up PDF must be 1 page, got {len(reader.pages)} pages at {output_path}"
        raise ValueError(msg)
    return output_path
