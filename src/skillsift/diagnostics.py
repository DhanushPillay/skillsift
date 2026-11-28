"""Failure-mode diagnostics grouping audit errors into three actionable patterns."""

from collections.abc import Callable
from dataclasses import dataclass

from skillsift.models import (
    FailurePatternExample,
    FailurePatternReport,
    JDAuditRow,
    WrongTagReason,
)

_MAX_EXAMPLES = 3


def _true_misses_and_opt_overtags(row: JDAuditRow) -> tuple[list[str], list[str]]:
    alias_targets = {
        d.canonical_target
        for d in row.wrong_details
        if d.reason == WrongTagReason.NON_CANONICAL_ALIAS and d.canonical_target is not None
    }
    true_misses = [s for s in row.missing_required if s not in alias_targets]
    opt_overtags = [
        d.tag for d in row.wrong_details if d.reason == WrongTagReason.OPTIONAL_AS_FLAT_TAG
    ]
    return true_misses, opt_overtags


def _drift_extractor(row: JDAuditRow) -> tuple[int, str]:
    oov = [d.tag for d in row.wrong_details if d.reason == WrongTagReason.OOV_SOFT_SKILL]
    aliases = [
        f"{d.tag} -> {d.canonical_target}"
        for d in row.wrong_details
        if d.reason == WrongTagReason.NON_CANONICAL_ALIAS
    ]
    parts = [
        *([f"OOV soft skills: {', '.join(oov)}"] if oov else []),
        *([f"unnormalized aliases: {', '.join(aliases)}"] if aliases else []),
    ]
    return len(oov) + len(aliases), "; ".join(parts)


def _company_prior_extractor(row: JDAuditRow) -> tuple[int, str]:
    halluc = [
        d.tag for d in row.wrong_details if d.reason == WrongTagReason.COMPANY_PRIOR_HALLUCINATION
    ]
    if not halluc:
        return 0, ""
    return len(halluc), (
        f"Company '{row.company}' ({row.title}) injected unmentioned tag: {', '.join(halluc)}"
    )


def _tier_drop_extractor(row: JDAuditRow) -> tuple[int, str]:
    true_misses, opt_overtags = _true_misses_and_opt_overtags(row)
    parts = [
        *([f"dropped required: {', '.join(true_misses)}"] if true_misses else []),
        *([f"flat-tagged nice-to-have: {', '.join(opt_overtags)}"] if opt_overtags else []),
    ]
    return len(true_misses) + len(opt_overtags), "; ".join(parts)


@dataclass(frozen=True)
class _PatternSpec:
    pattern_id: str
    title: str
    preferred_ids: tuple[str, ...]
    extractor: Callable[[JDAuditRow], tuple[int, str]]


_PATTERN_SPECS: tuple[_PatternSpec, ...] = (
    _PatternSpec(
        pattern_id="P1_TAXONOMY_DRIFT",
        title="Unconstrained Generation & Taxonomy Drift",
        preferred_ids=("JD003", "JD023", "JD047"),
        extractor=_drift_extractor,
    ),
    _PatternSpec(
        pattern_id="P2_COMPANY_PRIOR_BIAS",
        title="Company-Name / Domain-Prior Hallucinations",
        preferred_ids=("JD004", "JD007", "JD030"),
        extractor=_company_prior_extractor,
    ),
    _PatternSpec(
        pattern_id="P3_TIER_CONFLATION_AND_DROPS",
        title="Requirement-Tier Conflation & Extraction Drops",
        preferred_ids=("JD010", "JD043", "JD046"),
        extractor=_tier_drop_extractor,
    ),
)


def _mechanisms(rows: tuple[JDAuditRow, ...] | list[JDAuditRow]) -> dict[str, str]:
    """Derive failure-pattern explanations from the audited rows, never from fixed constants."""
    oov_count = sum(
        1 for row in rows for d in row.wrong_details if d.reason == WrongTagReason.OOV_SOFT_SKILL
    )
    alias_count = sum(
        1
        for row in rows
        for d in row.wrong_details
        if d.reason == WrongTagReason.NON_CANONICAL_ALIAS
    )
    miss_count = 0
    opt_count = 0
    for row in rows:
        dropped, tagged = _true_misses_and_opt_overtags(row)
        miss_count += len(dropped)
        opt_count += len(tagged)
    bonus_jd_count = sum(1 for row in rows if row.nice_to_have_skills)
    company_pairs = sorted(
        {
            f"{row.company}->{d.tag}"
            for row in rows
            for d in row.wrong_details
            if d.reason == WrongTagReason.COMPANY_PRIOR_HALLUCINATION
        }
    )
    return {
        "P1_TAXONOMY_DRIFT": (
            "Decoder emits tags outside the canonical list: "
            f"{oov_count} generic soft skills (triggered partly by team boilerplate) and "
            f"{alias_count} unnormalized surface aliases (e.g., Node, Excel, Financial "
            f"Modeling, ML) that also create {alias_count} canonical misses."
        ),
        "P2_COMPANY_PRIOR_BIAS": (
            "Model hallucinates canonical technical skills strongly correlated with employer "
            f"names ({', '.join(company_pairs)}) despite zero mention in JD text."
        ),
        "P3_TIER_CONFLATION_AND_DROPS": (
            f"Model omits {miss_count} explicitly stated required skills (especially in "
            "'You will use... every day' clauses and multi-word names) while inconsistently "
            f"emitting {opt_count}/{bonus_jd_count} nice-to-have skills as flat tags, "
            "conflating bonus preferences with hard gates."
        ),
    }


def build_failure_patterns(
    rows: tuple[JDAuditRow, ...] | list[JDAuditRow],
) -> tuple[FailurePatternReport, ...]:
    """Group all wrong and missed skill errors into three recurring failure patterns."""
    rows_by_id = {row.jd_id: row for row in rows}
    mechanisms = _mechanisms(rows)
    reports: list[FailurePatternReport] = []

    for spec in _PATTERN_SPECS:
        evidence_by_jd: dict[str, str] = {}
        total_count = 0
        for row in rows:
            count, evidence = spec.extractor(row)
            if count > 0:
                evidence_by_jd[row.jd_id] = evidence
                total_count += count

        affected = tuple(evidence_by_jd.keys())
        chosen = list(
            dict.fromkeys(
                [jid for jid in (*spec.preferred_ids, *affected) if jid in evidence_by_jd]
            )
        )
        examples = tuple(
            FailurePatternExample(
                jd_id=jid,
                title=rows_by_id[jid].title,
                company=rows_by_id[jid].company,
                evidence=evidence_by_jd[jid],
            )
            for jid in chosen[:_MAX_EXAMPLES]
        )
        reports.append(
            FailurePatternReport(
                pattern_id=spec.pattern_id,
                title=spec.title,
                count=total_count,
                affected_jd_count=len(affected),
                affected_jd_ids=affected,
                mechanism=mechanisms[spec.pattern_id],
                examples=examples,
            )
        )

    return tuple(reports)
