"""Multi-policy evaluator computing per-JD labels and aggregate precision/recall metrics."""

from collections import Counter
from dataclasses import dataclass

from skillsift.models import (
    JDAuditRow,
    JDRecord,
    ModeMetrics,
    ParsedGroundTruth,
    ScoringMode,
    WrongTagDetail,
    WrongTagReason,
)
from skillsift.taxonomy import SOFT_SKILL_OOV, SkillTaxonomy


@dataclass(frozen=True)
class _PolicySpec:
    normalize_aliases: bool
    optional_handling: str  # "exclude" | "tolerant" | "include"


_POLICY_TABLE: dict[ScoringMode, _PolicySpec] = {
    ScoringMode.REQUIRED_STRICT: _PolicySpec(
        normalize_aliases=False,
        optional_handling="exclude",
    ),
    ScoringMode.REQUIRED_NORMALIZED: _PolicySpec(
        normalize_aliases=True,
        optional_handling="exclude",
    ),
    ScoringMode.OPTIONAL_TOLERANT_STRICT: _PolicySpec(
        normalize_aliases=False,
        optional_handling="tolerant",
    ),
    ScoringMode.OPTIONAL_TOLERANT_NORMALIZED: _PolicySpec(
        normalize_aliases=True,
        optional_handling="tolerant",
    ),
    ScoringMode.ALL_STATED_STRICT: _PolicySpec(
        normalize_aliases=False,
        optional_handling="include",
    ),
    ScoringMode.ALL_STATED_NORMALIZED: _PolicySpec(
        normalize_aliases=True,
        optional_handling="include",
    ),
}


def _classify_wrong_tag(
    tag: str,
    truth: ParsedGroundTruth,
    taxonomy: SkillTaxonomy,
) -> WrongTagDetail:
    """Assign a mutually exclusive failure reason to a wrong predicted tag."""
    normalized, was_aliased = taxonomy.normalize(tag)
    if was_aliased:
        return WrongTagDetail(
            tag=tag,
            reason=WrongTagReason.NON_CANONICAL_ALIAS,
            canonical_target=normalized,
        )
    if not taxonomy.is_canonical(tag):
        reason = (
            WrongTagReason.OOV_SOFT_SKILL
            if tag in SOFT_SKILL_OOV
            else WrongTagReason.OTHER_UNGROUNDED
        )
        return WrongTagDetail(tag=tag, reason=reason)
    if tag in truth.nice_to_have_skills:
        return WrongTagDetail(tag=tag, reason=WrongTagReason.OPTIONAL_AS_FLAT_TAG)
    return WrongTagDetail(tag=tag, reason=WrongTagReason.COMPANY_PRIOR_HALLUCINATION)


def _resolve_predicted_tag(tag: str, taxonomy: SkillTaxonomy, *, normalize: bool) -> str | None:
    """Resolve a predicted tag to its comparable canonical key under the active policy."""
    if normalize:
        resolved, _ = taxonomy.normalize(tag)
        return resolved if taxonomy.is_canonical(resolved) else None
    return tag if taxonomy.is_canonical(tag) else None


def evaluate_single_jd(
    record: JDRecord,
    truth: ParsedGroundTruth,
    taxonomy: SkillTaxonomy,
    mode: ScoringMode = ScoringMode.REQUIRED_STRICT,
) -> JDAuditRow:
    """Evaluate model predictions for a single JD under the selected policy mode."""
    policy = _POLICY_TABLE[mode]
    req_set = set(truth.required_skills)
    opt_set = set(truth.nice_to_have_skills)

    accepted_for_precision = (
        req_set if policy.optional_handling == "exclude" else (req_set | opt_set)
    )

    right_tags: list[str] = []
    wrong_tags: list[str] = []
    wrong_details: list[WrongTagDetail] = []
    matched_canonical: set[str] = set()
    tagged_optional: list[str] = []

    for tag in record.model_tags:
        resolved = _resolve_predicted_tag(tag, taxonomy, normalize=policy.normalize_aliases)
        if resolved is not None and resolved in opt_set:
            tagged_optional.append(resolved)
        if resolved is None or resolved not in accepted_for_precision:
            wrong_tags.append(tag)
            wrong_details.append(_classify_wrong_tag(tag, truth, taxonomy))
        elif resolved in matched_canonical:
            wrong_tags.append(tag)
            wrong_details.append(WrongTagDetail(tag=tag, reason=WrongTagReason.DUPLICATE_TAG))
        else:
            right_tags.append(tag)
            matched_canonical.add(resolved)

    missing_required = tuple(
        skill for skill in truth.required_skills if skill not in matched_canonical
    )
    missing_optional = tuple(
        skill for skill in truth.nice_to_have_skills if skill not in matched_canonical
    )

    return JDAuditRow(
        jd_id=record.jd_id,
        title=record.title,
        company=record.company,
        required_skills=truth.required_skills,
        nice_to_have_skills=truth.nice_to_have_skills,
        model_tags=record.model_tags,
        right_tags=tuple(right_tags),
        wrong_tags=tuple(wrong_tags),
        wrong_details=tuple(wrong_details),
        missing_required=missing_required,
        missing_optional=missing_optional,
        tagged_optional=tuple(dict.fromkeys(tagged_optional)),
    )


def evaluate_dataset(
    records: list[JDRecord],
    truths: list[ParsedGroundTruth],
    taxonomy: SkillTaxonomy,
    mode: ScoringMode = ScoringMode.REQUIRED_STRICT,
) -> tuple[ModeMetrics, tuple[JDAuditRow, ...]]:
    """Evaluate all JDs and aggregate micro-averaged metrics for the given scoring mode."""
    if len(records) != len(truths):
        msg = f"Mismatched record count ({len(records)}) vs ground truths ({len(truths)})"
        raise ValueError(msg)

    policy = _POLICY_TABLE[mode]
    rows = tuple(
        evaluate_single_jd(record, truth, taxonomy, mode=mode)
        for record, truth in zip(records, truths, strict=True)
    )

    total_predicted = sum(len(row.model_tags) for row in rows)
    right_count = sum(len(row.right_tags) for row in rows)
    wrong_count = sum(len(row.wrong_tags) for row in rows)

    if policy.optional_handling == "include":
        total_expected = sum(
            len(row.required_skills) + len(row.nice_to_have_skills) for row in rows
        )
        missing_count = sum(len(row.missing_required) + len(row.missing_optional) for row in rows)
        perfect_jds = sum(
            1
            for row in rows
            if not row.wrong_tags and not row.missing_required and not row.missing_optional
        )
    else:
        total_expected = sum(len(row.required_skills) for row in rows)
        missing_count = sum(len(row.missing_required) for row in rows)
        perfect_jds = sum(1 for row in rows if not row.wrong_tags and not row.missing_required)

    precision = right_count / total_predicted if total_predicted else 0.0
    recall_hits = total_expected - missing_count
    recall = recall_hits / total_expected if total_expected else 0.0
    miss_rate = missing_count / total_expected if total_expected else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    metrics = ModeMetrics(
        mode=mode,
        total_jds=len(rows),
        total_predicted=total_predicted,
        total_expected_for_recall=total_expected,
        right_count=right_count,
        wrong_count=wrong_count,
        missing_count=missing_count,
        precision=round(precision, 6),
        recall=round(recall, 6),
        miss_rate=round(miss_rate, 6),
        f1=round(f1, 6),
        perfect_jd_count=perfect_jds,
    )
    return metrics, rows


def compute_wrong_breakdown(rows: tuple[JDAuditRow, ...] | list[JDAuditRow]) -> dict[str, int]:
    """Aggregate exact counts for each wrong-tag failure category across all audited JDs."""
    counts: Counter[str] = Counter()
    for row in rows:
        for detail in row.wrong_details:
            counts[str(detail.reason)] += 1
    return dict(counts.most_common())
