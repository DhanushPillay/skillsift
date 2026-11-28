"""Production post-processing remediation gate and before/after evaluation benchmark."""

import re

from skillsift.evaluator import compute_wrong_breakdown, evaluate_dataset
from skillsift.models import (
    BeforeAfterComparison,
    JDRecord,
    ParsedGroundTruth,
    RemediatedJDResult,
    ScoringMode,
    WrongTagReason,
)
from skillsift.taxonomy import SkillTaxonomy

_OPTIONAL_CUE_RE = re.compile(
    r"\b(?:bonus|nice to have|plus, not a must|plus|optional|preferred)\b",
    re.IGNORECASE,
)
_REQUIRED_CUE_RE = re.compile(
    r"(?:\bwe need someone who knows\b|\byou will use\b|\bcomfortable with\b|\brequired:)",
    re.IGNORECASE,
)


class SkillPostProcessor:
    """Deterministic guardrails normalizing aliases, verifying text grounding, and splitting tiers.

    Operates strictly on `(description, model_tags)` and the canonical taxonomy—never
    inspecting `company` metadata or ground-truth templates.
    """

    def __init__(self, taxonomy: SkillTaxonomy) -> None:
        self.taxonomy = taxonomy

    def _classify_tier(self, canonical_skill: str, description: str) -> str:
        """Infer whether a grounded skill appears in an optional or required sentence."""
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", description) if s.strip()]
        matched_sentences = [
            sentence
            for sentence in sentences
            if self.taxonomy.is_grounded_in_text(canonical_skill, sentence)
        ]
        has_optional = any(_OPTIONAL_CUE_RE.search(s) for s in matched_sentences)
        has_required = any(_REQUIRED_CUE_RE.search(s) for s in matched_sentences)
        if has_optional and not has_required:
            return "optional"
        return "required"

    def remediate_jd(self, record: JDRecord) -> RemediatedJDResult:
        """Apply closed-taxonomy canonicalization, evidence verification, and tier splitting."""
        cleaned: list[str] = []
        required: list[str] = []
        optional: list[str] = []
        dropped_oov: list[str] = []
        dropped_ungrounded: list[str] = []
        normalized_aliases: dict[str, str] = {}
        seen_canonical: set[str] = set()

        for raw_tag in record.model_tags:
            canonical, was_aliased = self.taxonomy.normalize(raw_tag)
            if not self.taxonomy.is_canonical(canonical):
                dropped_oov.append(raw_tag)
                continue

            if not self.taxonomy.is_grounded_in_text(canonical, record.description):
                dropped_ungrounded.append(raw_tag)
                continue

            if was_aliased:
                normalized_aliases[raw_tag] = canonical

            if canonical in seen_canonical:
                continue
            seen_canonical.add(canonical)
            cleaned.append(canonical)

            if self._classify_tier(canonical, record.description) == "optional":
                optional.append(canonical)
            else:
                required.append(canonical)

        return RemediatedJDResult(
            jd_id=record.jd_id,
            raw_tags=record.model_tags,
            cleaned_tags=tuple(cleaned),
            required_tags=tuple(required),
            optional_tags=tuple(optional),
            dropped_oov=tuple(dropped_oov),
            dropped_ungrounded=tuple(dropped_ungrounded),
            normalized_aliases=normalized_aliases,
        )


def run_remediation_benchmark(
    records: list[JDRecord],
    truths: list[ParsedGroundTruth],
    taxonomy: SkillTaxonomy,
) -> tuple[BeforeAfterComparison, tuple[RemediatedJDResult, ...]]:
    """Measure exact baseline vs. post-processed metrics across all 50 JDs."""
    baseline_req, baseline_rows = evaluate_dataset(
        records, truths, taxonomy, mode=ScoringMode.REQUIRED_STRICT
    )
    baseline_opt, _ = evaluate_dataset(
        records, truths, taxonomy, mode=ScoringMode.OPTIONAL_TOLERANT_STRICT
    )
    baseline_breakdown = compute_wrong_breakdown(baseline_rows)

    processor = SkillPostProcessor(taxonomy)
    remediated_rows = tuple(processor.remediate_jd(record) for record in records)

    flat_records = [
        record.model_copy(update={"model_tags": result.cleaned_tags})
        for record, result in zip(records, remediated_rows, strict=True)
    ]
    tiered_records = [
        record.model_copy(update={"model_tags": result.required_tags})
        for record, result in zip(records, remediated_rows, strict=True)
    ]

    fixed_flat_req, _ = evaluate_dataset(
        flat_records, truths, taxonomy, mode=ScoringMode.REQUIRED_STRICT
    )
    fixed_flat_opt, _ = evaluate_dataset(
        flat_records, truths, taxonomy, mode=ScoringMode.OPTIONAL_TOLERANT_STRICT
    )
    fixed_tiered_req, _ = evaluate_dataset(
        tiered_records, truths, taxonomy, mode=ScoringMode.REQUIRED_STRICT
    )

    comparison = BeforeAfterComparison(
        baseline_required_strict=baseline_req,
        baseline_optional_tolerant=baseline_opt,
        fixed_flat_required_strict=fixed_flat_req,
        fixed_flat_optional_tolerant=fixed_flat_opt,
        fixed_tiered_required_strict=fixed_tiered_req,
        oov_dropped=sum(len(r.dropped_oov) for r in remediated_rows),
        company_priors_dropped=baseline_breakdown.get(
            WrongTagReason.COMPANY_PRIOR_HALLUCINATION, 0
        ),
        aliases_recovered=sum(len(r.normalized_aliases) for r in remediated_rows),
        optional_separated=sum(len(r.optional_tags) for r in remediated_rows),
    )
    return comparison, remediated_rows
